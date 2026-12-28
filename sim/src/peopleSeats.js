// Who sits on the platform benches, and where. The seats are found in the finished station models by
// pipeline/people_benches.py (assets/people/seats.json); people.js seats part of each first crowd on
// them. No three.js or DOM here, so node tests it (test-models/peopleSeats.test.js).

import { isFree, isSolid } from './peopleFloor.js';

export const SEAT_GAP_M = 0.75; // two people's hips on a bench are at least this far apart, so their hands do not meet
const SIT_SHARE = 0.35; // GUESS: the share of the people waiting who sit, where there is room
const FULL_SHARE = 0.5; // GUESS: at most this share of a platform's seats is taken, as strangers leave gaps
const PHONE_SHARE = 0.5; // half of them look at their phone, as of those who stand (peoplePlacement.js CLIP_SHARES)
const KEEP_CLEAR_M = 0.75; // nobody stands this close to a sitter
const RISE_M = 0.8; // from the seat to where someone who has stood up is clear of the bench
const NEAR_M = 0.4; // there has to be floor this near that place: people are kept this far from a wall

/**
 * A station's seats in the frame of the route being driven, as inRouteFrame (peoplePlacement.js) moves its platform.
 * @param {number[][]} seats [s, l, degrees the sitter faces] in the Red north frame
 * @param {object} platform the platform in that frame too; seats on the station's other platforms are left out
 * @param {number} refCentre the station's s_center there
 * @param {number} routeCentre its s_center on the route
 * @param {1 | -1} sign -1 when the route runs back
 * @returns {{ s: number, l: number, yaw: number }[]} yaw in radians from the track's direction toward the platform
 */
export function seatsInRouteFrame(seats, platform, refCentre, routeCentre, sign) {
  const island = platform.kind !== 'side';
  const far = island ? 2 * platform.centre - platform.edge : Infinity; // a side platform's benches may stand behind the waiting people
  const mirror = sign < 0 && island;
  return seats.filter(([, l]) => l > platform.edge && l < far).map(([s, l, degrees]) => {
    const a = (degrees * Math.PI) / 180;
    return { s: routeCentre + sign * (s - refCentre), l: mirror ? 2 * platform.centre - l : l, yaw: Math.atan2((mirror ? -1 : 1) * Math.sin(a), sign * Math.cos(a)) };
  });
}

/**
 * Seat part of a crowd (peoplePlacement.js placeCrowd). Returns a new crowd, in which a sitter has
 * { seat, s, l, yaw } and a sitting clip. Who they are is dealt afterwards (peoplePlacement.js dealLooks).
 * @param {object[]} crowd
 * @param {{ s: number, l: number, yaw: number }[]} seats
 * @param {() => number} random
 */
export function seatCrowd(crowd, seats, random) {
  const most = Math.round(seats.length * FULL_SHARE);
  const wants = crowd.map(() => random() < SIT_SHARE);
  const standing = crowd.filter((_, i) => !wants[i]);
  const apart = (a, b, gap) => Math.hypot(a.s - b.s, a.l - b.l) >= gap;
  const free = seats.filter((seat) => standing.every((p) => apart(p, seat, KEEP_CLEAR_M)));
  const taken = [];
  return crowd.map((person, i) => {
    if (!wants[i] || taken.length >= most) return person;
    const open = free.filter((seat) => taken.every((t) => apart(t, seat, SEAT_GAP_M)));
    if (!open.length) return person;
    const seat = open[Math.floor(random() * open.length)];
    taken.push(seat);
    return { ...person, ...seat, seat, clip: random() < PHONE_SHARE ? 'sitphone' : 'sit' };
  });
}

/**
 * Whether a sitter can get up straight ahead. A bench against a wall has seats on both sides, and one side faces the wall;
 * and a seat may have something standing right in front of it, as at Balboa Park and 19th Street.
 */
export function facesFloor(floor, seat) {
  const up = leaveSeat(seat);
  if (isSolid(floor, up.s, up.l)) return false;
  const around = [-NEAR_M, 0, NEAR_M];
  return around.some((s) => around.some((l) => isFree(floor, up.s + s, up.l + l)));
}

/** How a sitter gets on their way: up and straight ahead, a leg of a route as in peopleFlow.js. */
export function leaveSeat(seat) {
  return { s: seat.s + RISE_M * Math.cos(seat.yaw), l: seat.l + RISE_M * Math.sin(seat.yaw), u: 0, mode: 'rise' };
}
