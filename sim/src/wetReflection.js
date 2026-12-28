// Water lying on level ground mirrors what stands on it: a platform in the rain shows the poles, the lamps and the train
// upside down in its puddles (the 2018 rain ride, YouTube I6tJzi9FQKY at 134.5 s). The ground's own shine
// (placeLight.js) reflects only the sky's picture, so this pass adds the rest from the finished frame: screen-space
// reflections (McGuire and Mara, "Efficient GPU screen-space ray tracing", JCGT 2014,
// https://jcgt.org/published/0003/04/04/paper.pdf). Each pixel of the film (WET_MARK in the frame's alpha) sends a ray
// along its mirror direction, in steps that grow with the distance, until the ray passes behind something the frame
// shows; that pixel's colour is the reflection. What the frame does not show cannot be mirrored, so the reflection fades
// out where the ray nears the screen's edge, turns back toward the camera or runs out of steps: nothing pops as the
// camera turns. The film is level, so its normal is the world's up and no normals are rebuilt.
//
// It runs at High and Best only, at half the frame's size, in rain where daylight reaches (not in tunnels). Polished
// station floors had this mirror too, dry; it flickered and mirrored too much, and the photos show
// only soft light spots, so they show the station probe's lamps alone (config.js POLISHED_FLOORS).
// The tone-map pass (grade.js) lays it over the film.
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { HalfFloatType, LinearFilter, Matrix4, RGBAFormat, ShaderMaterial, Vector2, Vector3, WebGLRenderTarget } from 'three';
import { DEPTH_GLSL } from './ambientOcclusion.js';
import { POLISHED_FLOORS } from './config.js';
import { PLACE, WET_MARK } from './placeLight.js';

export const WET = {
  scale: 0.5, // texels per frame pixel, each way
  edge: 0.08, // the share of the screen at each edge over which the reflection fades out
  thicknessM: 0.5, // how far behind a surface the ray may be, plus the step, and still hit it
  blurTexels: 2, // between the blur's 16 taps, most of them downward; 2 apart and read half a texel off, each mixes two, so no row is missed and no rungs show: long even streaks, as the ride's poles and train leave
  brightest: 8, // a lamp's mirrored colour is capped at this, so no single texel flares
  // The mirror's strength over water's Fresnel. By eye against the 2018 rain ride (YouTube I6tJzi9FQKY, MacArthur and El
  // Cerrito at 168.5 to 285.5 s) from platform height: at 1 the poles and the train barely showed, at 4 they stand in the puddles.
  gain: 4,
  // Steps along each ray, and how much longer each step is than the last.
  levels: {
    best: { steps: 24, growth: 1.15 },
    high: { steps: 16, growth: 1.25 },
    balanced: null,
    performance: null,
  },
};

/** Whether the ground mirrors this frame: at High or Best, with some wet where daylight reaches. */
export function mirrorsNow(level, wet, daylight) {
  return Boolean(WET.levels[level]) && wet > 0.01 && daylight > 0;
}

/** The station a model holds, from its pieces' names (station_balboa_park_s00280_s00310 is balboa_park), or ''. */
export function stationKey(root) {
  let key = '';
  root.traverse((o) => { if (!key && o.name.startsWith('station_')) key = o.name.slice(8).replace(/_s-?\d+_s-?\d+$/, ''); });
  return key;
}

/** How polished a floor's material is (config.js POLISHED_FLOORS): its station's own entry first, then its name's. */
export function polishOf(station, material) {
  const name = material.split('.')[0]; // a material's name ends in the stretch it was cut to (.s29838_s29880)
  return POLISHED_FLOORS[`${station}/${name}`] ?? POLISHED_FLOORS[name] ?? 0;
}

// The signs that hang in a hall are left out of its probe's picture. The picture is read as a box round the
// spot where it was taken (placeLight.js), so all it saw lies on the hall's walls, floor and ceiling. A sign hanging a
// few metres from the spot landed far down the hall, and its mirror in a polished floor stood still on screen as the
// player walked: Montgomery's Exit sign, 5 m from the spot, was drawn as if 25 m away. Boards, maps and
// posters on the walls lie on the box and stay.
const HANGING_SIGN = /(^|_)(sign|exit|way|name|led|letters|lettering|ink|symbols|screen|lightbox|arrow)(_|$)/;

/** Whether a station's material belongs to a sign, left out of the station's probe. @param {string} material its name */
export const leftOutOfProbe = (material) => HANGING_SIGN.test(material.split('.')[0]);

const FULL_SCREEN_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

export const MARCH_FRAGMENT = /* glsl */ `
  ${DEPTH_GLSL}
  uniform sampler2D tColor; // the frame, its alpha the mark
  uniform mat4 projection;
  uniform vec3 viewUp; // the world's up in view space: the film's normal
  uniform float gain;
  varying vec2 vUv;
  const float EDGE = ${WET.edge.toFixed(2)};
  vec2 toScreen(vec3 q) { vec4 c = projection * vec4(q, 1.0); return c.xy / c.w * 0.5 + 0.5; }
  bool offScreen(vec2 uv) { return uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0; }
  void main() {
    gl_FragColor = vec4(0.0);
    float mark = texture2D(tColor, vUv).a;
    if (mark > -0.01 || mark < -0.5) return;
    float film = -mark / ${WET_MARK.toFixed(2)};
    vec3 p = viewPosition(vUv, viewDepth(vUv));
    vec3 v = normalize(p);
    vec3 r = reflect(v, viewUp);
    float back = 1.0 - smoothstep(0.0, 0.4, r.z); // toward the camera the ray soon leaves what the frame shows
    if (back <= 0.0) return;
    float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(-v, viewUp), 0.0, 1.0), 5.0); // water head on, Schlick
    float stepM = max(0.05, -p.z * 0.02);
    float jitter = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))); // Jimenez's gradient noise
    vec3 q = p + r * stepM * jitter;
    for (int i = 0; i < STEPS; i++) {
      vec3 next = q + r * stepM;
      if (next.z > -0.05) return; // behind the camera
      vec2 uv = toScreen(next);
      if (offScreen(uv)) return;
      float gap = viewDepth(uv) - next.z; // above 0: the ray is behind the surface shown there
      if (gap > 0.0 && gap < ${WET.thicknessM.toFixed(2)} + stepM) {
        vec3 a = q, b = next;
        for (int k = 0; k < 4; k++) { // halve the step that crossed, to find the surface
          vec3 m = 0.5 * (a + b);
          if (viewDepth(toScreen(m)) - m.z > 0.0) b = m; else a = m;
        }
        uv = toScreen(b);
        float edge = smoothstep(0.0, EDGE, min(min(uv.x, 1.0 - uv.x), min(uv.y, 1.0 - uv.y)));
        float far = 1.0 - smoothstep(0.6, 1.0, float(i) / float(STEPS));
        float w = min(1.0, film * fresnel * gain) * edge * back * far;
        gl_FragColor = vec4(min(texture2D(tColor, uv).rgb, vec3(${WET.brightest.toFixed(1)})) * w, w);
        return;
      }
      q = next;
      stepM *= GROWTH;
    }
  }`;

// Premultiplied, so a plain average: a texel without a hit adds nothing.
const BLUR_FRAGMENT = /* glsl */ `
  uniform sampler2D tWet;
  uniform vec2 step;
  varying vec2 vUv;
  void main() {
    gl_FragColor = vec4(0.0);
    for (int i = -4; i <= 11; i++) gl_FragColor += texture2D(tWet, vUv + (float(i) + 0.25) * step) / 16.0;
  }`;

/** For the tone-map pass: the reflection laid over the film's pixels only (mark between -0.5 and 0). */
export const WET_GLSL = /* glsl */ `
  uniform sampler2D tWet;
  uniform float wetOn;
  vec3 wetMirrored(vec3 color, vec2 uv, float mark) {
    if (wetOn < 0.5 || mark > -0.01 || mark < -0.5) return color;
    vec4 m = texture2D(tWet, uv);
    return color * (1.0 - m.a) + m.rgb;
  }`;

/** The uniforms WET_GLSL reads, for the tone-map pass. */
export function wetUniforms() {
  return { tWet: { value: null }, wetOn: { value: 0 } };
}

export class WetReflection {
  /**
   * @param {import('three').PerspectiveCamera} camera
   * @param {object} composite the tone-map pass's uniforms, with occlusionUniforms() and wetUniforms() in them
   */
  constructor(camera, composite) {
    this.camera = camera;
    this.composite = composite;
    this.enabled = true; // off for pictures and timings without it (grade.js wetMirror)
    const options = { type: HalfFloatType, format: RGBAFormat, depthBuffer: false, minFilter: LinearFilter, magFilter: LinearFilter };
    this.raw = new WebGLRenderTarget(1, 1, options);
    this.materials = {};
    this.marchQuad = new FullScreenQuad();
    this.blurred = new WebGLRenderTarget(1, 1, options); // the march, blurred down the screen
    this.blurQuad = new FullScreenQuad(new ShaderMaterial({
      uniforms: { tWet: { value: this.raw.texture }, step: { value: new Vector2() } },
      vertexShader: FULL_SCREEN_VERTEX,
      fragmentShader: BLUR_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    }));
  }

  marchMaterial({ steps, growth }) {
    const c = this.composite;
    this.materials[steps] ??= new ShaderMaterial({
      defines: { STEPS: steps, GROWTH: growth.toFixed(3) },
      uniforms: {
        tDepth: c.tDepth, cameraNearFar: c.cameraNearFar, unproject: c.unproject,
        tColor: { value: null }, projection: { value: new Matrix4() }, viewUp: { value: new Vector3() }, gain: { value: WET.gain },
      },
      vertexShader: FULL_SCREEN_VERTEX,
      fragmentShader: MARCH_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    });
    return this.materials[steps];
  }

  /** Both levels' shaders now, behind the loading screen. */
  compile(renderer) {
    const previous = renderer.getRenderTarget();
    renderer.setRenderTarget(this.raw);
    for (const level of Object.values(WET.levels)) {
      if (!level) continue;
      this.marchQuad.material = this.marchMaterial(level);
      this.marchQuad.render(renderer);
    }
    renderer.setRenderTarget(this.blurred); // it reads raw
    this.blurQuad.render(renderer);
    renderer.setRenderTarget(previous);
  }

  /** After the frame is drawn, before the tone-map pass. @param {import('./ambientOcclusion.js').OcclusionPass} pass */
  render(renderer, readBuffer, pass) {
    const c = this.composite;
    const on = this.enabled && mirrorsNow(pass.level, PLACE.weather[0], pass.daylight) && readBuffer.depthTexture;
    c.wetOn.value = on ? 1 : 0;
    if (!on) return;
    const w = Math.max(1, Math.round(pass.size.x * WET.scale));
    const h = Math.max(1, Math.round(pass.size.y * WET.scale));
    if (this.raw.width !== w || this.raw.height !== h) {
      this.raw.setSize(w, h);
      this.blurred.setSize(w, h);
    }
    const material = this.marchMaterial(WET.levels[pass.level]);
    material.uniforms.tColor.value = readBuffer.texture;
    material.uniforms.gain.value = WET.gain;
    material.uniforms.projection.value.copy(this.camera.projectionMatrix);
    material.uniforms.viewUp.value.set(0, 1, 0).transformDirection(this.camera.matrixWorldInverse);
    this.marchQuad.material = material;
    const previous = renderer.getRenderTarget();
    renderer.setRenderTarget(this.raw);
    this.marchQuad.render(renderer);
    this.blurQuad.material.uniforms.step.value.set(0, -WET.blurTexels / h); // down the screen
    renderer.setRenderTarget(this.blurred);
    this.blurQuad.render(renderer);
    renderer.setRenderTarget(previous);
    c.tWet.value = this.blurred.texture;
  }

  dispose() {
    this.raw.dispose();
    for (const m of Object.values(this.materials)) m.dispose();
    this.marchQuad.dispose();
    this.blurred.dispose();
    this.blurQuad.material.dispose();
    this.blurQuad.dispose();
  }
}
