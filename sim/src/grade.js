// The film's colour grade (teal and orange), applied to the whole rendered frame.
//
// The models keep their textures at true colour. pipeline/film_grade.py measured
// the grade of a cab-view film against ungraded photos of the same stations and
// saved it as a 3D lookup table, assets/grade/film.cube. Here the frame is drawn
// into an off-screen buffer, then tone mapped, converted to sRGB as usual
// (OutputPass) and looked up in that table, so stations and tunnels all get the
// same look. This is image processing on the finished frame; it adds nothing to the scene.
//
// On by default. ?grade=0 turns it off, ?grade=0.6 sets the strength (0..1), and
// the L key toggles it.
//
// Three more effects sit around the grade, each with its own setting (config.js POST):
// bloom (a glow round light sources, on the linear frame), vignette (darker corners,
// also linear, before tone mapping) and dither (a step of noise after the grade, so
// dark gradients do not band). The order is render, bloom, vignette, tone map and
// sRGB, grade, dither: the grade stays the last colour step. Ambient occlusion
// (ambientOcclusion.js) is worked out from the frame's depth just after the render.
//
// All of them meet in one last pass, straight to the screen. A retina screen has six million
// pixels, and adding the bloom, tone mapping and grading in passes of their own wrote and read
// three full-size buffers more a frame for the same picture.
import { GLSL3, ShaderChunk, Vector2 } from 'three';
import { frameBuffer } from './frameBuffer.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { LUTCubeLoader } from 'three/addons/loaders/LUTCubeLoader.js';
import { OCCLUSION_GLSL, OcclusionPass, occlusionUniforms } from './ambientOcclusion.js';
import { WetReflection, WET_GLSL, wetUniforms } from './wetReflection.js';
import { fetchAsset } from './fetchAsset.js';
import { GRADE, POST } from './config.js';
import { MSAA_BELOW_RATIO } from './renderQuality.js';

const MSAA_SAMPLES = 4; // the off-screen buffer does not get the canvas's antialiasing, so it asks for its own
const MSAA_SAMPLES_BALANCED = 2; // in motion nearly as smooth as 4, and 1.4 to 4.7 ms a frame cheaper

// Darker corners, applied in the tone-map pass (three's OutputPass) before tone mapping,
// so in linear light like a lens: up to `vignette` at the corners, from `vignetteFrom`
// of the way out (0 centre, 1 corner). 0 turns it off.
const VIGNETTE_GLSL = /* glsl */ `
  uniform float vignette, vignetteFrom, aspect;
  vec3 vignetted(vec3 colour, vec2 uv) {
    vec2 offset = (uv - 0.5) * vec2(aspect, 1.0);
    float out_ = length(offset) / length(vec2(aspect, 1.0) * 0.5);
    return colour * (1.0 - vignette * smoothstep(vignetteFrom, 1.0, out_));
  }`;

// Triangular noise of +-`ditherSteps` 8-bit steps from a hash of the pixel position,
// added after the table, on the sRGB value. 0 turns it off.
const DITHER_GLSL = /* glsl */ `
  uniform float ditherSteps;
  float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
  }
  vec3 dithered(vec3 colour) {
    return colour + (hash(gl_FragCoord.xy) + hash(gl_FragCoord.xy + 71.3) - 1.0) * ditherSteps / 255.0;
  }`;

// The grade: the film's table, looked up with the sRGB colour. Each colour is pulled in by half a
// step of the table, so it lands between the middles of the table's outer cells.
const GRADE_GLSL = /* glsl */ `
  precision highp sampler3D;
  uniform sampler3D lut;
  uniform float lutSize, gradeStrength; // 0 leaves the colour as it is
  vec3 graded(vec3 colour) {
    vec3 uvw = 0.5 / lutSize + colour * (1.0 - 1.0 / lutSize);
    return mix(colour, texture(lut, uvw).rgb, gradeStrength);
  }`;

// three's OutputPass is written in the older GLSL, which has no 3D textures: these names let it compile as the newer.
const NEW_GLSL = {
  vertexShader: '#define attribute in\n#define varying out\n',
  fragmentShader: '#define varying in\n#define texture2D texture\n#define gl_FragColor outColour\nout highp vec4 outColour;\n',
};

// Only light sources bloom. A lit platform floor (lightmap times the bake's
// lamps, plus the outside view's fill) reaches 1.5 to 2.5, as bright as a station's fluorescent
// tubes (emissive 1.8 to 2), so no threshold can tell them apart. Instead an opaque material
// whose emissive (colour times intensity) passes 1 on any channel writes alpha 2 into the
// HalfFloat frame, everything else 1 or less, and the bright pass keeps only alpha above 1. A
// train's front lamps in the dark write more than 2, for a stronger halo (POST.bloom.glareFrom).
// Glass over a source blends its alpha down, so a lamp behind a window glows less. The
// canvas has no alpha (scene.js), so the mark never reaches the screen. A WIDE_SOURCE, like the car's ceiling panels,
// fills so much of the picture from a seat that its full halo lay over the whole car as fog: it gets a seventh.
const SOURCE_MARK = `
#if defined( OPAQUE ) && ( defined( STANDARD ) || defined( PHONG ) || defined( LAMBERT ) || defined( TOON ) )
float sourceLevel = max( emissive.r, max( emissive.g, emissive.b ) );
#ifdef WIDE_SOURCE
if ( sourceLevel > 1.0 ) gl_FragColor.a = 1.15;
#else
if ( sourceLevel > 1.0 ) gl_FragColor.a = 1.0 + clamp( sourceLevel / ${POST.bloom.glareFrom.toFixed(1)}, 1.0, ${POST.bloom.glareMost.toFixed(1)} );
#endif
#endif`;
if (!ShaderChunk.opaque_fragment.includes('gl_FragColor = vec4( outgoingLight, diffuseColor.a );')) {
  throw new Error('three.js changed opaque_fragment: the bloom source mark needs a new anchor');
}
ShaderChunk.opaque_fragment += SOURCE_MARK;

/** Put `glsl` before main() and `line` after `after` in a pass's fragment shader. */
function patchShader(material, glsl, after, line) {
  if (!material.fragmentShader.includes(after)) throw new Error(`three.js changed a post pass: "${after}" is gone`);
  material.fragmentShader = material.fragmentShader.replace('void main()', `${glsl}\nvoid main()`).replace(after, `${after}\n${line}`);
  material.needsUpdate = true;
}

/**
 * three.js's bloom, with its bright pass capped at POST.bloom.maxInput (and NaN
 * cleared) so a very bright source gets the same halo as a merely bright one, and
 * limited to pixels marked as light sources (SOURCE_MARK).
 * @param {number} width @param {number} height
 */
function createBloom(width, height) {
  const { strength, radius, threshold, knee, maxInput, glareMost } = POST.bloom;
  const bloom = new UnrealBloomPass(new Vector2(width, height), strength, radius, threshold);
  bloom.highPassUniforms.smoothWidth.value = knee;
  const cap = `if (any(isnan(texel.rgb))) texel.rgb = vec3(0.0); if (texel.a > 2.01) texel.rgb *= min(1.0, ${maxInput.toFixed(2)} / max(texel.r, max(texel.g, texel.b))); texel.rgb = clamp(texel.rgb, 0.0, ${maxInput.toFixed(2)}) * clamp(texel.a - 1.0, 0.0, ${glareMost.toFixed(1)});`;
  patchShader(bloom.materialHighPassFilter, '', 'vec4 texel = texture2D( tDiffuse, vUv );', cap);
  bloom.blendMaterial.visible = false; // the last pass adds the glow itself (createGrade)
  return bloom;
}

/**
 * @param {import('three').WebGLRenderer} renderer
 * @param {import('three').Scene} scene
 * @param {import('three').Camera} camera
 * @param {{strength: number, antialias: boolean}} options
 */
export function createGrade(renderer, scene, camera, { strength, antialias }) {
  const composer = new EffectComposer(renderer, frameBuffer(antialias ? MSAA_SAMPLES : 0));
  const bloom = createBloom(window.innerWidth, window.innerHeight);
  const outputPass = new OutputPass();
  const last = outputPass.uniforms;
  Object.assign(
    last,
    { vignette: { value: POST.vignette.amount }, vignetteFrom: { value: POST.vignette.from }, aspect: { value: 16 / 9 } },
    { tBloom: { value: bloom.renderTargetsHorizontal[0].texture }, bloomShare: { value: 1 } }, // where UnrealBloomPass leaves its glow
    { lut: { value: null }, lutSize: { value: 1 }, gradeStrength: { value: 0 }, ditherSteps: { value: POST.ditherSteps } },
    occlusionUniforms(),
    wetUniforms(),
  );
  patchShader(outputPass.material, `${GRADE_GLSL}\n${DITHER_GLSL}`, 'gl_FragColor = sRGBTransferOETF( gl_FragColor );\n\n\t\t\t#endif', 'gl_FragColor.rgb = dithered(graded(gl_FragColor.rgb));\ngl_FragColor.a = 1.0; // the frame\'s alpha is a mark (SOURCE_MARK, placeLight.js), not the screen\'s: a negative one drew the cars black');
  patchShader(
    outputPass.material,
    `uniform sampler2D tBloom;\nuniform float bloomShare;\n${VIGNETTE_GLSL}\n${OCCLUSION_GLSL}\n${WET_GLSL}`,
    'gl_FragColor = texture2D( tDiffuse, vUv );',
    'gl_FragColor.rgb += bloomShare * texture2D(tBloom, vUv).rgb;\ngl_FragColor.rgb = occlusionShown > 0.5 ? occlusionShownAs(vUv) * contactAt(vUv) : vignetted(wetMirrored(gl_FragColor.rgb * occlusionAt(vUv, gl_FragColor.a) * contactAt(vUv), vUv, gl_FragColor.a), vUv);',
  );
  for (const [shader, names] of Object.entries(NEW_GLSL)) outputPass.material[shader] = names + outputPass.material[shader];
  outputPass.material.glslVersion = GLSL3;
  outputPass.needsSwap = false; // it draws to the screen, so every frame can use the same one buffer
  const occlusion = new OcclusionPass(scene, camera, last);
  occlusion.wet = new WetReflection(camera, last);
  occlusion.compile(renderer); // every level's shaders now, behind the loading screen
  occlusion.wet.compile(renderer);
  for (const pass of [new RenderPass(scene, camera), occlusion, bloom, outputPass]) composer.addPass(pass);
  let gradeStrength = strength;
  const effects = { vignette: true, dither: true };
  const showGrade = () => (last.gradeStrength.value = on && ready ? gradeStrength : 0);

  let ready = false; // the table has loaded
  let on = strength > 0;

  const loaded = fetchAsset(GRADE.url)
    .then((response) => (response.ok ? response.text() : Promise.reject(new Error(`answered ${response.status}`))))
    .then((text) => {
      const cube = new LUTCubeLoader().parse(text);
      last.lut.value = cube.texture3D;
      last.lutSize.value = cube.texture3D.image.width;
      ready = true;
      showGrade();
    })
    .catch((error) => console.error(`The colour grade did not load (${GRADE.url}); drawing without it`, error));

  let level = 'high'; // setEffectsLevel
  let pixelRatio = renderer.getPixelRatio(); // the picture's, at most the canvas's
  /**
   * Draw the picture in the canvas's lower left corner and stretch that corner over the window. Auto changes the
   * picture's size this way, as a canvas made anew holds the page up for 43 to 99 ms. The browser stretches
   * the corner as it did a smaller canvas. Half a pixel is left out, so nothing beyond the corner shows at its edge.
   */
  function fitCanvas() {
    const canvas = renderer.domElement;
    const [width, height] = [canvas.width, canvas.height].map((px) => Math.floor((px * pixelRatio) / renderer.getPixelRatio()));
    renderer.setViewport(0, 0, width / renderer.getPixelRatio(), height / renderer.getPixelRatio());
    const whole = width >= canvas.width && height >= canvas.height;
    canvas.style.transformOrigin = '0 100%';
    canvas.style.transform = whole ? '' : `scale(${canvas.width / (width - 0.5)}, ${canvas.height / (height - 0.5)})`;
  }
  /**
   * The grade buffer's samples at an effects level. Multisample only at lower pixel ratios (renderQuality.js
   * MSAA_BELOW_RATIO). Best has both on a sharp screen; on an ordinary one its finer picture is scaled down, which
   * smooths as much.
   */
  function samplesAt(at) {
    const smooth = pixelRatio < MSAA_BELOW_RATIO || (at === 'best' && window.devicePixelRatio >= MSAA_BELOW_RATIO);
    if (!antialias || !smooth) return 0;
    return at === 'balanced' ? MSAA_SAMPLES_BALANCED : MSAA_SAMPLES;
  }
  function resize() {
    const samples = samplesAt(level);
    for (const t of [composer.renderTarget1, composer.renderTarget2]) {
      if (t.samples === samples) continue;
      t.samples = samples;
      t.dispose(); // reallocated at its next use
    }
    composer.setPixelRatio(pixelRatio);
    occlusion.pixelRatio = pixelRatio;
    composer.setSize(window.innerWidth, window.innerHeight);
    last.aspect.value = window.innerWidth / Math.max(window.innerHeight, 1);
    fitCanvas();
  }
  window.addEventListener('resize', resize);
  resize();

  return {
    loaded, // once the table is in, or has failed
    /** The picture's pixels for each CSS pixel. The canvas must have at least as many (ui/settings.js applyQuality). */
    get pixelRatio() {
      return pixelRatio;
    },
    set pixelRatio(next) {
      if (Math.abs(next - pixelRatio) <= 0.01) return;
      pixelRatio = next;
      resize();
    },

    get on() {
      return on;
    },
    get strength() {
      return gradeStrength;
    },
    set strength(value) {
      gradeStrength = Math.min(Math.max(value, 0), 1);
      showGrade();
    },

    /** Turn the grade on or off. Returns the new state. */
    toggle() {
      on = !on;
      if (on && gradeStrength === 0) gradeStrength = GRADE.strength;
      showGrade();
      return on;
    },

    /** The effects round the grade, each on or off (settings bloom, vignette, dither). */
    effects: {
      get bloom() { return bloom.enabled; },
      set bloom(value) {
        bloom.enabled = Boolean(value);
        last.bloomShare.value = bloom.enabled ? 1 : 0;
      },
      get vignette() { return effects.vignette; },
      set vignette(value) {
        effects.vignette = Boolean(value);
        last.vignette.value = effects.vignette ? POST.vignette.amount : 0;
      },
      get dither() { return effects.dither; },
      set dither(value) {
        effects.dither = Boolean(value);
        last.ditherSteps.value = effects.dither ? POST.ditherSteps : 0;
      },
    },

    /**
     * The lighting effects at a Render quality level (renderQuality.js effects).
     * @param {'best' | 'high' | 'balanced' | 'performance'} next
     */
    setEffectsLevel(next) {
      const smoothing = samplesAt(next) !== samplesAt(level);
      level = next;
      occlusion.setLevel(level, pixelRatio);
      if (smoothing) resize();
    },

    /** The light that draws the sun's shadow maps (sunShadows.js), for scene.js to warm their shaders. */
    get sunShadow() {
      return occlusion.sunShadow;
    },

    /** The light that draws the far shadow map past the cascades (sunShadows.js createFarShadow), for scene.js to warm its shaders. */
    get farShadow() {
      return occlusion.farShadow;
    },

    /** The train's cars, for the shadow on the ground under them (car.js bodies). */
    setTrainBodies(bodies) {
      occlusion.setBodies(bodies);
    },

    /** Whether the picture is the cab view (cameras.view): its fittings keep their light (SUN_SHADOW.fromM). */
    set inCab(value) {
      occlusion.inCab = value;
    },

    /** Whether the camera follows the train (all views but Trackside): both sun shadow maps are drawn each frame. */
    set ridesTrain(value) {
      occlusion.ridesTrain = value;
    },

    /** Draw the ambient occlusion alone, in grey, for tuning it (from the console: bartsim.grade.showOcclusion = true). */
    set showOcclusion(mode) {
      last.occlusionShown.value = Number(mode); // true or 1 the occlusion, 2 to 4 its inputs (ambientOcclusion.js)
    },

    /** The wet ground's reflection of the scene (wetReflection.js), on unless turned off from the console to compare. */
    set wetMirror(value) {
      occlusion.wet.enabled = Boolean(value);
    },

    /** How much daylight reaches the camera (environment.js), 0 in tunnels to 1 in open air. */
    set daylight(value) {
      occlusion.daylight = value;
    },

    /** How wide and bright the glow round each lamp is, 0 in clear air to 1 in thick fog (weather.js halo). */
    set halo(value) {
      const { strength, radius, halo } = POST.bloom;
      bloom.strength = strength + (halo.strength - strength) * value;
      bloom.radius = radius + (halo.radius - radius) * value;
    },

    /** Whether sunlit ground can be in the picture (game.js): when not, the sun's shadow maps are not drawn. */
    set sunInView(value) {
      occlusion.sunInView = value;
    },

    /** Draw one frame. With every effect off it still goes through the last pass, which smooths its edges (MSAA_SAMPLES). */
    render() {
      composer.render();
    },

    /** The samples of the buffer the scene is drawn into, for scene.js to ready models in one like it. */
    get samples() {
      return composer.readBuffer.samples;
    },

    /** The last frame's picture before the grade, in linear light: what the rain drops on the cab glass show (cabRain.js). */
    get picture() {
      return composer.readBuffer.texture;
    },
  };
}
