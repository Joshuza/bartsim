// Lights seen from afar at night: every street lamp past the posts (streetLamps.js), and the lamps and windows of the
// far streets out to the hills, each one a point. All of them take two draw calls and cast no light on anything.
import * as THREE from 'three';
import { DAYLIGHT, LAMPS_LOOK } from './config.js';
import { LAMP_ROW } from './lampLight.js';
import { PLACE } from './placeLight.js';

/** Within this far, east and south, a lamp is drawn whole. */
export const POST_M = 350;
/** The kinds in lamps.bin below this have a post; the stations' lamps are in their own models. */
export const STREET_KINDS = 3;
const FAR_HEADER = 6; // far_lights.bin starts with its lowest corner and the step of each axis
const { lampColour, kinds, far } = LAMPS_LOOK;
/** A colour in GLSL. */
export const vec3 = (colour) => `vec3(${colour.map((v) => v.toFixed(3)).join(', ')})`;

/** Points of light: as wide as a lamp's head, and never under a pixel and a half, so that they do not blink as the train moves. */
export function pointMaterial() {
  return new THREE.ShaderMaterial({
    name: 'far_lights',
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: { hour: { value: PLACE.hour }, dayLevels: { value: PLACE.dayLevels }, hazeRange: { value: PLACE.hazeRange }, postsAt: { value: new THREE.Vector3(Infinity, 0, 0) }, heightPx: { value: 1 } },
    vertexShader: /* glsl */ `
      attribute float kind;
      uniform vec4 hour, dayLevels;
      uniform vec2 hazeRange;
      uniform vec3 postsAt;
      uniform float heightPx;
      varying vec3 vLight;
      void main() {
        vec4 at = modelMatrix * vec4(position, 1.0);
        vec4 seen = viewMatrix * at;
        gl_Position = projectionMatrix * seen;
        float away = length(seen.xyz);
        gl_PointSize = max(1.5 * max(1.0, heightPx / 1080.0), 0.6 * projectionMatrix[1][1] * 0.5 * heightPx / away);
        // each lamp has its own strength: some point at us, some stand behind a tree
        vec2 chance = fract(sin(vec2(dot(position.xz, vec2(12.99, 78.23)), dot(position.xz, vec2(39.35, 11.14)))) * 4375.85);
        vec3 colour = kind > 1.5 ? mix(${vec3(kinds.warmWindow)}, ${vec3(kinds.whiteWindow)}, step(0.7, chance.y)) : mix(${vec3(lampColour)}, ${vec3(kinds.sodium)}, step(1.0 - ${kinds.sodiumShare.toFixed(2)}, chance.y));
        // on the flat, trees and houses stand before most of the far lamps; a hillside shows nearly all of its own
        float chanceSeen = fract(sin(dot(position.xz, vec2(73.16, 52.24))) * 2531.1);
        float seenShare = clamp(${far.seenFlat.toFixed(2)} + ${far.seenBySlope.toFixed(1)} * abs(at.y - cameraPosition.y) / away, 0.0, 1.0);
        float strength = step(chanceSeen, mix(1.0, seenShare, smoothstep(400.0, 1500.0, away))) * (0.15 + 1.7 * chance.x * chance.x * chance.x) * (kind > 1.5 ? ${kinds.window.toFixed(2)} : kind > 0.5 ? 1.5 : 1.0);
        // fog, rain and low cloud hide them as they hide the far hills by day (weather.js); a clear night's haze is far.hazeM's
        float weatherSeen = mix(1.0 - smoothstep(hazeRange.x, hazeRange.y, away), 1.0, step(${DAYLIGHT.hazeFarM.toFixed(1)}, hazeRange.y));
        vLight = hour.y * dayLevels.y * strength * colour * ${far.light.toFixed(2)} * pow(${POST_M.toFixed(1)} / max(away, ${POST_M.toFixed(1)}), ${far.fall.toFixed(2)}) * exp(-away / ${far.hazeM.toFixed(1)}) * weatherSeen;
        // a lamp whose whole post is drawn has its light there
        if (max(abs(at.x - postsAt.x), abs(at.z - postsAt.z)) < ${POST_M.toFixed(1)}) gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      varying vec3 vLight;
      void main() {
        gl_FragColor = vec4(vLight * (1.0 - smoothstep(0.6, 1.0, 2.0 * length(gl_PointCoord - 0.5))), 1.0);
      }`,
  });
}

function pointsOf(position, kind, material) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', position);
  geometry.setAttribute('kind', kind);
  const points = new THREE.Points(geometry, material);
  points.frustumCulled = false; // they lie all round the line
  return points;
}

/** The lamps of lamps.bin that have a post, as points. */
export function nearPoints(rows, material) {
  const at = [];
  const kinds = [];
  for (let i = 0; i < rows.length; i += LAMP_ROW) if (rows[i + 4] < STREET_KINDS) (at.push(rows[i], rows[i + 1], rows[i + 2]), kinds.push(rows[i + 4] > 0 ? 1 : 0));
  return pointsOf(new THREE.Float32BufferAttribute(at, 3), new THREE.Uint8BufferAttribute(kinds, 1), material);
}

/** The lights of far_lights.bin: four whole numbers each, the place in steps from the lowest corner and the kind. */
export function farPoints(bytes, material) {
  const [x, y, z, ...step] = new Float32Array(bytes, 0, FAR_HEADER);
  const rows = new THREE.InterleavedBuffer(new Uint16Array(bytes, FAR_HEADER * 4), 4);
  const points = pointsOf(new THREE.InterleavedBufferAttribute(rows, 3, 0), new THREE.InterleavedBufferAttribute(rows, 1, 3), material);
  points.position.set(x, y, z);
  points.scale.set(...step);
  return points;
}
