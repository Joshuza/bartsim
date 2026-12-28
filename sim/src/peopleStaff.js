/**
 * Who works on a platform besides the riders, and where: a busker, a cleaner with a cart, a pair of police.
 * What they do comes from riders' accounts: a musician plays the Market Street stations
 * almost daily, quietly, in open spaces; a cleaner's mop pass now and then; police on patrol. BART police walk platforms in pairs
 * (bart.gov/news/articles/2020/news20200210-0). How often any of them is there is known nowhere: the shares are guesses.
 * BART allows busking only outside the fare gates, without amplification (bart.gov/about/business/permits); the
 * musicians that riders and the Chronicle describe play on the paid side all the same. The riders' is a
 * pianist; ours plays a classical guitar, the instrument of the one recording we may use (BUSKER_SOUND).
 * people.js asks once a visit who is there (visitStaff) and where they set up or walk (buskerSpot, passWay).
 */
import { isFree } from './peopleFloor.js';

/** Where a busker plays (platform_life.md: Powell and Montgomery among the Market Street stations). */
export const BUSKER_STATIONS = new Set(['Powell Street', 'Montgomery Street']);
/** The share of visits each is there: [GUESS] all three, as no count is known (the tests set them to 1). */
export const SHARES = {
  busker: 0.7, // "almost daily", though not at every hour
  cleaner: 0.2, // "an occasional mop pass"
  police: 0.15, // a patrol now and then
};
/** The floor this near the busker's middle is taken: stool, guitar and the open case ahead of them (CASE_AHEAD_M). */
export const BUSKER_TAKEN_M = 1.35;
/** How far ahead of the busker the open case lies, past their feet; its lid opens back toward them (staff_props.py). */
export const CASE_AHEAD_M = 0.95;
/**
 * The busker's guitar, for the sound, played from where people.js's `busker` says they sit. Quiet and
 * unamplified (BART's permits allow no amplification), and gone within about 18 m, a choice.
 * clip: the manifest id (assets/audio/busker_guitar_romance.m4a): Romance Anónimo, played by Jim Greeninger, CC0
 * (commons.wikimedia.org/wiki/File:Romance_Anónimo_(Jeux_interdits).ogg, from Musopen, whose page says "free of
 * known copyright restrictions"); its first section, 55.6 s, ending on a cadence.
 * gainDb [GUESS] against the crowd bed at refM; falls off linearly to nothing at maxM; pauseS between plays [GUESS].
 */
export const BUSKER_SOUND = { clip: 'busker_guitar_romance', gainDb: -8, refM: 2, maxM: 18, pauseS: [4, 9] };
const BUSKER_ROOM_M = 1.6; // free floor all round the spot, so the taken floor leaves a way past on either side
const ROOM_STEP_M = 0.3;
const FROM_EXIT_M = 8; // a busker keeps out of the way to and from the stairs
const FROM_STAND_M = 6; // and out of the Outside and Trackside views' frames (views/places.js)
const END_M = 12; // a walk along the platform turns this far short of its end: gates, steps and end rooms
const LANE_M = 1; // the walkers' lane, this far inside the warning strip: off the strip, clear of the middle's stairs
const LANE_GIVE_M = 1.5; // how far toward the middle a point of the lane may move round a column or a bench
const PASS_STEP_M = 8; // a point of the lane this often, so the walk keeps to it between them
const SPOT_STEP_M = 0.5;
/** When the walkers come down, after the visit starts: [first, last] seconds. */
export const STAFF_IN_S = [5, 35];
/** The second officer of a pair, this far beside the first and this many seconds behind. */
export const PAIR = { besideM: 0.7, afterS: 0.8 };
/** Police watch a train with its doors open for this long, [shortest, longest] seconds (platform_life.md). */
export const WATCH_S = [10, 22];
/** A cleaner stops with the cart at each end of the walk this long, [shortest, longest] seconds. */
export const CLEANER_STOP_S = [6, 14];

/** Who is on the platform this visit, besides the riders: some of 'busker', 'cleaner', 'police'. */
export function visitStaff(name, random) {
  const there = [];
  // three draws every visit, so what is drawn after them does not depend on who came
  const draws = [random(), random(), random()];
  if (BUSKER_STATIONS.has(name) && draws[0] < SHARES.busker) there.push('busker');
  if (draws[1] < SHARES.cleaner) there.push('cleaner');
  if (draws[2] < SHARES.police) there.push('police');
  return there;
}

/** A number between [lo, hi]. */
export const between = ([lo, hi], random) => lo + (hi - lo) * random();

/** The line along a platform's middle: an island's centre, or halfway across a side platform's waiting floor. */
export const middleOf = (platform) => (platform.kind === 'side' ? (platform.strip + platform.centre - platform.inner) / 2 : platform.centre);

/** Whether there is free floor all round (s, l) out to `room` metres. */
function roomAt(floor, s, l, room) {
  for (let ds = -room; ds <= room + 1e-9; ds += ROOM_STEP_M) {
    for (let dl = -room; dl <= room + 1e-9; dl += ROOM_STEP_M) {
      if (Math.hypot(ds, dl) <= room && !isFree(floor, s + ds, l + dl)) return false;
    }
  }
  return true;
}

/**
 * Where a busker sets up: on the platform's middle line with room all round, well clear of the stairs and the camera
 * stands, at the open spot farthest from any stair (platform_life.md: open spaces, music fading toward the far end).
 * @param {{floor: object, kind?: string, strip: number, centre: number, inner: number}} platform in the route's frame
 * @param {{s_platform_start: number, s_platform_end: number}} station
 * @param {{approach: {s: number, l: number}}[]} exits openExits
 * @param {{s: number, l: number}[]} stands camera stands
 * @returns {{s: number, l: number} | null}
 */
export function buskerSpot(platform, station, exits, stands) {
  const l = middleOf(platform);
  let best = null;
  let bestGap = FROM_EXIT_M;
  for (let s = station.s_platform_start + END_M; s <= station.s_platform_end - END_M; s += SPOT_STEP_M) {
    if (stands.some((stand) => Math.abs(stand.s - s) < FROM_STAND_M)) continue;
    const gap = Math.min(...exits.map((e) => Math.hypot(e.approach.s - s, e.approach.l - l)));
    if (gap > bestGap && roomAt(platform.floor, s, l, BUSKER_ROOM_M)) [best, bestGap] = [{ s, l }, gap];
  }
  return best;
}

/**
 * The way a patrol or a cleaner walks the platform's length (platform_life.md): a lane a stride inside the warning strip,
 * on one side or the other, from near one end to near the other, a point every PASS_STEP_M moved in toward the middle
 * where something stands on the lane. fromStair turns it to start nearer the stair they come down.
 * @returns {{s: number, l: number}[]} along s
 */
export function passWay(platform, station, random) {
  const nearSide = platform.kind === 'side' || random() < 0.5;
  const inward = nearSide ? 1 : -1;
  const lane = nearSide ? platform.strip + LANE_M : 2 * platform.centre - platform.strip - LANE_M;
  const start = station.s_platform_start + END_M;
  const length = station.s_platform_end - END_M - start;
  const count = Math.max(1, Math.round(length / PASS_STEP_M));
  const way = [];
  for (let i = 0; i <= count; i++) {
    const s = start + (length * i) / count;
    for (let dl = 0; dl <= LANE_GIVE_M; dl += ROOM_STEP_M) {
      if (!isFree(platform.floor, s, lane + inward * dl)) continue;
      way.push({ s, l: lane + inward * dl });
      break;
    }
  }
  return way;
}

/**
 * A walk set off from where the walker comes down: the way turned to start at its end nearer that stair, and the way
 * out nearest where it ends. Returns { way, out }.
 * @param {{s: number, l: number}[]} way passWay
 * @param {{approach: {s: number, l: number}}} down the exit they come down by
 * @param {{approach: {s: number, l: number}}[]} outs the exits they may leave by
 */
export function fromStair(way, down, outs) {
  const gap = (p, exit) => Math.hypot(exit.approach.s - p.s, exit.approach.l - p.l);
  const turned = way.length && gap(way.at(-1), down) < gap(way[0], down) ? [...way].reverse() : way;
  const end = turned.at(-1);
  const out = end ? outs.reduce((a, b) => (gap(end, b) < gap(end, a) ? b : a)) : outs[0];
  return { way: turned, out };
}
