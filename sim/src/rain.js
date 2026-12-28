// Falling rain round the camera: soft streaks in boxes that move with the eye, drawn in one call. Each falls at a
// raindrop's speed and leans with the wind; where it leaves its box it comes back in at the other side, all on the graphics
// card, so a frame costs the processor next to nothing. It shows only where the camera has daylight: none falls in a tunnel or a
// station underground, nor under an open-air station's roof (its roof map, coverMap.js), nor in the two halls below.
//
// How fast the drops fall is the weather's (weather.js dropMps, from Gunn and Kinzer 1949). A streak is the path a drop makes,
// as the moving eye sees it, in the time the eye blurs together: upright when the train stands, slanting back and lengthening
// as it speeds up, near level at 70 mph. A drop's light is spread over its whole streak, so a long one is faint: film of
// a wet BART ride (I6tJzi9FQKY) and from a cab in a storm (B8vMSDY5WkI) shows a soft moving veil and no bright lines. The streaks
// were thin white lines before, all of one kind. Now the near ones are wide, blurred and few, and the far ones fine and many.
// How bright, how many and how wide are GUESSES by eye against that film.
import * as THREE from 'three';
import { KEEPS_ALPHA, PLACE } from './placeLight.js';
import { COVER } from './coverMap.js';
import { HALL_GLSL } from './sfoHall.js';

const STREAKS = 6000; // in the heaviest rain; lighter rain draws a share of them
const BOX_M = 14; // the nearest streaks' box round the eye, this long each way
const FARTHER = [1, 2.2, 4.5]; // and those of the ones behind, times as large
const SHARES = [0.12, 0.45]; // this share of the streaks is in the nearest box, and up to this in the first two
const EXPOSURE_S = 0.04; // how long a drop's path the eye sees as one streak
const WIDE_M = 0.005; // a streak up close, which the eye never has sharp; see BLUR
const BLUR = 0.0019; // the least width, for each metre away: the haze and the eye soften the far ones
const NEAR_M = { cab: 0.4, other: 2.5 }; // none nearer than this: in the cab none inside the car's body, elsewhere none inside the car round a seat
const BODY = { halfWidthM: 1.65, floorM: -0.6, roofM: 3.9 }; // round a car's body in its own frame (BART cars are 3.2 m wide)
// San Bruno's hall is closed, but the line counts as open air at its end and in its middle, so the eye has daylight in there.
// Between its walls and under its roof (8 m over the rails): a point on the main track at one end of the platform, the way along it, and
// [least, most] of the metres along, to the left and up. From assets/sf/centerline_red.json and the station's model.
const SAN_BRUNO = { at: [1732.62, 2.779, 11126.002], along: [-0.417257, -0.908789], least: [0, -4, -1.5], most: [215.9, 16, 7.8] };
const vec = (list) => `vec${list.length}(${list.map((v) => v.toFixed(4)).join(', ')})`;
const MAX_CARRY_MPS = 45; // the eye moves no faster than this: a bigger jump is a change of view
const CARRY_SETTLE_S = 0.15; // how quickly the streaks follow a change of the eye's speed

/**
 * A streak's vector, from a drop to the end of its trail as the eye sees it: the eye's motion less the drop's, over the
 * time the eye blurs together.
 * @param {ArrayLike<number>} fall the drop's velocity, m/s
 * @param {ArrayLike<number>} carry the eye's velocity, m/s
 * @returns {number[]}
 */
export const streakOf = (fall, carry) => [0, 1, 2].map((i) => (carry[i] - fall[i]) * EXPOSURE_S);

const VERTEX = /* glsl */ `
attribute vec4 seed; // xyz: a place in the box, 0 to 1; w: a number of its own
uniform float clock, rain, nearM, night;
uniform vec2 screen;
uniform vec3 lampAt, lampAlong;
uniform vec3 fall, streakBy, bodyMin, bodyMax;
uniform mat4 toBody;
uniform sampler2D coverMap;
uniform vec2 coverOrigin, coverAlong, coverAcross;
uniform vec4 coverLevel;
varying vec3 vShow; // how solid it is, how much of the headlight it catches, how far along it is
varying float vAcross;
// 1 under an open-air station's roof: where its map says covered, between a little under the platform floor (the trackbed
// beside it) and the roof's underside (as placeLight.js coverHere)
float underRoof(vec3 p) {
  vec2 d = p.xz - coverOrigin;
  vec2 uv = vec2(dot(d, coverAlong), dot(d, coverAcross));
  if (coverLevel.w < 0.5 || any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) return 0.0;
  vec2 here = texture2D(coverMap, uv).rg;
  float over = p.y - coverLevel.x - coverLevel.y * uv.x;
  return step(0.5, here.r) * step(-1.5, over) * step(over, here.g * 255.0 * coverLevel.z);
}
${HALL_GLSL}
// 1 in a closed hall that stands in daylight: SFO's or San Bruno's
float inHall(vec3 p) {
  vec3 d = p - ${vec(SAN_BRUNO.at)};
  vec2 along = ${vec(SAN_BRUNO.along)};
  vec3 there = vec3(dot(d.xz, along), d.x * along.y - d.z * along.x, d.y);
  bool sanBruno = all(greaterThan(there, ${vec(SAN_BRUNO.least)})) && all(lessThan(there, ${vec(SAN_BRUNO.most)}));
  return sanBruno || insideHall(p - cameraPosition, cameraPosition) ? 1.0 : 0.0;
}
void main() {
  float own = fract(seed.w * 57.31);
  float box = ${BOX_M.toFixed(1)} * (seed.w < ${SHARES[0]} ? ${FARTHER[0].toFixed(1)} : seed.w < ${SHARES[1]} ? ${FARTHER[1].toFixed(1)} : ${FARTHER[2].toFixed(1)});
  // No two fall alike: large drops fall faster, and each leans its own way a little.
  vec3 falls = fall * vec3(1.0, 0.72 + 0.5 * own, 1.0) + vec3(fract(own * 13.7) - 0.5, 0.0, fract(own * 29.3) - 0.5) * length(fall) * 0.12;
  vec3 p = seed.xyz * box + falls * clock;
  vec3 away = mod(p - cameraPosition + 0.5 * box, box) - 0.5 * box; // the drop, wrapped round the eye
  p = cameraPosition + away;
  vec3 inBody = (toBody * vec4(p, 1.0)).xyz;
  float outside = (1.0 - underRoof(p)) * (1.0 - inHall(p)) * (1.0 - step(bodyMin.x, inBody.x) * step(inBody.x, bodyMax.x) * step(bodyMin.y, inBody.y) * step(inBody.y, bodyMax.y) * step(bodyMin.z, inBody.z) * step(inBody.z, bodyMax.z));
  float d = length(away);
  float drawn = step(own, rain); // light rain: fewer streaks
  vec3 streak = streakBy + (fall - falls) * ${EXPOSURE_S};
  vec4 head = viewMatrix * vec4(p, 1.0), tail = viewMatrix * vec4(p + streak, 1.0);
  float ahead = step(max(head.z, tail.z), -0.15); // neither end is behind the eye
  vec4 a = projectionMatrix * head, b = projectionMatrix * tail;
  vec2 along = (b.xy / b.w - a.xy / a.w) * screen * 0.5;
  float longPx = length(along);
  vec2 way = longPx > 1e-3 ? along / longPx : vec2(0.0, 1.0);
  float wide = (${WIDE_M} + ${BLUR} * d) * (0.7 + 0.6 * own); // metres
  float widePx = wide * projectionMatrix[1][1] * screen.y * 0.5 / max(-head.z, 0.1);
  float drawnPx = max(widePx, 1.6);
  gl_Position = position.y > 0.0 ? b : a;
  gl_Position.xy += (vec2(-way.y, way.x) * position.x + way * (position.y * 2.0 - 1.0) * 0.5) * drawnPx * 2.0 / screen * gl_Position.w;
  if (drawn * outside * ahead == 0.0) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  float inBox = 1.0 - smoothstep(0.36, 0.5, max(max(abs(away.x), abs(away.y)), abs(away.z)) / box); // it fades in and out at the box's edge
  float spread = min(1.0, (0.05 * screen.y * 0.5) / max(longPx, 1.0)); // its light is spread along the streak
  vec3 fromLamp = p - lampAt;
  float ran = max(dot(fromLamp, lampAlong), 0.0);
  float offAxis = length(fromLamp - lampAlong * ran) / max(ran, 0.5);
  vShow = vec3(outside * inBox * smoothstep(nearM, nearM + 1.0, d) * spread * widePx / drawnPx, night * exp(-offAxis * offAxis * 18.0) * step(0.3, ran) / (1.0 + ran * ran * 0.004), position.y);
  vAcross = position.x;
}`;

const FRAGMENT = /* glsl */ `
uniform vec3 colour, lampColour;
uniform float strength;
varying vec3 vShow;
varying float vAcross;
void main() {
  float soft = exp(-3.5 * vAcross * vAcross) - 0.03; // no hard edge anywhere
  float ends = smoothstep(0.0, 0.25, vShow.z) * smoothstep(1.0, 0.6, vShow.z);
  float lit = max(0.0, soft) * ends * vShow.x;
  gl_FragColor = vec4(mix(colour, lampColour, min(vShow.y, 1.0)), lit * (strength + 0.3 * vShow.y));
}`;

/** @param {THREE.Scene} scene */
export function createRain(scene) {
  const seeds = new Float32Array(STREAKS * 4).map(() => Math.random());
  const geometry = new THREE.InstancedBufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0]), 3)); // across, then along
  geometry.setIndex([0, 1, 2, 0, 2, 3]);
  geometry.setAttribute('seed', new THREE.InstancedBufferAttribute(seeds, 4));
  const uniforms = {
    clock: { value: 0 }, rain: { value: 0 }, nearM: { value: NEAR_M.other }, fall: { value: new THREE.Vector3() }, streakBy: { value: new THREE.Vector3() }, screen: { value: new THREE.Vector2(1, 1) },
    night: { value: 0 }, lampAt: { value: new THREE.Vector3() }, lampAlong: { value: new THREE.Vector3(0, 0, 1) }, lampColour: { value: new THREE.Color(0.8, 0.78, 0.7) },
    toBody: { value: new THREE.Matrix4() }, bodyMin: { value: new THREE.Vector3(1, 1, 1) }, bodyMax: { value: new THREE.Vector3(0, 0, 0) }, // an empty box
    colour: { value: new THREE.Color() }, strength: { value: 0 },
    ...COVER, // the roof map's, shared: coverMap.js moves it from station to station
  };
  const material = new THREE.ShaderMaterial({ name: 'rain', vertexShader: VERTEX, fragmentShader: FRAGMENT, uniforms, transparent: true, ...KEEPS_ALPHA, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true });
  const streaks = new THREE.Mesh(geometry, material);
  streaks.name = 'rain';
  streaks.frustumCulled = false;
  streaks.renderOrder = 0.5; // after the cab's glass, so it shows through it, and before the drops on it (cabRain.js)
  streaks.onBeforeRender = (renderer) => renderer.getDrawingBufferSize(uniforms.screen.value);
  streaks.visible = false;
  scene.add(streaks);

  // The eye's velocity, from where it was a frame ago.
  const eye = new THREE.Vector3();
  const lastEye = new THREE.Vector3();
  const carry = new THREE.Vector3();
  const moved = new THREE.Vector3();
  let lastClock = null;
  function followEye(camera, clock) {
    camera.getWorldPosition(eye);
    const dt = lastClock === null ? 0 : clock - lastClock;
    if (dt > 0 && dt < 0.5) {
      moved.subVectors(eye, lastEye).divideScalar(dt);
      if (moved.length() <= MAX_CARRY_MPS) carry.lerp(moved, Math.min(1, dt / CARRY_SETTLE_S));
    } else if (dt !== 0) carry.set(0, 0, 0); // a new trip, or a long pause
    lastEye.copy(eye);
    lastClock = clock;
  }

  return {
    /**
     * Once a frame.
     * @param {{rain: number, wind: number, dropMps: number}} look the weather's (weather.js lookOf)
     * @param {number} daylight at the camera, 0 in a tunnel to 1 in the open (environment.js)
     * @param {number} clock seconds
     * @param {ArrayLike<number>} haze the day's haze, linear RGB (placeLight.js PLACE.haze)
     * @param {number} dayLevel how light the day is (PLACE.dayLevels[1])
     * @param {THREE.Camera} camera the eye
     * @param {THREE.Object3D} rig the lead car, whose headlight the drops catch after dark
     * @param {{object: THREE.Object3D, zFrom: number, zTo: number} | null} body in the cab view, the lead car's (car.js bodies[0])
     */
    update(look, daylight, clock, haze, dayLevel, camera, rig, body) {
      followEye(camera, clock);
      streaks.visible = look.rain > 0 && daylight > 0.01;
      if (!streaks.visible) return;
      uniforms.clock.value = clock;
      uniforms.rain.value = look.rain;
      const fall = uniforms.fall.value.set(look.wind * 4, -look.dropMps, look.wind * 1.5); // the wind leans it
      uniforms.streakBy.value.fromArray(streakOf(fall.toArray(), carry.toArray()));
      uniforms.nearM.value = body ? NEAR_M.cab : NEAR_M.other;
      if (body) {
        uniforms.toBody.value.copy(body.object.matrixWorld).invert();
        uniforms.bodyMin.value.set(-BODY.halfWidthM, BODY.floorM, Math.min(body.zFrom, body.zTo));
        uniforms.bodyMax.value.set(BODY.halfWidthM, BODY.roofM, Math.max(body.zFrom, body.zTo));
      } else {
        uniforms.bodyMin.value.set(1, 1, 1); // an empty box: nothing is hidden but what is near
        uniforms.bodyMax.value.set(0, 0, 0);
      }
      uniforms.colour.value.setRGB(haze[0], haze[1], haze[2]).multiplyScalar(1.25 * dayLevel); // a streak catches the light of the whole sky
      uniforms.strength.value = 0.24 * daylight;
      uniforms.night.value = 1 - PLACE.hour[0];
      uniforms.lampAt.value.setFromMatrixPosition(rig.matrixWorld);
      uniforms.lampAlong.value.set(0, 0, 1).transformDirection(rig.matrixWorld);
    },
  };
}
