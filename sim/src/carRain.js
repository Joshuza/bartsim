// Rain on the windows of the cars, from a seat and from outside. Where the drops are and how they move is worked out drop
// by drop, as on the cab's glass (glassDrops.js), for one patch of glass 2.2 m long. The patch is drawn into a picture each step,
// and every side window and door window of every car reads its own part of that picture, so a train costs no more than one window.
// The picture's two ends meet, and each car starts somewhere else along it.
//
// Checked against film from inside trains: a Danish regional train under way
// (youtube KhnwxEJyAcU, 0:41 of the part kept) and a German S-Bahn standing (youtube WZA5Ki6a2Cw). Standing, the drops are round and
// clear with a bright crescent at the foot, where the sky shows upside down; before the sky they are darker than it. Under way fat
// drops run down and back and leave chains of beads.
import * as THREE from 'three';
import { DROP_OUTLINE } from './cabRain.js';
import { COVER } from './coverMap.js';
import { createDrops } from './glassDrops.js';
import { PLACE } from './placeLight.js';
import { DETAIL } from './qualityLevels.js';

const PATCH = { longM: 2.2, footM: 1.82, highM: 1.15 }; // the panes of both trains stand between 1.87 and 2.91 m in the car's frame
const PICTURE_PX = [2048, 1024];
const MOST_DROPS = 3200;
const SHARE = 0.22; // GUESS: of the rain a windscreen would meet; as thick as in the film with WASTES_M_S
const WASTES_M_S = 0.00004; // GUESS: the radius a drop loses in a second to the air, or the glass would fill with specks
const AIR_SHARE = 0.6; // GUESS from the film: the air along the cars' sides, slowed by the train ahead, against that at the cab's
const BEAD_EVERY_M = 0.02; // a running drop leaves a bead about this often, by the film
const LAMPS = 0.08; // GUESS by eye: what the lamps in and by the car light in a drop, which is all that shows one at night
const STEP_S = 0.045; // the drops move and are drawn this often: every third frame at 60 a second. Each time costs about 0.3 ms at Balanced
const JUMP_S = 0.5; // a longer gap than this is a new trip or view: the glass is wet as after SOAKED_S of the rain there
const SOAKED_S = 25;
const FLOATS = 6;

const f = (x) => x.toFixed(4);

/** What every pane reads. */
const uniforms = {
  carDrops: { value: null }, // the patch: red and green how the water leans times how much covers, blue how near a drop's edge, alpha how much covers
  carDropsOn: { value: 0 },
  trainAhead: { value: new THREE.Vector3(0, 0, 1) }, // the way the player's train points
};

const PARS = /* glsl */ `
uniform sampler2D carDrops;
uniform float carDropsOn;
varying vec4 vWetPane; // along the car toward its front, up, 1 where the pane faces sideways, which way the train goes`;

// Drawn over the pane: a drop hides what is behind it at its edge and hardly at all in its flat middle.
const APPLY = /* glsl */ `
	if ( carDropsOn > 0.5 ) {
		vec2 wetAt = vec2( vWetPane.x * sign( vWetPane.w ) / ${f(PATCH.longM)}, ( vWetPane.y - ${f(PATCH.footM)} ) / ${f(PATCH.highM)} );
		vec4 drop = texture2D( carDrops, wetAt );
		drop *= step( 0.7, vWetPane.z );
		if ( drop.a > 0.004 ) {
			float up = drop.g / drop.a * 2.0 - 1.0, rim = drop.b / drop.a;
			float foot = smoothstep( 0.15, 0.75, - up ), top = smoothstep( 0.0, 0.7, up );
			vec3 dropLight = haze * dayLevels.y * ( 0.45 + 0.75 * foot - 0.33 * top ) + ${f(LAMPS)} * ( 0.3 + foot );
			float hides = smoothstep( 0.08, 0.6, drop.a ) * ( 0.22 + 0.68 * max( rim, foot ) );
			float over = hides + gl_FragColor.a * ( 1.0 - hides );
			gl_FragColor = vec4( ( dropLight * hides + gl_FragColor.rgb * gl_FragColor.a * ( 1.0 - hides ) ) / over, over );
		}
	}`;

// A pane's corners know their place on the car (placePanes). Which way the train goes is the car's own turn against it.
const PLACED = /* glsl */ `
	#ifdef USE_INSTANCING
		mat4 wetCar = modelMatrix * instanceMatrix;
		float wetFrom = float( gl_InstanceID ) * 0.83; // each car starts somewhere else along the patch
	#else
		mat4 wetCar = modelMatrix;
		float wetFrom = 0.0;
	#endif
	vWetPane = vec4( onCar.x + wetFrom, onCar.yz, dot( wetCar[2].xyz, trainAhead ) );`;

const WET_PANE = /^(fotf|legacy)_glass_(side|door)$/;
/** Whether a car model's material is the glass of its sides, which the rain meets. */
export const isWetPane = (material) => WET_PANE.test(material.name ?? '');

/**
 * Write each side pane's place on the car into its corners: metres along it, metres up, and how far it faces sideways. The model
 * may store a pane in units of its own, and its pieces are later put together in other frames (carBatch.js), so this comes first.
 * @param {THREE.Object3D} car a car model with its doors shut
 */
export function placePanes(car) {
  car.updateWorldMatrix(true, true);
  const toCar = new THREE.Matrix4();
  const turn = new THREE.Matrix3();
  const at = new THREE.Vector3();
  const faces = new THREE.Vector3();
  car.traverse((pane) => {
    if (!pane.isMesh || !isWetPane(pane.material) || pane.geometry.attributes.onCar) return;
    pane.geometry = pane.geometry.clone(); // panes may share one shape
    const { position, normal } = pane.geometry.attributes;
    toCar.copy(car.matrixWorld).invert().multiply(pane.matrixWorld);
    turn.getNormalMatrix(toCar);
    const places = new Float32Array(position.count * 3);
    for (let i = 0; i < position.count; i++) {
      at.fromBufferAttribute(position, i).applyMatrix4(toCar);
      faces.fromBufferAttribute(normal, i).applyMatrix3(turn).normalize();
      places.set([at.z + Math.sign(at.x) * 0.31, at.y, Math.abs(faces.x)], i * 3); // the two sides are not alike
    }
    pane.geometry.setAttribute('onCar', new THREE.BufferAttribute(places, 3));
  });
}

/** Have the pane's shader show the drops on its glass. After whatever else changes that shader. Its meshes need placePanes. @param {THREE.Material} material */
export function rainOnPane(material) {
  const before = material.onBeforeCompile;
  const keyBefore = material.customProgramCacheKey;
  material.onBeforeCompile = function (shader, renderer) {
    before.call(this, shader, renderer);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform vec3 trainAhead;\nattribute vec3 onCar;\nvarying vec4 vWetPane;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>${PLACED}`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <clipping_planes_pars_fragment>', `#include <clipping_planes_pars_fragment>${PARS}`)
      .replace('#include <opaque_fragment>', `#include <opaque_fragment>${APPLY}`);
  };
  material.customProgramCacheKey = function () { return `${keyBefore.call(this)} rain on pane`; };
  material.needsUpdate = true;
}

// A drop on the patch, laid flat: position in the picture, and the water's lean and nearness to its edge as colours.
const DROP_VERTEX = /* glsl */ `
attribute vec4 place; // the drop's middle on the patch in metres, a number of its own, how far it is drawn out
attribute vec2 way; // the way it goes, times its radius
varying vec2 vRel;
varying vec2 vFromMiddle;
varying vec4 vDrop;
void main() {
  float r = length(way);
  vec2 ahead = way / r;
  float thin = pow(place.w, -0.27); // drawn out, it narrows
  float px = r * thin * ${f(PICTURE_PX[1] / PATCH.highM)}; // its radius in the picture
  float grown = max(1.0, 0.9 / px);
  vRel = position.xy * 1.35;
  vFromMiddle = grown * r * thin * (vec2(ahead.y, -ahead.x) * vRel.x + ahead * vRel.y * place.w);
  gl_Position = vec4((place.xy + vFromMiddle) / vec2(${f(PATCH.longM)}, ${f(PATCH.highM)}) * 2.0 - 1.0, 0.0, 1.0);
  vDrop = vec4(place.z, place.w, 1.0 / (grown * grown), 1.0 / max(px * grown, 0.9));
}`;
const DROP_FRAGMENT = /* glsl */ `
varying vec2 vRel;
varying vec2 vFromMiddle;
varying vec4 vDrop;
${DROP_OUTLINE}
void main() {
  float d = dropOutline(vRel, vDrop.x, vDrop.y);
  float cover = (1.0 - smoothstep(1.0 - 1.2 * vDrop.w, 1.0 + 0.6 * vDrop.w, d)) * vDrop.z;
  if (cover <= 0.0) discard;
  vec2 lean = vFromMiddle / max(length(vFromMiddle), 1e-6) * smoothstep(0.1, 0.95, d);
  gl_FragColor = vec4(vec3(lean * 0.5 + 0.5, smoothstep(0.45, 0.95, d)) * cover, cover);
}`;

/** Whether an open-air station's roof keeps the rain off this place (coverMap.js; rain.js underRoof, for the drops that fall). */
export function roofOver({ x, y, z }) {
  const { coverMap: { value: map }, coverOrigin: { value: from }, coverAlong: { value: along }, coverAcross: { value: across }, coverLevel: { value: level } } = COVER;
  if (!map || level.w < 0.5) return false;
  const u = (x - from.x) * along.x + (z - from.y) * along.y, v = (x - from.x) * across.x + (z - from.y) * across.y;
  if (!(u >= 0 && v >= 0 && u < 1 && v < 1)) return false;
  const { data, width, height } = map.image;
  const cell = 2 * (Math.floor(v * height) * width + Math.floor(u * width)); // coverPicture's: the share covered, then the roof's height
  const over = y - level.x - level.y * u;
  return data[cell] > 127 && over > -1.5 && over < data[cell + 1] * level.z;
}

/**
 * The drops on one train's windows, which every other train shares.
 * @param {THREE.Object3D} lead the player's lead car, whose front is toward its own +z
 */
export function createCarRain(lead) {
  const box = { u0: 0, v0: 0, u1: PATCH.longM, v1: PATCH.highM };
  const airAlong = (u, v, out) => { out[0] = -0.995; out[1] = 0.1; }; // back along the car, a little up, as on the cab's side windows
  const drops = createDrops({ box, has: (u, v) => v > 0 && v < PATCH.highM, airAlong, wraps: true, beadEveryM: BEAD_EVERY_M, wastesM_S: WASTES_M_S, longestStepS: STEP_S * 1.5 }, MOST_DROPS);
  const floats = new THREE.InstancedInterleavedBuffer(new Float32Array(MOST_DROPS * 1.1 * FLOATS), FLOATS).setUsage(THREE.DynamicDrawUsage);
  const geometry = new THREE.InstancedBufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3));
  geometry.setIndex([0, 1, 2, 0, 2, 3]);
  geometry.setAttribute('place', new THREE.InterleavedBufferAttribute(floats, 4, 0));
  geometry.setAttribute('way', new THREE.InterleavedBufferAttribute(floats, 2, 4));
  geometry.instanceCount = 0;
  const material = new THREE.ShaderMaterial({ name: 'car_drops', vertexShader: DROP_VERTEX, fragmentShader: DROP_FRAGMENT, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, depthTest: false, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true });
  const patch = new THREE.Mesh(geometry, material);
  patch.frustumCulled = false;
  const eye = new THREE.OrthographicCamera();
  const picture = new THREE.WebGLRenderTarget(1, 1, { depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, wrapS: THREE.RepeatWrapping, anisotropy: 4 });
  uniforms.carDrops.value = picture.texture;
  const clearColour = new THREE.Color();
  let lastClock = null;
  let lastWet = 0;
  let toDraw = false; // in dry weather nothing here is ever drawn

  /** Hands the drops to the graphics card; one that lies over the patch's end is drawn at the other end too. */
  function fill() {
    const { array } = floats;
    const room = array.length / FLOATS;
    let n = 0;
    for (let i = 0; i < drops.count; i++) {
      const reach = drops.r[i] * drops.long[i] * 1.4;
      const at = drops.u[i];
      const again = at < reach ? at + PATCH.longM : at > PATCH.longM - reach ? at - PATCH.longM : null;
      const way = drops.r[i] / (Math.sqrt(drops.du[i] ** 2 + drops.dv[i] ** 2) || 1);
      for (const u of again === null ? [at] : [at, again]) {
        if (n >= room) break;
        const o = n++ * FLOATS;
        array[o] = u; array[o + 1] = drops.v[i]; array[o + 2] = drops.seed[i]; array[o + 3] = drops.long[i];
        array[o + 4] = drops.du[i] * way; array[o + 5] = drops.dv[i] * way;
      }
    }
    geometry.instanceCount = n;
    floats.clearUpdateRanges();
    floats.addUpdateRange(0, n * FLOATS);
    floats.needsUpdate = true;
  }

  return {
    /**
     * Once a frame while the cars are seen from a seat or from outside.
     * @param {number} speedMps the train's
     * @param {number} clock the run's, seconds
     * @param {{x: number, y: number, z: number}} at the middle of the car nearest the eye: under a roof no rain lands on it
     */
    update(speedMps, clock, at) {
      if (!DETAIL.windowRain) { // Light goes without; back on, the glass is wet again at once
        drops.empty();
        uniforms.carDropsOn.value = 0;
        toDraw = false;
        lastClock = null;
        return;
      }
      uniforms.trainAhead.value.setFromMatrixColumn(lead.matrixWorld, 2);
      const dt = lastClock === null ? Infinity : clock - lastClock;
      if (dt >= 0 && dt < STEP_S) return;
      const wet = PLACE.weather[1];
      const falls = wet > 0 && wet >= lastWet && !roofOver(at) ? PLACE.wiper[2] * SHARE : 0; // under cover the glass only dries (environment.js)
      const had = drops.count;
      if (dt < 0 || dt > JUMP_S) {
        drops.empty();
        if (falls) drops.soak(SOAKED_S, falls, speedMps * AIR_SHARE);
      } else if (falls || had) drops.step(dt, falls, speedMps * AIR_SHARE);
      lastClock = clock;
      lastWet = wet;
      uniforms.carDropsOn.value = drops.count ? 1 : 0;
      if (!drops.count && !had) return;
      fill();
      toDraw = true;
    },

    /** Before a frame is drawn: the patch's picture, if the drops have moved. @param {THREE.WebGLRenderer} renderer */
    draw(renderer) {
      if (!toDraw) return;
      toDraw = false;
      if (drops.count && picture.width !== PICTURE_PX[0]) picture.setSize(...PICTURE_PX);
      const previous = renderer.getRenderTarget();
      const alpha = renderer.getClearAlpha();
      renderer.getClearColor(clearColour);
      renderer.setRenderTarget(picture);
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      renderer.render(patch, eye);
      renderer.setClearColor(clearColour, alpha);
      renderer.setRenderTarget(previous);
    },
  };
}
