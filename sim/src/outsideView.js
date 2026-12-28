// What kind of space each stretch of track is, and where it is open enough for a camera off the track.
// Underground views/outside.js stands in places of its own, so the outside of a tunnel is never in view.
//
// Places are metres along the track, metres left of its centre and metres above the top of rail. This
// file has no three.js in it, so node can test it (test/outsideView.test.js).
import { TRAIN } from './config.js';
import { platformEnd } from './track.js';

const SEARCH_SAMPLES = 60; // nearestTrackS: coarse samples, then two finer passes
const nearestPoint = [0, 0, 0]; // reused: nearestTrackS runs every frame

/**
 * Arclength of the track point nearest a position ({x, y, z}), searched within `reach` metres
 * of sAround. It stays on the built track, which can start below 0: the Red Line's s is
 * negative south of Balboa Park. Clamping at 0 there sent the free camera's hold to a point
 * kilometres away, where it stuck.
 */
export function nearestTrackS(track, position, sAround, reach) {
  let best = sAround;
  let step = (2 * reach) / SEARCH_SAMPLES;
  for (let pass = 0; pass < 3; pass++, step /= 10) {
    const from = best - step * (pass ? 10 : SEARCH_SAMPLES / 2);
    let bestD = Infinity;
    for (let i = 0, n = pass ? 20 : SEARCH_SAMPLES; i <= n; i++) {
      const at = Math.min(Math.max(from + i * step, track.start), track.length);
      const [x, y, z] = track.at(at, nearestPoint);
      const d = (x - position.x) ** 2 + (y - position.y) ** 2 + (z - position.z) ** 2;
      if (d < bestD) [bestD, best] = [d, at];
    }
  }
  return best;
}

// The free camera stays at least this far over the rail at the track nearest it, so it never
// ends up under an aerial deck looking up at the ties (as at Colma), nor in or under a platform's
// floor. Platforms are level with the car floor, 0.99 m over the rail (CAR.eye), and at Richmond the
// floor measures up to 1.07 m: at 1 m the camera sat in it and showed the space underneath. 0.3 m over the highest.
export const FREE_FLOOR_ABOVE_RAIL_M = 1.4;

/**
 * Lift a free camera position to FREE_FLOOR_ABOVE_RAIL_M over the rail at s, if it is lower.
 * Ground that stands above the rail, as in a cut, is views/outside.js stayOverGround.
 * @param {{y: number}} position changed in place
 */
export function liftAboveRail(track, position, s) {
  const floor = track.at(s, nearestPoint)[1] + FREE_FLOOR_ABOVE_RAIL_M;
  if (position.y < floor) position.y = floor;
  return position;
}

// Kinds of space, from the section types in assets/sf/sections.json.
const SPACE_OF_SECTION = {
  bored_ring: 'bore',
  bored_smooth: 'bore',
  transbay_tube: 'bore',
  box: 'box',
  portal_transition: 'box',
  crossover: 'box',
  ventilation_structure: 'bore', // a lit room in life, but the tube's round lining runs on through it in the models
  station_platform: 'station',
  open_cut: 'open',
  at_grade: 'open',
  aerial: 'open',
};

// Where a person could stand beside the train in each kind of space, [l, h]. From the Blender
// kits (blender/tunnel_common.py, build_station_*.py): the bore is 17 ft across, centred
// 0.31 m left and 1.61 m up, with the walkway 1.67 m left at 0.73 m up; the box runs from
// 2.25 m right to 2.75 m left, 4.45 m high; platforms are on the left, edge 1.616 m out, top
// 0.991 m up. Each point is an eye height above the walkway or platform, clear of the car
// (1.6 m half width) and of the walls.
export const WALKWAY = {
  bore: [1.75, 1.9], // low enough to keep 1.5 m from the light fittings high on that side
  box: [2.2, 2.4],
  station: [3.0, 2.72], // well back from the tactile strip (24 in wide), short of the columns
  // Between the two tracks, clear of the trains on both: the other track is 4.1 m left at its closest
  // (s -280, centerline_red_other.json). At 2.65 its trains ran through the camera there.
  open: [2.05, 3.0],
};

// The cars, which the camera keeps out of: 1.6 m half width and the roof 3.31 m above rail
// (assets/train/fotf_d_car.glb), with 0.15 m to spare.
const CAR_ROOM = { halfWidth: 1.75, top: 3.46 };

const BLEND_M = 60; // a portal is this much track from fully open to fully enclosed
// A roof shorter than this is an overpass or a lid the line runs under, not a tunnel: its light and its
// space stay those of the open air.
const SHORT_COVER_M = 120;
/** The front of a train is out of a cover this short while its last cars still go in, or soon after. Outside goes through with it. */
export const SHORT_TUNNEL_M = 260;
export const HIDDEN_M = 20; // from far off too, a tunnel this much longer than the train hides all of it for more than a moment

const clamp = (x, lo, hi) => Math.min(Math.max(x, lo), hi);
export const smoothstep = (e0, e1, x) => {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
};

/**
 * What kind of space each stretch of track is, and how open it is.
 * @param {{sections?: {type: string, s0: number, s1: number}[]} | null} sections sections.json
 * @param {[number, number][]} openStretches open-air stretches (environment.js), used where sections.json says nothing
 * @param {object[]} [stations] the track's: their platforms underground are stations, also where sections.json says nothing
 * @param {[number, number]} [ends] the ends of the line: open air that stops there has no portal
 */
export function createSpaces(sections, openStretches, stations = [], ends = [-Infinity, Infinity]) {
  const ranges = (sections?.sections ?? []).filter((r) => SPACE_OF_SECTION[r.type]).sort((p, q) => p.s0 - q.s0);
  const pastEnds = ([a, b]) => [a - ends[0] < 1 ? a - BLEND_M : a, ends[1] - b < 1 ? b + BLEND_M : b];
  const open = openAir(openStretches, SHORT_COVER_M).map(pastEnds);
  // For Outside, which short roofs hide the train from (the Colma boxes, the tunnels north of MacArthur, the I-80 underpass):
  // the open air itself, and from far off, where it goes over short tunnels, with those bridged that some of the train shows past.
  const sky = openAir(openStretches, 0).map(pastEnds);
  const over = openAir(openStretches, Math.min(SHORT_TUNNEL_M, TRAIN.lengthM + HIDDEN_M)).map(pastEnds);

  /** Whether s lies under a cover that counts as open air for its light: a lid, an underpass, a short tunnel. */
  const underCover = (s) => Boolean(stretchAt(s)) && !openStretches.some(([a, b]) => s >= a && s <= b);

  /** The place in the open air nearest s: a camera going over a cover is in the daylight, not in the dark under it. */
  function inTheAir(s) {
    let best = s;
    let nearest = Infinity;
    for (const [a, b] of openStretches) {
      const at = clamp(s, a, b);
      if (Math.abs(at - s) < nearest) [nearest, best] = [Math.abs(at - s), at];
    }
    return best;
  }

  /** 'bore', 'box', 'station' or 'open' at s. Track no section covers counts as a bore unless it is open air: its round room fits inside a box's too, and a box's corners reach through a bore's lining. */
  function kindAt(s) {
    const range = ranges.find((r) => s >= r.s0 && s < r.s1);
    return range ? SPACE_OF_SECTION[range.type] : stretchAt(s) ? 'open' : stationAt(s) ? 'station' : 'bore';
  }

  const stretchAt = (s) => open.find(([a, b]) => s >= a && s <= b);
  const stationAt = (s) => stations.find((st) => s >= st.s_platform_start && s <= platformEnd(st));

  /** 1 well inside open air, 0 inside a tunnel or station, rising over BLEND_M from each portal. */
  function openness(s) {
    const stretch = stretchAt(s);
    return stretch ? smoothstep(0, BLEND_M, Math.min(s - stretch[0], stretch[1] - s)) : 0;
  }

  return { kindAt, openness, open, sky, over, inTheAir, underCover };
}

/**
 * Where the line is in the open air, as sorted [s0, s1] pairs: environment.js's stretches, which scripts/open-sky.mjs
 * checks in the models, with covers over the line up to `coverM` long left out.
 */
function openAir(stretches, coverM) {
  const merged = [];
  for (const [a, b] of stretches) {
    const last = merged.at(-1);
    if (last && a <= last[1] + coverM) last[1] = Math.max(last[1], b);
    else merged.push([a, b]);
  }
  return merged.filter(([a, b]) => b - a >= BLEND_M); // a gap in a roof is not open air
}

/**
 * Lowest a camera beside the train may stand at l metres from the track centre: over the roof within the cars'
 * width, anywhere outside it, so it is never in the saloon.
 */
export const overCars = (l, h) => (Math.abs(l) < CAR_ROOM.halfWidth ? Math.max(h, CAR_ROOM.top) : h);
