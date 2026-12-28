// Rain on the cab's glass, and the operator's wiper clearing it. The cab is the car model's and stays as it
// is: the drops lie on its own panes (cabGlass.js), and the wiper that sweeps them is its cab_wiper, built in place of the
// model's (wiperModel.js) and posed as its rods swing. The rain and the wiper follow PLACE.weather and PLACE.wiper, which
// environment.js writes each frame.
//
// Where the drops are, how large and how they move is worked out drop by drop in glassDrops.js, one set to the windscreen and
// one to each side window. Here each drop is drawn as a small patch lying on the pane, so it is sharp however near the eye is.
// They were drawn from a pattern of squares before, and the rows showed.
//
// What a drop looks like, from film out of cabs in rain: clear in its flat middle, and
// near its edge a tiny lens that bends the view behind it upside down (Garg and Nayar, "Photometric model of a rain drop",
// Columbia CAVE TR 2004). So a drop before the ballast is lit by the sky, and one before the sky has a thin darker edge at its
// top. Each shows last frame's picture (capture), an eighth of the screen's size, which blurs it as a drop does. At speed the
// drops are drawn out into uneven ridges along the air. Where the wiper's blade has passed only fresh specks show; it is a
// pantograph, whose blade keeps upright as it sweeps (wiperModel.js), so what it clears is the band its blade passes over.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { KEEPS_ALPHA, PLACE } from './placeLight.js';
import { CAR } from './config.js';
import { createDrops } from './glassDrops.js';
import { WIPER, wiperTurn } from './weather.js';
import { bladeAt, layoutOf, sweptBy, sweptGlsl } from './wiperModel.js';

const MOST_DROPS = { front: 8000, side: 2500 };
const SIDE_RAIN = 0.35; // the side windows meet this share of the rain
const SIDE_EDGE_M = 0.035; // a side window's black border, on which no drop shows from inside
const SURFACE_STEP_M = 0.01; // a pane's shape is kept as its depth at points this far apart
const JUMP_S = 0.5; // a longer gap than this is a new trip or place: the glass is wet as after SOAKED_S of the rain there
const SOAKED_S = 25;
const BLADE_M = 0.012; // half the width the blade wipes
const EDGE_DROPS = 70; // water the blade leaves in a line where it turns back
const WIPED_KEEPS = 0.4; // the blade leaves a thin film, on which fewer drops stand up than on the glass it never reaches
const RIM_DROPS_PER_RAD = 45; // and along the end of its reach
const PICTURE_SHARE = 0.125; // the picture behind the glass is kept at this share of the screen's width and height
const FILM = { swept: 0.05, unswept: 0.2 }; // how much of the blurred picture the wet glass itself shows

const f = (x) => x.toFixed(4);

/** The film of water on the glass between the drops, for a train's own wiper (trains.js car.wiper): it blurs a little, less where the blade has just been. */
const filmGlsl = (layout) => /* glsl */ `
uniform vec4 wiper; // x how long ago the last wipe set off, y how long ago the one before did (0: at rest), w how far it sweeps
uniform sampler2D behind; // last frame's picture, small (capture)
uniform vec3 behindSize; // the frame's width and height in pixels, and 1 once a picture is in
varying vec3 vCar;
// How long ago the blade passed this point of the glass, or a long time where it does not reach: weather.js wiperPasses.
float strokeWhen(float gone, float skew) { return pow(acos(1.0 - 2.0 * gone) / 3.14159265, 1.0 / skew); }
${sweptGlsl(layout)}
float sinceWiped(vec3 car) {
  if (wiper.y <= 0.0) return 1e4;
  float turn = sweptAngle(car.xy); // where the rods stand as the blade passes here, from where they rest
  if (turn < 0.0 || turn > wiper.w) return 1e4;
  float across = turn / wiper.w;
  float t1 = ${f(WIPER.out.lastsS)} * strokeWhen(across, ${f(WIPER.out.skew)});
  float t2 = ${f(WIPER.back.startS)} + ${f(WIPER.back.lastsS)} * strokeWhen(1.0 - across, ${f(WIPER.back.skew)});
  return wiper.x >= t2 ? wiper.x - t2 : wiper.x >= t1 ? wiper.x - t1 : wiper.y - t2;
}`;

const FILM_APPLY = /* glsl */ `
	if ( weather.y > 0.0 && behindSize.z > 0.5 ) {
		float film = weather.y * mix( ${f(FILM.swept)}, ${f(FILM.unswept)}, smoothstep( 0.0, 12.0, sinceWiped( vCar ) ) );
		gl_FragColor.rgb = mix( gl_FragColor.rgb * gl_FragColor.a, texture2D( behind, gl_FragCoord.xy / behindSize.xy, 1.0 ).rgb, film );
		gl_FragColor.a = film + gl_FragColor.a * ( 1.0 - film );
		gl_FragColor.rgb /= gl_FragColor.a;
	}`;

// A pane's drops are placed in the pane's own frame: x along it, y up, z its depth there.
const DROP_VERTEX = /* glsl */ `
attribute vec4 place; // the drop's middle, and a number of its own
attribute vec4 shape; // the way it goes, times its radius; how far it is drawn out; how the pane leans across
attribute float lean; // and upward
uniform vec2 screen; // pixels
varying vec2 vRel; // from the middle, 1 at a round drop's edge: across, and along its way
varying vec2 vOnScreen; // which way that is on the screen
varying vec2 vMiddle; // the drop's middle on the screen, 0 to 1
varying vec4 vDrop; // its number, how far drawn out, how solid it is, how much of its edge a pixel covers
vec2 onScreen(vec3 p) { vec4 c = projectionMatrix * modelViewMatrix * vec4(p, 1.0); return c.xy / max(c.w, 1e-4); }
void main() {
  float r = length(shape.xy);
  vec2 way = shape.xy / r;
  float thin = pow(shape.z, -0.27); // drawn out, it narrows
  vec2 middle = onScreen(place.xyz);
  float px = length((onScreen(place.xyz + vec3(0.0, r * thin, r * thin * lean)) - middle) * screen) * 0.5; // its radius in pixels
  float grown = max(1.0, 0.8 / max(px, 1e-3)); // no drop is drawn finer than a pixel: it is fainter instead, or it would twinkle
  vec2 rel = position.xy * 1.35;
  vec2 onPane = grown * r * thin * (vec2(way.y, -way.x) * rel.x + way * rel.y * shape.z);
  vec3 p = place.xyz + vec3(onPane, onPane.x * shape.w + onPane.y * lean);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  vRel = rel;
  vOnScreen = (gl_Position.xy / max(gl_Position.w, 1e-4) - middle) * screen;
  vMiddle = middle * 0.5 + 0.5;
  vDrop = vec4(place.w, shape.z, 1.0 / (grown * grown), 1.0 / max(px * grown, 0.8));
}`;

/**
 * How far a point is from a drop's middle, 1 at its edge. No drop is round: its edge wavers, each its own way, and one drawn out
 * is fatter at its head and ragged behind. `rel` across and along its way, `seed` its number, `drawnOut` how far drawn out, 1 round.
 */
export const DROP_OUTLINE = /* glsl */ `
float dropOutline(vec2 rel, float seed, float drawnOut) {
  float own = seed * 6.2832;
  float at = atan(rel.y, rel.x);
  float drawn = min(1.0, drawnOut - 1.0);
  float edge = 0.98 + 0.10 * sin(2.0 * at + own * 7.0) + 0.07 * sin(3.0 * at + own * 13.0) + 0.04 * sin(5.0 * at + own * 29.0);
  vec2 q = rel;
  q.x += drawn * 0.22 * sin(rel.y * (2.2 + 2.0 * seed) + own * 5.0); // it bends
  q.x /= 1.0 - drawn * 0.45 * smoothstep(0.5, -1.2, rel.y);
  return length(q) / edge;
}`;

const DROP_FRAGMENT = /* glsl */ `
uniform sampler2D behind;
uniform vec3 behindSize;
uniform vec4 window; // the pane on the screen: its middle and half its size, 0 to 1
uniform vec3 haze;
uniform vec4 dayLevels;
varying vec2 vRel;
varying vec2 vOnScreen;
varying vec2 vMiddle;
varying vec4 vDrop;
${DROP_OUTLINE}
void main() {
  float d = dropOutline(vRel, vDrop.x, vDrop.y);
  float cover = 1.0 - smoothstep(1.0 - 1.4 * vDrop.w, 1.0 + 0.4 * vDrop.w, d);
  if (cover <= 0.0) discard;
  float bend = smoothstep(0.15, 1.0, d); // flat in the middle, a lens toward the edge
  vec2 out1 = vOnScreen / max(length(vOnScreen), 1e-3);
  vec2 uv = mix(vMiddle, window.xy, 0.5 * bend) - out1 * bend * 0.8 * window.zw;
  vec2 lo = max(window.xy - window.zw, 0.004), hi = min(window.xy + window.zw, 0.996);
  vec3 sky = haze * dayLevels.y;
  vec3 seen = behindSize.z > 0.5 ? texture2D(behind, clamp(uv, lo, hi), 0.5).rgb : sky * 0.6;
  float up = out1.y * bend;
  float rim = smoothstep(0.55, 0.95, d);
  // Its upper edge shows the ground and is darker, its lower edge the sky, so it stands out before either.
  vec3 colour = seen * (1.05 - 0.72 * rim * smoothstep(-0.3, 0.9, out1.y)) + sky * (0.12 * bend + 0.5 * smoothstep(0.2, 0.9, -up) * smoothstep(1.05, 0.8, d));
  gl_FragColor = vec4(colour, cover * vDrop.z * mix(0.72, 0.97, bend));
}`;

/**
 * The shape of a pane, or of panes side by side: how deep the glass is at each point across and up, read from its triangles.
 * @param {THREE.Mesh[]} panes placed in the car's frame
 * @param {'front' | 'side'} facing
 */
export function paneShape(panes, facing) {
  const corners = [];
  const p = new THREE.Vector3();
  for (const { geometry, matrix } of panes) {
    const { position } = geometry.attributes;
    const count = geometry.index?.count ?? position.count;
    for (let i = 0; i < count; i++) {
      p.fromBufferAttribute(position, geometry.index ? geometry.index.getX(i) : i).applyMatrix4(matrix);
      corners.push(facing === 'front' ? [p.x, p.y, p.z] : [p.z, p.y, p.x]);
    }
  }
  const lows = (i) => corners.reduce((low, c) => Math.min(low, c[i]), Infinity);
  const highs = (i) => corners.reduce((high, c) => Math.max(high, c[i]), -Infinity);
  const box = { u0: lows(0), v0: lows(1), u1: highs(0), v1: highs(1) };
  const outward = Math.sign(lows(2) + highs(2)) || 1; // a side window's outside is away from the middle of the car
  const outer = facing === 'front' ? 1 : outward;
  const cols = Math.ceil((box.u1 - box.u0) / SURFACE_STEP_M) + 1, rows = Math.ceil((box.v1 - box.v0) / SURFACE_STEP_M) + 1;
  const depth = new Float32Array(cols * rows).fill(NaN);
  for (let i = 0; i < corners.length; i += 3) {
    const [a, b, c] = [corners[i], corners[i + 1], corners[i + 2]];
    const area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
    if (Math.abs(area) < 1e-10) continue; // the pane's own thickness, seen end on
    const col = (x, round) => round((x - box.u0) / SURFACE_STEP_M);
    const row = (y, round) => round((y - box.v0) / SURFACE_STEP_M);
    for (let w = row(Math.min(a[1], b[1], c[1]), Math.ceil); w <= row(Math.max(a[1], b[1], c[1]), Math.floor); w++) {
      for (let k = col(Math.min(a[0], b[0], c[0]), Math.ceil); k <= col(Math.max(a[0], b[0], c[0]), Math.floor); k++) {
        const x = box.u0 + k * SURFACE_STEP_M, y = box.v0 + w * SURFACE_STEP_M;
        const sb = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / area;
        const sc = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / area;
        if (sb < -1e-6 || sc < -1e-6 || sb + sc > 1 + 1e-6) continue;
        const z = a[2] + sb * (b[2] - a[2]) + sc * (c[2] - a[2]);
        const at = w * cols + k;
        if (!(z * outer <= depth[at] * outer)) depth[at] = z; // the outermost, where there is more than one
      }
    }
  }
  const at = (u, v) => {
    const x = (u - box.u0) / SURFACE_STEP_M, y = (v - box.v0) / SURFACE_STEP_M;
    if (x < 0 || y < 0 || x >= cols - 1 || y >= rows - 1) return -1;
    return Math.floor(y) * cols + Math.floor(x);
  };
  /** Writes the depth here and how it changes across and up; false off the glass. */
  const lie = (us, vs, i, out) => { // point i of two lists: handing over the numbers themselves makes new ones, for every drop, every frame
    const u = us[i], v = vs[i];
    const k = at(u, v);
    if (k < 0) return false;
    const here = depth[k];
    const across = depth[k + 1] - here, up = depth[k + cols] - here;
    const sum = here + across + up + depth[k + cols + 1];
    if (sum !== sum) return false; // a corner is off the glass
    const x = (u - box.u0) / SURFACE_STEP_M, y = (v - box.v0) / SURFACE_STEP_M;
    out[0] = here + across * (x - Math.floor(x)) + up * (y - Math.floor(y));
    out[1] = across / SURFACE_STEP_M;
    out[2] = up / SURFACE_STEP_M;
    return true;
  };
  const oneU = new Float64Array(1), oneV = new Float64Array(1), scratch = [0, 0, 0];
  return { box, lie, has: (u, v) => { oneU[0] = u; oneV[0] = v; return lie(oneU, oneV, 0, scratch); } };
}

const AIR = {
  front: (u, v, out) => { // up the windscreen and out to its sides, more to the side the farther from the middle
    const side = Math.max(-1, Math.min(1, u / 0.9)) * 1.1;
    const size = Math.sqrt(side * side + 0.75 * 0.75);
    out[0] = side / size;
    out[1] = 0.75 / size;
  },
  side: (u, v, out) => { // back along the side windows, a little up
    out[0] = -0.995;
    out[1] = 0.1;
  },
};
const ACROSS = { // a pane's frame in the car's: x along it, y up, z its depth
  front: new THREE.Matrix4(),
  side: new THREE.Matrix4().set(0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1),
};

/** The drops on one pane: worked out (glassDrops.js) and drawn. */
function createWetPane(panes, facing, uniforms, keeps) {
  const shape = paneShape(panes, facing);
  const most = MOST_DROPS[facing];
  const { box } = shape;
  const edge = facing === 'side' ? SIDE_EDGE_M : 0;
  const has = (u, v) => u > box.u0 + edge && u < box.u1 - edge && v > box.v0 + edge && v < box.v1 - edge && shape.has(u, v);
  const drops = createDrops({ box, has, airAlong: AIR[facing], keeps }, most);
  const floats = new THREE.InstancedInterleavedBuffer(new Float32Array(most * 9), 9).setUsage(THREE.DynamicDrawUsage);
  const geometry = new THREE.InstancedBufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3));
  geometry.setIndex([0, 1, 2, 0, 2, 3]);
  geometry.setAttribute('place', new THREE.InterleavedBufferAttribute(floats, 4, 0));
  geometry.setAttribute('shape', new THREE.InterleavedBufferAttribute(floats, 4, 4));
  geometry.setAttribute('lean', new THREE.InterleavedBufferAttribute(floats, 1, 8));
  geometry.instanceCount = 0;
  const window4 = new THREE.Vector4(0.5, 0.5, 0.5, 0.5);
  const material = new THREE.ShaderMaterial({ name: 'cab_drops', vertexShader: DROP_VERTEX, fragmentShader: DROP_FRAGMENT, uniforms: { ...uniforms, window: { value: window4 } }, transparent: true, ...KEEPS_ALPHA, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = 'cab_drops';
  mesh.frustumCulled = false; // it stays in the scene dry too, with nothing to draw, so its shader is ready before the first rain
  mesh.matrixAutoUpdate = false;
  mesh.matrix.copy(ACROSS[facing]);
  mesh.renderOrder = Math.max(...panes.map((pane) => pane.renderOrder)) + 1; // over the glass, under the wiper (drawOverGlass)
  const corner = new THREE.Vector3();
  const lying = [0, 0, 0];
  shape.lie([(box.u0 + box.u1) / 2], [(box.v0 + box.v1) / 2], 0, lying);
  const middleDepth = lying[0];
  mesh.onBeforeRender = (renderer, scene, camera) => { // where the pane is on the screen, for its drops to show the view through it
    let x0 = 1, y0 = 1, x1 = 0, y1 = 0;
    for (let i = 0; i < 4; i++) {
      corner.set(i & 1 ? box.u1 : box.u0, i & 2 ? box.v1 : box.v0, middleDepth).applyMatrix4(mesh.matrixWorld).applyMatrix4(camera.matrixWorldInverse);
      if (corner.z > -0.05) { x0 = y0 = 0; x1 = y1 = 1; break; } // it goes past the eye
      corner.applyMatrix4(camera.projectionMatrix);
      x0 = Math.min(x0, corner.x * 0.5 + 0.5); x1 = Math.max(x1, corner.x * 0.5 + 0.5);
      y0 = Math.min(y0, corner.y * 0.5 + 0.5); y1 = Math.max(y1, corner.y * 0.5 + 0.5);
    }
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(1, x1); y1 = Math.min(1, y1);
    window4.set((x0 + x1) / 2, (y0 + y1) / 2, Math.max(0.01, (x1 - x0) / 2), Math.max(0.01, (y1 - y0) / 2));
  };
  return {
    mesh,
    drops,
    /** Hands the drops to the graphics card. */
    show() {
      const { array } = floats;
      let n = 0;
      for (let i = 0; i < drops.count; i++) {
        if (!shape.lie(drops.u, drops.v, i, lying)) continue;
        const o = n++ * 9;
        const way = drops.r[i] / (Math.sqrt(drops.du[i] * drops.du[i] + drops.dv[i] * drops.dv[i]) || 1);
        array[o] = drops.u[i]; array[o + 1] = drops.v[i]; array[o + 2] = lying[0]; array[o + 3] = drops.seed[i];
        array[o + 4] = drops.du[i] * way; array[o + 5] = drops.dv[i] * way; array[o + 6] = drops.long[i]; array[o + 7] = lying[1];
        array[o + 8] = lying[2];
      }
      geometry.instanceCount = n;
      floats.clearUpdateRanges();
      floats.addUpdateRange(0, n * 9);
      floats.needsUpdate = true;
    },
  };
}

/** Copies the frame into a small picture for the drops to show (capture). */
function createPictureCopy() {
  const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const copy = new FullScreenQuad(new THREE.ShaderMaterial({
    uniforms: { picture: { value: null } },
    vertexShader: 'varying vec2 vUv;\nvoid main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: 'uniform sampler2D picture;\nvarying vec2 vUv;\nvoid main() { gl_FragColor = vec4(min(texture2D(picture, vUv).rgb, vec3(8.0)), 1.0); }',
    depthTest: false,
    depthWrite: false,
  }));
  return { target, copy };
}

/**
 * The wiper lies on the outside of the glass, the drops between it and the eye, so drawn in the usual order the drops
 * showed on its blade and arm. Its parts go into the see-through pass, still solid, after the glass: the glass
 * writes no depth, so the wiper covers the drops there. Its material is copied first, in case other parts share it.
 * @param {THREE.Object3D} wiper the cab's wiper (cab_wiper)
 * @param {THREE.Object3D} glass the cab's glass (cabGlass.js group)
 */
export function drawOverGlass(wiper, glass) {
  let glassOrder = 0;
  glass.traverse((part) => (glassOrder = Math.max(glassOrder, part.renderOrder)));
  wiper.traverse((part) => {
    if (!part.isMesh) return;
    const material = part.material.clone();
    material.onBeforeCompile = part.material.onBeforeCompile; // which a clone leaves out
    material.defines = { ...part.material.defines }; // as it does these: CAB_LIT and BAKED_SUN (cabLight.js), the sRGB decode (textures.js)
    material.customProgramCacheKey = part.material.customProgramCacheKey;
    material.transparent = true; // opacity stays 1
    part.material = material;
    part.renderOrder = glassOrder + 1;
  });
}

/**
 * @param {THREE.Material} material the cab panes' (cabGlass.js)
 * @param {THREE.Mesh | null} cabWiper the cab's copy of the wiper (car.js)
 * @param {THREE.Object3D} car the lead car, whose frame the drops and the wiper are placed in
 * @param {THREE.Group} glass the cab's panes (cabGlass.js group), which the drops are added to
 */
export function createCabRain(material, cabWiper, car, glass) {
  const toCar = new THREE.Matrix4();
  const picture = createPictureCopy();
  const uniforms = { behind: { value: picture.target.texture }, behindSize: { value: new THREE.Vector3(1, 1, 0) }, screen: { value: new THREE.Vector2(1, 1) }, haze: { value: PLACE.haze }, dayLevels: { value: PLACE.dayLevels } };
  const wiping = Boolean(cabWiper?.isMesh);
  const layout = layoutOf(CAR.wiper);
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { toCar: { value: toCar }, wiper: { value: PLACE.wiper }, behind: uniforms.behind, behindSize: uniforms.behindSize }); // the weather is every material's (placeLight.js)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform mat4 toCar;\nvarying vec3 vCar;')
      .replace('#include <project_vertex>', '#include <project_vertex>\n\tvCar = ( toCar * modelMatrix * vec4( transformed, 1.0 ) ).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <clipping_planes_pars_fragment>', `#include <clipping_planes_pars_fragment>\n${filmGlsl(layout)}`) // after the haze's and the weather's uniforms
      .replace('#include <opaque_fragment>', `#include <opaque_fragment>\n${FILM_APPLY}`);
  };
  material.customProgramCacheKey = () => 'cab_rain_film';

  const keeps = (u, v) => (wiping && sweptBy(layout, u, v) ? WIPED_KEEPS : 1); // on the windscreen
  // The windscreen's panes together, and each side window; not the door to the saloon, which no rain reaches.
  const named = (pattern) => glass.children.filter((pane) => pattern.test(pane.name));
  const panes = [[/^(windshield_glass_|end_door_glass)/, 'front'], [/^cab_side_glass_left/, 'side'], [/^cab_side_glass_right/, 'side']]
    .filter(([pattern]) => named(pattern).length)
    .map(([pattern, facing]) => ({ facing, ...createWetPane(named(pattern), facing, uniforms, facing === 'front' ? keeps : undefined) }));
  for (const { mesh } of panes) glass.add(mesh);
  const windscreen = panes.find(({ facing }) => facing === 'front');

  let shownAngle = 0;
  if (wiping) cabWiper.userData.wiper?.pose(0, -1); // its poses are worked out now, as the game loads, not at the first wipe
  let lastClock = null;
  let lastWet = 0;

  /** The blade has gone from one angle to another: the drops in its way are gone, and some of their water is left where it ends. */
  function sweep(from, to, sweepRad) {
    const [low, high] = [Math.min(from, to), Math.max(from, to)];
    const { drops } = windscreen;
    const wide = BLADE_M / layout.lengthM; // the blade's half width, as an angle of the rods
    drops.clear((u, v) => {
      const passed = sweptBy(layout, u, v, wide);
      return passed !== null && passed.angle > low - wide && passed.angle < high + wide;
    });
    const leave = (angle, s) => drops.land(...bladeAt(layout, angle, s), 0.0007 + 0.0022 * Math.random() ** 3);
    // Water gathers beyond both ends of the blade, more at its upper end, which the air pushes it toward.
    for (let n = (high - low) * RIM_DROPS_PER_RAD + Math.random(); n >= 1; n--) leave(low + (high - low) * Math.random(), Math.random() < 0.7 ? layout.bladeM + 0.004 + 0.03 * Math.random() ** 2 : -0.004 - 0.02 * Math.random() ** 2);
    if (to < from && from >= sweepRad * 0.985 && to < sweepRad * 0.985) for (let n = 0; n < EDGE_DROPS; n++) leave(sweepRad + (0.02 + 0.03 * Math.random() ** 2) / layout.lengthM, layout.bladeM * Math.random());
  }

  return {
    /**
     * Once a frame in the cab view: the drops as the rain, the air and the wiper move them, and the wiper where the cycle has it.
     * @param {number} speedMps the train's
     * @param {number} clock the run's, seconds
     */
    update(speedMps, clock) {
      toCar.copy(car.matrixWorld).invert();
      const wet = PLACE.weather[1];
      const [sinceS, beforeS, rain, sweepRad] = PLACE.wiper;
      const angle = wiping && beforeS > 0 ? wiperTurn(sinceS, sweepRad, rain) : 0;
      const dt = lastClock === null ? Infinity : clock - lastClock;
      if (dt !== 0) {
        const falls = wet > 0 && wet >= lastWet ? rain : 0; // under cover the glass only dries (environment.js)
        for (const { drops, facing, show } of panes) {
          const here = facing === 'front' ? falls : falls * SIDE_RAIN;
          if (dt < 0 || dt > JUMP_S) {
            drops.empty();
            if (here) drops.soak(SOAKED_S, here, speedMps);
          } else if (wet > 0 || drops.count) drops.step(dt, here, speedMps);
          else continue;
          if (windscreen?.drops === drops && angle !== shownAngle) sweep(shownAngle, angle, sweepRad);
          show();
        }
        lastClock = clock;
        lastWet = wet;
      }
      if (!wiping || angle === shownAngle) return;
      // The rods swing toward the middle of the car, +x from the operator's side; the rubber leans back from the way it goes.
      cabWiper.userData.wiper?.pose(angle, angle > shownAngle ? 1 : -1);
      shownAngle = angle;
    },

    /**
     * After the frame is drawn, while there is rain on the glass: keep a small copy of it, for the drops to show next frame.
     * @param {THREE.WebGLRenderer} renderer
     * @param {THREE.Texture} frame the frame's picture (grade.js picture)
     */
    capture(renderer, frame) {
      if (!(PLACE.weather[1] > 0) || !frame?.image) return;
      const { width, height } = frame.image;
      const w = Math.max(1, Math.round(width * PICTURE_SHARE));
      const h = Math.max(1, Math.round(height * PICTURE_SHARE));
      if (picture.target.width !== w || picture.target.height !== h) picture.target.setSize(w, h);
      uniforms.behindSize.value.set(width, height, 1);
      uniforms.screen.value.set(width, height);
      picture.copy.material.uniforms.picture.value = frame;
      const previous = renderer.getRenderTarget();
      renderer.setRenderTarget(picture.target);
      picture.copy.render(renderer);
      renderer.setRenderTarget(previous);
    },
  };
}
