// The light of street lamps and station lamps on the ground, the platforms, the trains and the people.
//
// There are tens of thousands of lamps, far too many for three.js's lights. Instead, the pools of light round the
// camera are drawn into one small picture of the ground seen from above, and every material reads it once at the
// place it lies. The picture is drawn again when the camera has gone REDRAW_M, in one draw, and by day nothing is
// drawn or read at all. It holds no shadows: light passes through walls, and goes out over the height of its lamp.
//
// The lamps and their places come from pipeline/night_lamps.py. Light only: the posts are models (streetLamps.js).
import * as THREE from 'three';

const LAMP_MAP = { size: 1024, spanM: 820 }; // 0.8 m to a pixel
export const LAMP_ROW = 6; // numbers to a lamp in lamps.bin
const REDRAW_M = 40;
// Where many lamps hang close together their pools would add up to far more than an eye sees there: up to
// `alone` the sum counts in full, and what is over it comes to at most `more`.
const CROWD = { alone: 3.5, more: 2.5 };
const FADE_M = [300, 368]; // a pool fades out before the picture's edge, which is spanM / 2 less REDRAW_M away

// A lamp's kind in lamps.bin: the light straight under it, how far over the ground it hangs is in the file, how
// far its pool reaches, and how warm it is (0 a cool white LED, 1 a warm tube). Levels by eye against the photo of
// West Oakland station at 21:41 (config.js DAYLIGHT.night), and for the sides of the trains against "BART trains at
// Millbrae station, November 2019" (mliu92, CC BY-SA 2.0, Wikimedia Commons), taken at 5:06 in the morning.
const KINDS = [
  { light: 3.5, reachM: 26, warm: 0.45 }, // a street lamp
  { light: 5, reachM: 32, warm: 0.3 }, // a main road's
  { light: 6, reachM: 60, warm: 0.2 }, // a mast
  { light: 2.2, reachM: 14, warm: 0.6 }, // a station's tube or lamp under a roof
  { light: 2.2, reachM: 14, warm: 0.8 }, // a station's globe
  { light: 2.2, reachM: 24, warm: 0.15 }, // a lamp on a post over a platform's open end
  { light: 2.2, reachM: 18, warm: 0.3 }, // a lamp under the aerial, over the path below it
];

const target = new THREE.WebGLRenderTarget(LAMP_MAP.size, LAMP_MAP.size, { type: THREE.HalfFloatType, depthBuffer: false });
const map = target.texture;
// Every material shares this one picture. three.js copies a material's uniforms, and would drop a picture it drew itself.
map.clone = () => map;
map.isRenderTargetTexture = false;

/** What the shaders read (placeLight.js): the picture, and the middle of it in the world, east and south, with its span. */
export const LAMPS = { lampMap: map, lampPlace: new Float32Array([0, 0, LAMP_MAP.spanM]) };

export const LAMP_GLSL = /* glsl */ `
  uniform sampler2D lampMap;
  uniform vec3 lampPlace;
  // The light of the lamps at a place in the world, for a surface that faces up by \`up\` (1 level, 0 a wall).
  vec3 lampLight(vec3 at, float up) {
    vec2 from = at.xz - lampPlace.xy;
    float edge = 1.0 - smoothstep(${FADE_M[0].toFixed(1)}, ${FADE_M[1].toFixed(1)}, max(abs(from.x), abs(from.y)));
    if (edge <= 0.0) return vec3(0.0);
    vec4 pool = textureLod(lampMap, from / lampPlace.z + 0.5, 0.0); // light, its warmth, its lamp's height and its ground's, each times the light
    if (pool.r < 0.002) return vec3(0.0);
    vec3 of = pool.gba / pool.r;
    // What stands beside a lamp has light some way over it too, less and less. A roof just over the lamps has none.
    float over = mix(2.8, 0.6, abs(up));
    float below = (1.0 - smoothstep(of.y - mix(1.1, 0.4, abs(up)), of.y + over, at.y)) * smoothstep(of.z - 5.0, of.z - 1.5, at.y);
    // A lamp low over a platform shines well on what stands beside it, a high street lamp mostly on the ground. What
    // looks down from just over the lamps, a roof's underside, has the light the floor throws back up.
    float beside = mix(0.75, 0.4, smoothstep(3.5, 8.0, of.y - of.z));
    float share = max(below * mix(beside * (1.0 + min(up, 0.0)), 1.0, max(up, 0.0)), 0.2 * max(-up, 0.0) * (1.0 - smoothstep(of.y + 1.0, of.y + 3.0, at.y)) * step(of.z, at.y));
    float light = min(pool.r, ${CROWD.alone.toFixed(1)}) + ${CROWD.more.toFixed(1)} * (1.0 - exp(-max(pool.r - ${CROWD.alone.toFixed(1)}, 0.0) / ${CROWD.more.toFixed(1)}));
    return edge * light * share * mix(vec3(0.86, 0.97, 1.1), vec3(1.12, 0.93, 0.68), of.x);
  }`;

/**
 * @param {Float32Array} rows lamps.bin: x, y, z, the ground's height, the kind and the arm's heading of each lamp
 */
export function createLampLight(rows) {
  const count = rows.length / LAMP_ROW;
  const lamp = new Float32Array(count * 4);
  const look = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const [x, y, z, groundY, kind] = rows.subarray(i * LAMP_ROW, i * LAMP_ROW + 5);
    const { light, reachM, warm } = KINDS[kind];
    lamp.set([x, y, z, groundY], i * 4);
    look.set([light, reachM, warm], i * 3);
  }
  const pool = new THREE.InstancedBufferGeometry(); // a square on the picture for every lamp
  pool.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
  pool.setIndex([0, 1, 2, 0, 2, 3]);
  pool.setAttribute('lamp', new THREE.InstancedBufferAttribute(lamp, 4));
  pool.setAttribute('look', new THREE.InstancedBufferAttribute(look, 3));
  pool.instanceCount = count;
  const place = { value: new THREE.Vector3() };
  const sheet = new THREE.Mesh(pool, new THREE.ShaderMaterial({
    uniforms: { place },
    depthTest: false,
    depthWrite: false,
    transparent: true,
    blending: THREE.CustomBlending,
    blendSrc: THREE.OneFactor,
    blendDst: THREE.OneFactor,
    blendEquation: THREE.AddEquation,
    vertexShader: /* glsl */ `
      attribute vec4 lamp; attribute vec3 look; uniform vec3 place;
      varying vec2 vFrom; varying vec4 vLamp; varying vec3 vLook;
      void main() {
        vFrom = position.xy * look.y; vLamp = lamp; vLook = look;
        gl_Position = vec4((lamp.xz + vFrom - place.xy) / place.z * 2.0, 0.0, 1.0);
      }`,
    // The light on level ground at a distance d from a lamp h above it falls as (1 + d2 / h2) to the power 3 / 2.
    fragmentShader: /* glsl */ `
      varying vec2 vFrom; varying vec4 vLamp; varying vec3 vLook;
      void main() {
        float h = max(vLamp.y - vLamp.w, 1.5), d2 = dot(vFrom, vFrom);
        float light = vLook.x * pow(1.0 + d2 / (h * h), -1.5) * (1.0 - smoothstep(0.5, 1.0, sqrt(d2) / vLook.y));
        gl_FragColor = light * vec4(1.0, vLook.z, vLamp.y, vLamp.w);
      }`,
  }));
  sheet.frustumCulled = false;
  const scene = new THREE.Scene().add(sheet);
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); // the shader does not use it
  let drawnAt = null;

  return {
    /** Draw again at the next update: after a lost graphics context the map comes back empty. */
    stale() {
      drawnAt = null;
    },
    /** Draw the pools round the camera, if the lamps are on and it has gone far enough. @param {THREE.Vector3} eye */
    update(renderer, eye, lampsOn) {
      if (!(lampsOn > 0) || (drawnAt && Math.hypot(eye.x - drawnAt.x, eye.z - drawnAt.z) < REDRAW_M)) return;
      drawnAt = eye.clone();
      const pixelM = LAMP_MAP.spanM / LAMP_MAP.size; // whole pixels, so a pool does not shimmer from one drawing to the next
      place.value.set(Math.round(eye.x / pixelM) * pixelM, Math.round(eye.z / pixelM) * pixelM, LAMP_MAP.spanM);
      LAMPS.lampPlace.set(place.value.toArray());
      const before = renderer.getRenderTarget();
      const colour = renderer.getClearColor(new THREE.Color());
      const alpha = renderer.getClearAlpha();
      renderer.setClearColor(0x000000, 0);
      renderer.setRenderTarget(target);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.setClearColor(colour, alpha);
      renderer.setRenderTarget(before);
    },
  };
}
