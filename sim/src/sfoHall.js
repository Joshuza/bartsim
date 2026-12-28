/**
 * Where SFO Airport's hall is in the world. `at` is a point on the middle track at s0 and floor height, `along`
 * the way of growing s (away from the terminal), both from assets/sf/centerline_red.json. The tracks are straight and
 * level here. l is metres left of the middle track, looking toward growing s.
 */
import { Vector3 } from 'three';

export const HALL = { s0: -15660, at: [3923.546, 10.134, 13371.602], along: [-0.9565, 0.2925] };

/** The hall inside its outer walls and under its roof, up to the International Terminal's own wall at s -15681.6: [least, most] of s, of l and of the height over the floor, down past the track's concrete at -1.6. */
export const HALL_BOX = { s: [-15681.59, -15420], l: [-11.35, 11.2], up: [-1.9, 5.8] };

/** Where (s, l) is in the world, on the hall's floor. */
export function hallPoint(s, l, out = new Vector3()) {
  const [x, z] = HALL.along;
  const ahead = s - HALL.s0;
  return out.set(HALL.at[0] + x * ahead + z * l, HALL.at[1], HALL.at[2] + z * ahead - x * l);
}

/** Whether a place in the world is inside the hall. @param {{x: number, y: number, z: number}} at */
export function inHall({ x, y, z }) {
  const [ax, az] = HALL.along;
  const [dx, up, dz] = [x - HALL.at[0], y - HALL.at[1], z - HALL.at[2]];
  const within = ([least, most], v) => v > least && v < most;
  return within(HALL_BOX.s, HALL.s0 + dx * ax + dz * az) && within(HALL_BOX.l, dx * az - dz * ax) && within(HALL_BOX.up, up);
}

// San Bruno's hall is closed, but the line counts as open air at its end and in its middle, so the eye has daylight in there.
// Between its walls and under its roof (8 m over the rails): a point on the main track at one end of the platform, the way along it, and
// [least, most] of the metres along, to the left and up. From assets/sf/centerline_red.json and the station's model.
export const SAN_BRUNO = { at: [1732.62, 2.779, 11126.002], along: [-0.417257, -0.908789], least: [0, -4, -1.5], most: [215.9, 16, 7.8] };

/** Whether a place is in a closed, lit hall where the line counts as open air: SFO's or San Bruno's. After dark it is as bright as an underground station. */
export function inClosedHall(at) {
  const { along: [ax, az], least, most } = SAN_BRUNO;
  const [dx, up, dz] = [at.x - SAN_BRUNO.at[0], at.y - SAN_BRUNO.at[1], at.z - SAN_BRUNO.at[2]];
  return inHall(at) || [dx * ax + dz * az, dx * az - dz * ax, up].every((v, i) => v > least[i] && v < most[i]);
}

const number = (v) => v.toFixed(4);
const vec3 = (list) => `vec3( ${list.map(number).join(', ')} )`;
const ends = (i) => vec3([HALL_BOX.s[i] - HALL.s0, HALL_BOX.l[i], HALL_BOX.up[i]]);

/** For a shader: whether a point is inside the hall. `eye` is the camera's place and `away` the way from it to the point. intoHall: how far in from the end that is open to the track, in metres. */
export const HALL_GLSL = `
float intoHall( vec3 away, vec3 eye ) {
	return ${number(HALL_BOX.s[1] - HALL.s0)} - dot( ( eye - ${vec3(HALL.at)} + away ).xz, vec2( ${HALL.along.map(number).join(', ')} ) );
}
bool insideHall( vec3 away, vec3 eye ) {
	vec3 p = eye - ${vec3(HALL.at)} + away;
	vec2 along = vec2( ${HALL.along.map(number).join(', ')} );
	vec3 at = vec3( dot( p.xz, along ), p.x * along.y - p.z * along.x, p.y );
	return all( greaterThan( at, ${ends(0)} ) ) && all( lessThan( at, ${ends(1)} ) );
}`;
