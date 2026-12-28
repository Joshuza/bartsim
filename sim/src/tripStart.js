// What a trip's first view needs, so the loading screen waits for that and nothing else, and the
// menu can fetch it early (game.js). Deep in a tunnel no open air can be seen: the ground, the
// hills, the houses, the sky and the road cars load after the train is under way.
import { DAYLIGHT, FAR_WORLD_M, MODELS } from './config.js';
import { distanceToOpen } from './environment.js';

export const OUTDOOR_KINDS = new Set(['above_ground', 'terrain']);
// Open air this far ahead is fetched for: 95 s at 70 mph, the fastest a train runs in service.
const OUTDOORS_AHEAD_M = 3000;
const FIRST_STOP_M = 100; // a train that has gone this far from its start and stands has made a stop

/** The stretch of track a trip can show: its first platform to its last, plus what is in view beyond. */
function tripReach(track, startS) {
  const first = track.stations[0];
  const last = track.stations.at(-1);
  const legM = first.reverse ? MODELS.legInViewM : 0; // a trip from SFO still sees the leg it does not drive
  const a = track.modelS(Math.max(track.start, Math.min(first.s_platform_start, startS ?? Infinity) - MODELS.showBehindM - legM));
  const b = track.modelS(Math.min(track.length, last.s_platform_end + MODELS.showAheadM));
  return { s0: Math.min(a, b), s1: Math.max(a, b) }; // in the models' arclength (track.js modelS)
}

// An entry without s0 or s1 (one model for the whole line) always overlaps.
export const overlaps = (m, reach, marginM = 0) => !(m.s0 >= reach.s1 + marginM || m.s1 <= reach.s0 - marginM);

/** The stretch seen from s, in the models' arclength: the cab's view, or so far ahead and behind. */
function viewFrom(track, s, { ahead, behind } = { ahead: MODELS.showAheadM, behind: MODELS.showBehindM }) {
  const a = track.modelS(Math.max(track.start, s - behind));
  const b = track.modelS(Math.min(track.length, s + ahead));
  return { s0: Math.min(a, b), s1: Math.max(a, b) };
}

/** Whether a start at s shows this model: the loading screen waits for these only. */
export function inFirstView(model, track, s) {
  if (!model.part) return overlaps(model, viewFrom(track, s));
  const { first } = FAR_WORLD_M[model.part];
  return Boolean(first) && overlaps(model, viewFrom(track, s, first));
}

/** Whether open air can be seen from a camera at s: past that its light is out too (environment.js). */
export const opensInView = (stretches, s) => distanceToOpen(stretches, s) < DAYLIGHT.skyVisibleM;

// Round a tunnel mouth, the open air can be seen through it and daylight reaches DAYLIGHT.rampM in (placeLight.js
// dayBehind), with the sun's shadows. A sphere this big round the mouth's point on the track holds all of that.
const MOUTH_SEEN_M = 40;

/**
 * Whether open air can be in the camera's picture: out in it, or a tunnel mouth within DAYLIGHT.skyVisibleM is in the
 * picture. Inside a tunnel with every mouth near by behind the camera or round a bend, the ground, houses, trees and
 * road traffic above are hidden by the tunnel's walls, and drawing them took most of the frame.
 * @param {number[][]} stretches open air, sorted [s0, s1] (environment.js)
 * @param {number} s the camera's place on the track
 * @param {(s: number) => number[]} at a place on the track (track.at)
 * @param {(x: number, y: number, z: number, radius: number) => boolean} seen whether a sphere is in the picture
 */
export function openInPicture(stretches, s, at, seen) {
  for (const [a, b] of stretches) {
    if (s >= a && s <= b) return true;
    for (const mouth of [a, b]) {
      if (Math.abs(mouth - s) >= DAYLIGHT.skyVisibleM) continue;
      const [x, y, z] = at(mouth);
      if (seen(x, y, z, MOUTH_SEEN_M)) return true;
    }
  }
  return false;
}

/** Whether to fetch what stands in the open air: it can be seen, or the train comes out into it soon. */
export const opensSoon = (stretches, s) => opensInView(stretches, s) || stretches.some(([a, b]) => b > s && a < s + OUTDOORS_AHEAD_M);

const DEEP_M = 1000; // open air this far off is out of reach of every camera, also one a train and a half away: DAYLIGHT.skyVisibleM and 400 m

/**
 * Whether a trip that starts at s can do without its sky and the road cars until its first stop: no open air near the
 * start, the stop or ahead of either. They come while the train stands there, or before that if they are needed.
 */
export function skyCanWait(stretches, track, s) {
  const stop = track.stations.find((station) => station.s_platform_end > s + 1);
  return Boolean(stop) && [s, stop.s_platform_end].every((at) => !opensSoon(stretches, at) && distanceToOpen(stretches, at) > DEEP_M);
}

/** Whether a sky that waited is wanted now: the train stands at a stop, or open air is ahead of it or near the camera. */
export const skyWanted = (stretches, train, startS, cameraS) =>
  (train.v === 0 && train.s - startS > FIRST_STOP_M) || opensSoon(stretches, train.s) || opensInView(stretches, cameraS);

/** The models a trip on this route passes; the rest are never fetched (an index entry's "route" names the one line it is for). */
export const tripModels = (list, track, routeId, startS) => {
  const reach = tripReach(track, startS);
  // Yard tracks carry on where the line ends: without a margin ours stopped dead in the grass at Richmond.
  const beyondM = { above_ground: MODELS.sceneryM.ahead, track: MODELS.showAheadM };
  const marginM = (m) => FAR_WORLD_M[m.part]?.ahead ?? beyondM[m.kind] ?? 0;
  return list.filter((m) => overlaps(m, reach, marginM(m)) && (!m.route || m.route === routeId));
};
