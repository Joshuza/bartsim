// The sky away from the middle of the day. Each photographed sky was taken with the sun at one height.
// This draws the one in between, from the two photos nearest it, and lays the night over them: a dark sky with
// the cities' glow along the horizon. Two pictures come out: the sky as seen, and the light it gives, in which
// the sun is capped as in skyPhoto.js skyWithoutSun.
//
// A photo is bent up or down so that its sun stands at the true height, and turned to the true bearing. Both
// pictures are drawn again only when the sun has moved by REDRAW_UP, so most frames cost nothing.
import * as THREE from 'three';
import { DAYLIGHT } from './config.js';

const CUBE_SIZE = 512; // as sharp as a 2k photo
const LIGHT_SIZE = [2048, 256]; // the width decides which shaders the materials get (environment.js SKY_WIDTH)
const REDRAW_UP = 0.1; // degrees
const DEGREE = Math.PI / 180;

const FRAGMENT = /* glsl */ `
  precision highp float;
  varying vec2 vAt;
  uniform mat3 face; // the side of the cube being drawn
  uniform float asLight;
  uniform sampler2D skyA, skyB;
  uniform vec4 placeA, placeB; // each photo's turn, its sun's height, the height to bring it to, and its strength
  uniform vec2 painted; // 1 for a photo that environment.js has prepared already
  uniform float share; // how much of B
  uniform vec3 ringA, ringB; // each photo's horizon, averaged
  uniform vec3 nightAbove, nightGlow;
  uniform vec3 ground;
  uniform float cap, colourKept;
  const float PI = 3.14159265;

  vec3 photo(sampler2D sky, vec3 d, vec4 place, vec3 ring, float prepared) {
    float up = asin(clamp(d.y, -1.0, 1.0));
    float seen = max(up, prepared > 0.5 ? -1.5 : 0.012);
    float from = place.z, to = place.y; // bend: the true height of the sun goes to the photo's
    if (seen > 0.0 && from > 0.01) seen = seen < from ? seen * to / from : to + (seen - from) * (0.5 * PI - to) / (0.5 * PI - from);
    vec2 uv = vec2(fract((atan(d.z, d.x) + place.x) / (2.0 * PI) + 0.5), seen / PI + 0.5);
    vec3 c = textureLod(sky, uv, 0.0).rgb;
    if (prepared < 0.5) c = mix(c, ring, smoothstep(0.0, 0.2, -up));
    return c * place.w;
  }
  void main() {
    vec3 d = asLight > 0.5 ? vec3(cos((vAt.x - 0.5) * 2.0 * PI) * cos((vAt.y - 0.5) * PI), sin((vAt.y - 0.5) * PI), sin((vAt.x - 0.5) * 2.0 * PI) * cos((vAt.y - 0.5) * PI))
      : normalize(face * vec3(vAt * 2.0 - 1.0, 1.0));
    vec3 c = mix(photo(skyA, d, placeA, ringA, painted.x), photo(skyB, d, placeB, ringB, painted.y), share);
    if (asLight > 0.5) {
      c = min(c, vec3(cap));
      c = mix(vec3(dot(c, vec3(1.0 / 3.0))), c, colourKept);
    }
    float height = max(d.y, 0.0);
    // The glow of the cities: strongest just above the horizon, and stronger over San Francisco and Oakland, in the middle of the line.
    c += nightAbove + nightGlow * (exp(-height * 5.0) + 0.6 * exp(-height * 22.0));
    if (asLight > 0.5 && d.y < 0.0) c = ground;
    gl_FragColor = vec4(min(c, vec3(60000.0)), 1.0);
  }`;

// WebGL's cube faces: right, up and forward of each, as three.js reads a cube it drew itself.
const FACES = [
  [[0, 0, -1], [0, -1, 0], [1, 0, 0]], [[0, 0, 1], [0, -1, 0], [-1, 0, 0]],
  [[1, 0, 0], [0, 0, 1], [0, 1, 0]], [[1, 0, 0], [0, 0, -1], [0, -1, 0]],
  [[1, 0, 0], [0, -1, 0], [0, 0, 1]], [[-1, 0, 0], [0, -1, 0], [0, 0, -1]],
].map(([r, u, f]) => new THREE.Matrix3(...r.map((_, i) => [r[i], u[i], f[i]]).flat()));

/** The mean colour just above the horizon of a photo of half or whole floats, top row first. */
export function horizonRing({ data, width, height }) {
  const read = data instanceof Uint16Array ? THREE.DataUtils.fromHalfFloat : (v) => v;
  const row = (Math.floor(height / 2) - 2) * width * 4;
  const sum = [0, 0, 0];
  for (let x = 0; x < width; x++) for (let c = 0; c < 3; c++) sum[c] += Math.min(read(data[row + x * 4 + c]), 4) / width;
  return sum;
}

/** @param {THREE.WebGLRenderer} renderer */
export function createSkyMix(renderer) {
  const background = new THREE.WebGLCubeRenderTarget(CUBE_SIZE, { type: THREE.HalfFloatType, depthBuffer: false });
  const light = new THREE.WebGLRenderTarget(...LIGHT_SIZE, { type: THREE.HalfFloatType, depthBuffer: false });
  light.texture.mapping = THREE.EquirectangularReflectionMapping;
  const uniforms = Object.fromEntries(Object.entries({
    face: new THREE.Matrix3(), asLight: 0, skyA: null, skyB: null, placeA: new THREE.Vector4(), placeB: new THREE.Vector4(), painted: new THREE.Vector2(), share: 0,
    ringA: new THREE.Vector3(), ringB: new THREE.Vector3(), nightAbove: new THREE.Vector3(), nightGlow: new THREE.Vector3(),
    ground: new THREE.Vector3(...DAYLIGHT.groundLight), cap: DAYLIGHT.skyLightCap, colourKept: DAYLIGHT.skyLightColour,
  }).map(([name, value]) => [name, { value }]));
  const scene = new THREE.Scene();
  const screen = new THREE.BufferGeometry(); // one triangle over the whole picture
  screen.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  const sheet = new THREE.Mesh(screen, new THREE.ShaderMaterial({
    uniforms, fragmentShader: FRAGMENT, depthTest: false, depthWrite: false,
    vertexShader: 'varying vec2 vAt; void main() { vAt = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }',
  }));
  sheet.frustumCulled = false;
  scene.add(sheet);
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); // the shader does not use it
  let drawn = null;

  const place = (out, sky, which, { up, bearing }) =>
    out.set((sky.sunU - 0.5) * 2 * Math.PI - bearing * DEGREE + (which === 'background' ? (sky.turn ?? 0) : 0), sky.sunUp * DEGREE, (sky.bendTo ?? Math.max(up, 0)) * DEGREE, sky.gain[which] * THREE.MathUtils.smoothstep(up, -16, -9));

  return {
    background: background.texture,
    light: light.texture,
    /** Let the next draw() draw, whatever the sun did. */
    stale() {
      drawn = null;
    },
    /**
     * @param {{a: object, b: object, share: number}} skies two photos and how much of the second
     * @param {{up: number, bearing: number}} sun in degrees
     * @param {{sky: number, view: number}} level the strengths the pictures are shown at (dayTime.js), which the night is not under
     * @param {{above: number[], glow: number[]}} night
     * @returns {boolean} whether it drew
     */
    draw({ a, b, share }, sun, level, night) {
      const key = `${a.name} ${b.name} ${Math.round(sun.up / REDRAW_UP)}`;
      if (key === drawn) return false;
      drawn = key;
      const u = uniforms;
      u.share.value = share;
      u.ringA.value.fromArray(a.ring);
      u.ringB.value.fromArray(b.ring);
      u.painted.value.set(a.painted ? 1 : 0, b.painted ? 1 : 0);
      const before = renderer.getRenderTarget();
      const { toneMapping } = renderer;
      renderer.toneMapping = THREE.NoToneMapping;
      const lay = (which, target, side) => {
        renderer.setRenderTarget(target, side);
        renderer.render(scene, camera);
      };
      for (const which of ['background', 'light']) {
        const strength = which === 'light' ? level.sky : level.view;
        u.asLight.value = which === 'light' ? 1 : 0;
        u.skyA.value = a[which];
        u.skyB.value = b[which];
        place(u.placeA.value, a, which, sun);
        place(u.placeB.value, b, which, sun);
        u.nightAbove.value.fromArray(night.above).divideScalar(strength);
        u.nightGlow.value.fromArray(night.glow).divideScalar(strength);
        if (which === 'light') lay(which, light);
        else FACES.forEach((face, i) => {
          u.face.value.copy(face);
          lay(which, background, i);
        });
      }
      renderer.toneMapping = toneMapping;
      renderer.setRenderTarget(before);
      light.texture.needsPMREMUpdate = true;
      return true;
    },
  };
}
