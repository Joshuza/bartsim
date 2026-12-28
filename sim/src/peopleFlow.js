// How passengers move about a platform: where they come in and go out (the stairs and
// escalators), where they queue at a door, and the route through a door into a car. people.js
// walks the people along these routes; this file has no three.js, so node tests it
// (test-models/people.test.js checks every route stays on the platform or goes through a door opening).
//
// Same station frame as peoplePlacement.js: s along the track, l metres left of the player's
// track centre, and u metres above the platform floor here.
import { distanceFrom, distancesTo, isFree, isLineFree, isSolid, walkTo } from './peopleFloor.js';
import { waitingBand } from './peoplePlacement.js';

// The foot of each stair and escalator that people use, from the station scripts
// (blender/build_station_<name>.py): s of the foot, l of its middle, dir +1 when it climbs
// toward larger s, rise in degrees (below 0 for a way down from the platform, s its top step). kind 'escalator' carries people standing; on a 'stair' they walk.
const E = (s, l, dir, rise, kind = 'escalator') => ({ s, l, dir, rise, kind });
const STAIR = (Math.atan(7 / 11) * 180) / Math.PI; // steps 7 in high and 11 in deep (blender/station_fittings.py)
// Left alone by people: a stair whose ceiling is so low over some steps that heads would go through it. Its
// foot is still kept clear. Take the mark off once the station's model gives 2.03 m over every step.
const low = (exit) => ({ ...exit, low: true });
const down = (exit) => ({ ...exit, down: true }); // an escalator that brings people in
const zigzag = (s, l, dir) => low({ ...E(s, l, dir, 32.4, 'stair'), deep: 2.84 });
export const EXITS = {
  'Balboa Park': [E(334.5, 4.6, 1, STAIR, 'stair'), E(376.1, 4.6, 1, 30)], // STAIR, ESCALATOR, on the island's middle; the escalator's steps 1.6 m past its foot
  'Glen Park': [{ ...E(2208.6, 5.93, 1, 32.1, 'stair'), deep: 2.29 }, E(2236.7, 5.79, -1, 30), E(2258.3, 5.79, -1, 30)], // STAIR_FOOT and ESCALATOR_TOPS in glen_park_hall.py; deep is the stair's first landing
  '24th Street / Mission': [E(4914.3, 4.95, -1, 30), { ...E(4939.3, 4.95, -1, 34.3, 'stair'), deep: 1.91 }, { ...E(4962.2, 4.95, -1, 34.3, 'stair'), deep: 1.91 }], // BLOCKS in mission_climbs.py; deep is the stairs' landing
  '16th Street / Mission': [E(6339.0, 4.95, -1, 30), { ...E(6364.0, 4.95, -1, 34.3, 'stair'), deep: 1.91 }, { ...E(6386.9, 4.95, -1, 34.3, 'stair'), deep: 1.91 }], // BLOCKS in mission_climbs.py; deep is the stairs' landing
  'Civic Center / UN Plaza': [E(8124.7, 5.5, -1, 30), E(8124.7, 8.5, -1, 30), E(8163.5, 5.5, 1, 30), E(8163.5, 8.5, 1, 30), E(8078.0, 5.5, 1, STAIR, 'stair'), E(8092.3, 8.5, -1, STAIR, 'stair'), E(8209.3, 5.5, -1, STAIR, 'stair'), E(8195.2, 8.5, 1, STAIR, 'stair')], // BANKS, STAIRS and obstacles() in civic_center_climbs.py
  // CLIMBS in build_station_powell.py: an escalator's steps start 1.6 m past its foot (station_fittings.ESC_LANDING)
  'Powell Street': [E(8875.6, 5.67, 1, 30), E(8875.6, 7.12, 1, 30), E(8874.8, 9.1, 1, STAIR, 'stair'), E(8950.4, 9.63, -1, 30), E(8951.2, 6.93, -1, STAIR, 'stair'),
    E(9013.1, 5.67, 1, 30), E(9013.1, 7.12, 1, 30), E(9012.3, 9.1, 1, STAIR, 'stair')],
  // layout() in montgomery_climbs.py, the escalators' steps 1.6 m past the foot as at Powell
  'Montgomery Street': [E(9595.1, 7.65, 1, 30), E(9595.1, 9.4, 1, 30), E(9594.4, 5.9, 1, STAIR, 'stair'), E(9661.9, 5.9, -1, 30), E(9662.6, 8.53, -1, STAIR, 'stair'),
    E(9734.6, 7.65, 1, 30), E(9734.6, 9.4, 1, 30), E(9733.9, 5.9, 1, STAIR, 'stair')],
  // BANKS and END_FOOT in embarcadero_climbs.py: escalator and stair of each bank, then the end stairs
  Embarcadero: [E(10170.4, 6.3, -1, 30), low(E(10171.25, 4.6, -1, STAIR, 'stair')), down(E(10188.8, 6.3, -1, 30)), low(E(10189.65, 4.6, -1, STAIR, 'stair')),
    down(E(10275.8, 5.0, 1, 30)), low(E(10274.95, 6.7, 1, STAIR, 'stair')), E(10299.6, 5.0, 1, 30), low(E(10298.75, 6.7, 1, STAIR, 'stair')),
    E(10144.0, 4.4, -1, 37, 'stair'), E(10329.4, 6.9, 1, 37, 'stair')],
  // up from the lower platforms (LOWER_LEVEL in peoplePlacement.js): CLIMBS in oakland_climbs.py, the banks' long escalators
  // (lower_foot, the steps 1.6 m past it) and the zigzag stairs, whose landing is 16 of their 31 steps up the 5.5 m
  '12th Street / Oakland City Center (lower level)': [...[[22108.3, -1], [22214.9, 1], [22310.6, 1]].map(([s, dir]) => zigzag(s, 8.35, dir)),
    ...[[22137.58, -1], [22186.02, 1], [22234.07, 1], [22280.32, 1]].map(([s, dir]) => E(s, 8.35, dir, 30)), ...[[22160.48, -1], [22256.72, 1]].map(([s, dir]) => down(E(s, 8.35, dir, 30)))],
  '19th Street Oakland (lower level)': [...[[22691.0, -1], [22783.2, -1], [22892.3, 1]].map(([s, dir]) => zigzag(s, 8.13, dir)),
    ...[[22720.48, -1], [22764.43, -1], [22811.68, -1], [22863.32, 1]].map(([s, dir]) => E(s, 8.13, dir, 30)), ...[[22742.58, -1], [22840.32, 1]].map(([s, dir]) => down(E(s, 8.13, dir, 30)))],
};
/**
 * Where the ways up really end: tops is the height of the level above over the platform, room how far one can walk along
 * it before a wall. Measured in the station models past the top of every way up. The rest end where onward()
 * takes them by itself, at 3.56 m with nothing in the way.
 */
const ABOVE = {
  'Balboa Park': { stair: { tops: 6.48 }, escalator: { tops: 6.31 } },
  'Glen Park': { stair: { tops: 4.65 }, escalator: { tops: 7.93 } },
  '24th Street / Mission': { stair: { tops: 4.08, room: 2.9 }, escalator: { tops: 4.08 } },
  '16th Street / Mission': { stair: { tops: 4.08, room: 2.9 }, escalator: { tops: 4.08 } },
  'Civic Center / UN Plaza': { stair: { tops: 6.66 }, escalator: { tops: 7.93 } },
  'Powell Street': { stair: { tops: 7.01 }, escalator: { tops: 7.93 } },
  'Montgomery Street': { stair: { tops: 7.37 }, escalator: { tops: 7.93 } },
  Embarcadero: { stair: { tops: 3.34, room: 2.2 }, escalator: { tops: 7.95 } }, // the end stairs; nobody takes the banks' low ones
  '12th Street / Oakland City Center': { stair: { tops: 4.7 }, escalator: { tops: 4.7 } },
  '19th Street Oakland': { stair: { tops: 4.7 }, escalator: { tops: 4.7 } },
  'North Berkeley': { escalator: { tops: 6.12 } },
  Colma: { stair: { tops: 4.71 }, escalator: { tops: 4.71 } },
  'South San Francisco': { stair: { tops: 7.72 }, escalator: { tops: 7.93 } },
  'San Bruno': { stair: { tops: 7.61 }, escalator: { tops: 7.47 } },
  'San Francisco International Airport': { stair: { tops: 4.1, room: 0.45 }, escalator: { tops: 4.1, room: 0.45 } },
};
/**
 * The escalators that bring people in, [s, l] of their foot, where EXITS does not say (down). An escalator runs one way,
 * and nobody may ride an up one down into those going up. No source we found gives each
 * one's direction, so: of a pair side by side, the one on the right of those going up goes up (people keep right) and
 * the other comes down; one on its own goes up, which on a platform above its hall (rise below 0) is the way in; and
 * where two stand apart, one each way, the one at the south end coming in.
 */
const COMES_IN = {
  Millbrae: [[-18533.1, 6.15]],
  'San Bruno': [[-11993.95, 6.74]],
  'Daly City': [[-2499.6, 5.24], [-2455.0, 5.24]],
  'Civic Center / UN Plaza': [[8124.7, 5.5], [8163.5, 8.5]],
  'Powell Street': [[8875.6, 7.12], [9013.1, 7.12]],
  'Montgomery Street': [[9595.1, 9.4], [9734.6, 9.4]],
  'West Oakland': [[19682.0, 9.68], [19682.0, -13.98]],
  MacArthur: [[25209.2, 6.15], [25277.9, 6.15]],
  Ashby: [[27981.54, 7.41], [28029.06, 4.41]],
  Richmond: [[41885.0, 8.8]],
};
const SAME_FOOT_M = 0.05; // an escalator in COMES_IN and one in the exits data are the same within this
const comesIn = (place, exit) => exit.kind === 'escalator' && COMES_IN[place]?.some(([s, l]) => Math.abs(s - exit.s) < SAME_FOOT_M && Math.abs(l - exit.l) < SAME_FOOT_M);
/** The ways out of a place, from EXITS or else the given ones, each way up with where it ends (above). */
export const exitsAt = (place, others) => (EXITS[place] ?? others)?.map((given) => {
  const exit = comesIn(place, given) ? down(given) : given;
  return exit.rise > 0 && ABOVE[place]?.[exit.kind] ? { ...exit, above: ABOVE[place][exit.kind] } : exit;
});

// BART's escalators run at 90 ft/min (the shorter ones) or 120 ft/min (BART news, 6 February 2017,
// https://www.bart.gov/news/articles/2017/news20170206): the platform escalators are the shorter kind.
export const ESCALATOR_MPS = 0.46;
// How high one step is: an escalator's is 0.40 m deep at 30 degrees, a stair's 7 in (blender/station_fittings.py).
const STEP_HIGH_M = { ride: 0.4 * Math.tan(Math.PI / 6), climb: 0.1778 };
const STEP_UP_SHARE = 0.35; // the share of a step over which somebody comes up onto it; on the rest they stand level
const CLIMB_M = 3.2; // people go out of sight in the stairwell or the ceiling once this high, or this far below the floor
const LANDING_M = 1.22; // a landing's length along a stair: 48 in, California Building Code 1011.6 (blender/station_concourse.py)
const CHEEK_ROOM_M = 0.15; // a stair's walk lines keep this far off the solid cells that stand for its cheeks, where it is wide enough for both
const CHEEK_ROWS_M = [-0.3, 0.4]; // looked at just before a way's foot or top and just into it
const CHEEK_STEP_M = 0.05;
const STAIR_CHECK_M = 0.1; // half a floor cell: how often a stair walked across the platform is checked for walls
const KEEP_RIGHT_M = [0.35, 0.25, 0]; // on a stair people walk this far right of its middle, the most its side walls leave room for (exitRoute)
const APPROACH_M = [0.5, 4]; // people line up with a stair or escalator this far before its foot: the nearest place they can stand
const RAIL_ROOM_M = 0.7; // and this far where a handrail runs up the middle: it starts before the foot, and they step round its end
const DOORWAY_M = 4; // through a level doorway this far, then out of sight
const FOOT_ROOM_M = 4; // past the foot of a way down seen whole, this far on along the level, then out of sight (exitRoute)

// A door of the Fleet of the Future cars opens 1.37 m clear (blender/fotf_parts.py), room for two
// streams of people side by side. With no fares to pay at the door, the Transit Capacity and Quality
// of Service Manual's default is 1.75 s per person in each stream (TCRP Research Results Digest 116,
// June 2026, https://nap.nationalacademies.org/resource/29448/9780309606608_508.pdf).
export const DOOR_CLEAR_M = 1.37;
export const SECONDS_PER_PERSON = 1.75 / 2;
// The car doorway's lintel is 1.81 m over the car floor (2.80 m over the rail, the floor at 0.99:
// blender/fotf_layout.py, read from photos to about 3 cm). A walker's head bobs up to 2.8 percent
// over their standing height (measured on every frame of the walk clips),
// so the tallest of the people are drawn a little smaller, to clear it by a centimetre.
const DOORWAY_ROOM_M = 1.81;
const WALK_BOB = 1.028;
const HEAD_CLEAR_M = 0.01;

/** How much smaller to draw someone this tall (people.json height_m) so their walk clears the car doorway: 1 for most. */
export function doorwayScale(heightM) {
  return Math.min(1, (DOORWAY_ROOM_M - HEAD_CLEAR_M) / (heightM * WALK_BOB));
}

const INSIDE_M = 1.1; // how far inside the car people walk straight through the doorway (the car side is at l 1.6)
// People getting off start, and those getting on end, in the car's aisle this far along from the doorway's middle:
// past the pole and the strap bars, between the seats with their backs to the wall either side of the doorway, whose
// middles stand 1.42 m along (blender/fotf_saloon_plan.py PAIR_FROM_DOOR).
export const AISLE_ALONG_M = 1.5;
const BODY_HALF_M = 0.25; // half a person's width, for whether some of them shows through a doorway
const ROOM_OUT_M = 1.3; // nobody boards until the last one out is this far from the platform edge
const QUEUE_GAP_M = 0.66; // people in a door queue stand this far apart: at 0.6 a phone held in front met the bag ahead
const QUEUE_BACK_M = 0.35; // the first in the line stands this far behind the yellow strip, an arm's length from the car
const QUEUE_SLANT = 10; // the line leans away from the edge for this many people and runs straight after that, clear of the seats

/** The far edge of the island (the other track's side). */
const farEdge = (platform) => 2 * platform.centre - platform.edge;
/** l measured from the platform edge on one side, toward the centre line. */
const fromEdge = (platform, side, d) => (side === 'near' ? platform.edge + d : farEdge(platform) - d);
/** How far past the platform's edge, into the train, l is on that side: below 0 on the platform. */
export const pastEdge = (platform, side, l) => (side === 'near' ? platform.edge - l : l - farEdge(platform));

/**
 * The height of the step under somebody on a stair or escalator. Routes are straight lines along the inner
 * corners of the steps, so the step itself is up to one step higher, and feet put on the line sink into it.
 * Only where no moving steps are under them: on an escalator whose steps move, those carry the feet (escalatorSteps.js feetOnSteps).
 * @param {number} h height of the line over the platform floor, below 0 on a way down
 * @param {'ride' | 'climb'} mode
 */
export function stepUnder(h, mode) {
  const high = STEP_HIGH_M[mode];
  const below = Math.floor(h / high + 1e-9);
  const up = Math.min(1, Math.max(0, h / high - below) / STEP_UP_SHARE);
  return (below + up * up * (3 - 2 * up)) * high;
}

// The tool that fits the platforms to the cars lowered floors by `down` (platform entries) up to FIT_LOW_M over the rail
// and took that back by FIT_HIGH_M, so stairs and escalators are steeper there; below the floor the change shrinks to nothing at the rail.
const FIT_LOW_M = 2.2;
const FIT_HIGH_M = 3.2;

/**
 * Height over today's floor of the step that stood at u over the floor before the platform was lowered.
 * Known limit: the stations' models were moved, not rebuilt. Once the builders make the new floor themselves, `down` goes and this with it.
 * @param {number} u height over the old floor, below 0 on a way down
 * @param {{top: number, down?: number}} platform its entry in PLATFORMS or platforms_red.json
 */
export function stepsAfterFit(u, platform) {
  const down = platform.down ?? 0;
  if (!down) return u;
  const was = platform.top + down; // the old floor over the rail
  const h = was + u;
  const lowered = h <= 0 ? 0 : h <= was ? (down * h) / was : h <= FIT_LOW_M ? down : h >= FIT_HIGH_M ? 0 : (down * (FIT_HIGH_M - h)) / (FIT_HIGH_M - FIT_LOW_M);
  return u + down - lowered;
}

/**
 * The stairs and escalators people can reach on foot, each with `approach`, the place in front of its foot where
 * they line up with it. The others are left out: those of the platform across the tracks, and any
 * whose foot is walled in or closed off in the station model.
 */
export function openExits(exits, floor) {
  return exits.flatMap((exit) => {
    // dir is the way the stair climbs, so on a way down (rise below 0) people walk against it
    const travel = exit.rise < 0 ? -exit.dir : exit.dir;
    const before = (d) => (exit.across ? { s: exit.s, l: exit.l - Math.sign(exit.across) * d } : { s: exit.s - travel * d, l: exit.l });
    for (let d = -0.1; d <= APPROACH_M[1]; d += 0.1) { // from just past the foot back over the platform
      const { s, l } = before(d);
      if (isSolid(floor, s, l)) return [];
      if (d > (exit.rail === undefined ? APPROACH_M[0] : RAIL_ROOM_M) && isFree(floor, s, l)) return [{ ...exit, approach: { s, l } }];
    }
    return [];
  });
}

/**
 * The ways people take out ('out') or in ('in'). An escalator runs one way: out of the station (up from a
 * subway platform, down from an aerial one), so arrivals use the stairs, and an escalator marked `down` in EXITS where
 * too few stairs are left. A platform with neither lets its escalators serve both ways. Nobody takes a way marked `low`.
 * ASSUMPTION: BART sets each escalator's direction station by station and lists none of them; an archived notice
 * runs one at Embarcadero up on weekday afternoons to keep the platform landing from crowding (https://www.bart.gov/node/24651).
 * @param {{kind: string, low?: boolean, down?: boolean}[]} exits openExits
 * @param {'out' | 'in'} way
 */
export function exitsFor(exits, way) {
  const high = exits.filter((exit) => !exit.low);
  const taken = high.filter((exit) => exit.kind !== 'escalator' || Boolean(exit.down) === (way === 'in'));
  return taken.length ? taken : high;
}

/** How far every place on the platform is from an exit on foot, worked out when it is first needed and kept on the exit. */
const wayTo = (exit, floor) => (exit.far ??= distancesTo(floor, exit.approach));

/** Works out one exit's distances that are still missing: called every frame, so no frame has to do them all when a train's doors open. */
export function mapNextExit(exits, floor) {
  const exit = exits.find((e) => !e.far);
  if (exit) wayTo(exit, floor);
}

/** The exit nearest on foot to a place. */
export function nearestExit(exits, floor, from) {
  const far = exits.map((e) => distanceFrom(floor, wayTo(e, floor), from));
  return exits[far.indexOf(Math.min(...far))];
}

/** The legs of a walk over the platform floor, round everything that stands on it (peopleFloor.js walkTo). */
export function walkLegs(floor, from, to, far) {
  return (walkTo(floor, from, to, far) ?? [to]).map(({ s, l }) => ({ s, l, u: 0, mode: 'walk', floor: true }));
}

/** Room (m) from l to the nearest solid cell one way (sign) on the rows by a stair's foot or top, or 1 m; a row on its steps tells nothing. */
function cheekRoom(floor, exit, l, sign) {
  const into = exit.rise < 0 ? -exit.dir : exit.dir;
  let room = 1;
  for (const d of CHEEK_ROWS_M) {
    const s = exit.s + into * d;
    if (isSolid(floor, s, exit.l)) continue;
    for (let x = 0; x <= 1; x += CHEEK_STEP_M) if (isSolid(floor, s, l + sign * x)) { room = Math.min(room, x); break; }
  }
  return room;
}

/**
 * How far (m, along l) to move both walk lines of a stair so both keep CHEEK_ROOM_M off its cheeks, which stand below
 * the hip where the floor map sees nothing: the least move that does it, or 0 when none is needed or none fits.
 * Both move by the same amount, so those going up and those coming down stay as far apart as before.
 */
function cheekShift(exit, floor, lines) {
  const rooms = lines.map((l) => [cheekRoom(floor, exit, l, -1), cheekRoom(floor, exit, l, 1)]);
  if (Math.min(...rooms.flat()) >= CHEEK_ROOM_M - 1e-9) return 0;
  const lo = Math.max(...rooms.map(([minus]) => CHEEK_ROOM_M - minus));
  const hi = Math.min(...rooms.map(([, plus]) => plus - CHEEK_ROOM_M));
  if (lo > hi + 1e-9) return 0; // too narrow: the lines stay where they are
  return lo > 0 ? lo : hi;
}

/**
 * The route from a point on the platform up (or down) a stair or escalator and out of sight:
 * [{ s, l, u, mode }], mode saying how to get to that point ('walk' on the floor, 'climb' a stair,
 * 'ride' an escalator).
 */
export function exitRoute(exit, from, floor, inward = false) {
  // On a stair people keep to their right, so those going up pass those coming down; l is metres left of
  // the track, so walking toward +s the right hand is toward -l. Escalators and level doorways keep their middle.
  const outward = exit.dir * Math.sign(exit.rise); // which way along s the way out leads
  const lineOf = (side) => {
    const beside = (m) => exit.l - m * outward * side;
    return beside(KEEP_RIGHT_M.find((m) => !isSolid(floor, exit.s, beside(m))) ?? 0);
  };
  const stairLine = () => {
    // a handrail up the middle (rail, its l): exit.l is the middle of one half, and people take the half at their right
    if (exit.rail !== undefined) return exit.rail - Math.abs(exit.l - exit.rail) * outward * (inward ? -1 : 1);
    const lines = [lineOf(1), lineOf(-1)]; // up the right of the middle and down its left, the same two whoever asks
    return lines[inward ? 1 : 0] + (exit.rise && !exit.across ? cheekShift(exit, floor, lines) : 0);
  };
  const l = exit.kind === 'stair' ? stairLine() : exit.l;
  // a stair walked across the platform (rise 0, across) runs along l: walking toward +l the right hand is toward +s,
  // and nothing solid may stand anywhere along their side of it
  const right = Math.sign(exit.across ?? 0) * (inward ? -1 : 1);
  const clear = (s) => { for (let d = 0; d <= Math.abs(exit.across); d += STAIR_CHECK_M) if (isSolid(floor, s, exit.l + Math.sign(exit.across) * d)) return false; return true; };
  const s = exit.kind === 'stair' && exit.across && !exit.rise ? exit.s + right * (KEEP_RIGHT_M.find((m) => clear(exit.s + right * m)) ?? 0) : exit.s;
  // and they line up on their own side of the place in front of its foot too: up and down both through its middle, those
  // getting off waited there for good with those come down standing in front of them
  const { approach } = exit;
  const lane = { s: approach.s + (s - exit.s), l: approach.l + (exit.across ? 0 : l - exit.l), u: 0, mode: 'walk', floor: true };
  const keeps = (lane.s !== approach.s || lane.l !== approach.l) && isFree(floor, lane.s, lane.l) && isLineFree(floor, approach, lane);
  const toFoot = [...walkLegs(floor, from, approach, wayTo(exit, floor)), ...(keeps ? [lane] : []), { s, l, u: 0, mode: 'walk' }];
  const run = (u) => exit.dir * (u / Math.tan((Math.abs(exit.rise) * Math.PI) / 180));
  const mode = exit.kind === 'stair' ? 'climb' : 'ride';
  const above = exit.above && { above: exit.above }; // for onward()
  if (exit.rise > 0 && exit.deep) { // a landing on the way up: climb to it, cross it, climb on
    const edge = exit.s + run(exit.deep), far = edge + exit.dir * LANDING_M;
    return [...toFoot, { s: edge, l, u: exit.deep, mode }, { s: far, l, u: exit.deep, mode: 'walk' },
      { s: far + run(CLIMB_M - exit.deep), l, u: CLIMB_M, mode, ...above }];
  }
  if (exit.rise < 0 && exit.deep && exit.foot) { // a way down seen whole (a glass tower): down to the landing, over it,
    // on down to the foot, and a few strides on along the level there (onward(), told by above that the steps end)
    const edge = exit.s + run(-exit.deep), far = edge + exit.dir * Math.sign(exit.rise) * LANDING_M;
    return [...toFoot, { s: edge, l, u: -exit.deep, mode }, { s: far, l, u: -exit.deep, mode: 'walk' },
      { s: far + run(exit.deep - exit.foot), l, u: -exit.foot, mode, above: { tops: -exit.foot, room: FOOT_ROOM_M } }];
  }
  const deep = exit.deep ?? CLIMB_M; // a way down may have a landing before that, and it hides them
  // rise 0 is a doorway on the level: walk on through it, along the track or, with across (metres in l),
  // across it (Millbrae's passages between the waiting rooms lead behind them, out of the cab's sight)
  const out = exit.rise
    ? { s: exit.s + run(Math.sign(exit.rise) * deep), l, u: Math.sign(exit.rise) * deep, mode, ...above }
    : exit.across
      ? { s, l: exit.l + exit.across, u: 0, mode: 'walk' }
      : { s: exit.s + exit.dir * DOORWAY_M, l: exit.l, u: 0, mode: 'walk' };
  return [...toFoot, out];
}

const ONWARD_RISE_M = 2 * STEP_HIGH_M.climb; // the stair goes on two more steps past CLIMB_M (Downtown Berkeley's tops at 20 steps, 3.56 m)
const ONWARD_M = 1.5; // and then they walk on along the level above, a couple of strides at a time
const ONWARD_FAR_M = 5; // this far along in all

/**
 * Where someone at the top (or foot) b of a stair or escalator, come from a, goes on to while they are still in the
 * picture: up the last steps, then on along the level, so they never appear or vanish in sight. Where the way up
 * climbs on or a wall is near, b.above says so (ABOVE), or they would walk out under the stair, through the wall and over
 * the platform with their legs below its ceiling. Each point has onward: true. A level doorway (b.u 0) has none: through it they are already out of sight.
 */
export function onward(a, b) {
  if (!a || !b?.u || b.u === a.u) return [];
  const rise = b.u - a.u;
  const along = Math.hypot(b.s - a.s, b.l - a.l);
  if (!(along > 1e-6)) return []; // straight up or down from a: no direction to go on in (PEOPLE_NAN.md)
  const ds = (b.s - a.s) / along, dl = (b.l - a.l) / along, slope = Math.abs(rise) / along;
  const lift = Math.min(b.above ? b.above.tops - b.u : ONWARD_RISE_M, slope * ONWARD_FAR_M), run = lift / slope;
  const level = Math.min(ONWARD_FAR_M - run, b.above?.room ?? ONWARD_FAR_M);
  const at = (r, mode) => ({ s: b.s + ds * r, l: b.l + dl * r, u: b.u + Math.sign(b.u) * lift * Math.min(r / run, 1), mode, onward: true });
  const strides = (length) => { const n = Math.ceil(length / ONWARD_M - 1e-9); return Array.from({ length: n }, (_, i) => (length * (i + 1)) / n); };
  return [...strides(run).map((r) => at(r, b.mode)), ...strides(level).map((r) => at(run + r, 'walk'))];
}

/** From a stair or escalator onto the platform and on to a spot: { start, route }, exitRoute backwards. */
export function entryRoute(exit, to, floor) {
  const back = exitRoute(exit, to, floor, true).reverse();
  // each leg keeps the way it is travelled (the mode of its upper end in exitRoute)
  const route = [...back.slice(1).map((p, i) => ({ ...p, mode: back[i].mode, floor: back[i].floor })), { s: to.s, l: to.l, u: 0, mode: 'walk', floor: true }];
  return { start: back[0], route };
}

/**
 * Where the rank-th person waits beside a door for the people getting off: along the warning
 * strip's inner edge, clear of the door opening, on the side (sign -1 or +1 along s) they came from.
 */
export function queueSpot(platform, side, door, sign, rank) {
  return besideEdge(platform, side, door + sign * (DOOR_CLEAR_M / 2 + 0.45 + rank * QUEUE_GAP_M), platform.strip - platform.edge + QUEUE_BACK_M + 0.1 * Math.min(rank, QUEUE_SLANT));
}

/** The place d metres in from the platform edge, or nearer to the edge where something stands there. */
function besideEdge(platform, side, s, d) {
  let nearer = d;
  while (nearer > 0.4 && !isFree(platform.floor, s, fromEdge(platform, side, nearer))) nearer -= 0.1;
  return { s, l: fromEdge(platform, side, nearer > 0.4 ? nearer : d) };
}

const CLEAR_OF_DOORS_M = 1.8; // in from the yellow strip: past the way out of a door (peoplePlacement.js PATH_DEEP_M, 1.5) and a shoulder

/**
 * The legs of a walk to `to` past a train standing with its doors open, for someone not taking it: back from the edge to
 * clear of the ways out of the doors, where the floor has room, along, then in to `to`. Someone further back already
 * keeps to their own line.
 */
export function pastOpenDoors(platform, side, from, to) {
  const depth = side === 'near' ? from.l - platform.edge : farEdge(platform) - from.l;
  const deepest = platform.centre - platform.inner - platform.edge; // the back of where people wait (waitingBand)
  const d = Math.min(Math.max(depth, platform.strip - platform.edge + CLEAR_OF_DOORS_M), deepest);
  const out = besideEdge(platform, side, from.s, d);
  const along = besideEdge(platform, side, to.s, d);
  return [...walkLegs(platform.floor, from, out), ...walkLegs(platform.floor, out, along), ...walkLegs(platform.floor, along, to)];
}

/**
 * The legs of a walk from further back to a place in a door's queue: back on the queue's own line, clear of the way out of
 * the door, then in to it, so the middle of the door stays free for the people getting off. From nearer the edge,
 * straight there.
 */
export function toQueue(platform, side, from, spot) {
  const depth = (p) => (side === 'near' ? p.l - platform.edge : farEdge(platform) - p.l);
  const d = platform.strip - platform.edge + CLEAR_OF_DOORS_M;
  if (depth(from) <= d || depth(spot) >= d) return walkLegs(platform.floor, from, spot);
  const behind = besideEdge(platform, side, spot.s, d);
  return [...walkLegs(platform.floor, from, behind), ...walkLegs(platform.floor, behind, spot)];
}

/** Whether somebody getting off is still in the way of those who want to board through a door: in the car on their way to it, or just out of it, or about to set off from where they stood as a rider (people.js standAsRider). */
export function comingOut(platform, side, door, people) {
  const inCar = (p) => (side === 'near' ? p.l < platform.edge : p.l > farEdge(platform));
  return people.some((p) => (p.state === 'alighting' || p.state === 'rising') && p.side === side &&
    (inCar(p) ? Math.abs(p.s - door) <= AISLE_ALONG_M : Math.abs(p.s - door) < DOOR_CLEAR_M && Math.abs(p.l - fromEdge(platform, side, 0)) < ROOM_OUT_M));
}

/** Whether an eye at { s, l } outside a car sees a body at p inside it through the open doorway at s `door`, in plan; an eye in the car sees it. */
function seenThroughDoorway(platform, side, door, eye, p) {
  const t = (fromEdge(platform, side, 0) - eye.l) / (p.l - eye.l);
  return !(t > 0 && t < 1) || Math.abs(eye.s + t * (p.s - eye.s) - door) < DOOR_CLEAR_M / 2 + BODY_HALF_M;
}

/**
 * Where in the car beyond a door people getting off start and those getting on end: in its aisle, AISLE_ALONG_M along
 * on the side `sign`, or on the other side where the eye (the camera, { s, l } in the platform's frame) would see
 * them there through the doorway and not here. Seen there they appeared from nothing, or vanished.
 */
function inTheAisle(platform, side, door, sign, eye) {
  const at = (k) => ({ s: door + k * AISLE_ALONG_M, l: fromEdge(platform, side, (platform.track ?? 0) - platform.edge) }); // the car's middle
  if (!eye || !seenThroughDoorway(platform, side, door, eye, at(sign))) return at(sign);
  return seenThroughDoorway(platform, side, door, eye, at(-sign)) ? at(sign) : at(-sign);
}

/** Through the door, in the stream on that side of it, into the car and out of the eye's sight (inTheAisle). */
export function boardRoute(platform, side, door, sign, eye = null) {
  const lane = door + sign * 0.3;
  return [
    { s: lane, l: fromEdge(platform, side, 0.4), u: 0, mode: 'walk' },
    { s: lane, l: fromEdge(platform, side, -INSIDE_M), u: 0, mode: 'walk' },
    { ...inTheAisle(platform, side, door, sign, eye), u: 0, mode: 'walk' },
  ];
}

/**
 * From out of the eye's sight in the car (inTheAisle) out through the door, clear of the queue (`among` people: round
 * whoever stands there), then off to a stair or escalator.
 */
export function alightRoute(platform, side, door, sign, exit, eye = null) {
  const lane = door + sign * 0.3;
  const out = besideEdge(platform, side, lane, platform.strip - platform.edge + 0.9);
  return {
    start: inTheAisle(platform, side, door, sign, eye),
    route: [
      { s: lane, l: fromEdge(platform, side, -INSIDE_M), u: 0, mode: 'walk' },
      { s: lane, l: fromEdge(platform, side, 0.2), u: 0, mode: 'walk' },
      { ...out, u: 0, mode: 'walk', among: true },
      ...exitRoute(exit, out, platform.floor),
    ],
  };
}

/**
 * A free spot to wait in, near one of the door marks: BART puts a decal on the platform where the
 * train's doors will be (BART Accessibility Guide, May 2026,
 * https://www.bart.gov/sites/default/files/2026-05/FINAL-Accessibility%20guide-May%202026.pdf). Null if none fits.
 * @param {(s: number, l: number) => boolean} isFree whether a spot is on the platform and clear of others
 */
export function spotNearMark(platform, side, marks, isFree, random) {
  const [lo, hi] = waitingBand(platform, side);
  for (let tries = 0; tries < 12; tries++) {
    const mark = marks[Math.floor(random() * marks.length)];
    const s = mark + (random() - 0.5) * 4;
    const l = side === 'near' ? lo + random() * Math.min(1.5, hi - lo) : hi - random() * Math.min(1.5, hi - lo);
    if (isFree(s, l)) return { s, l };
  }
  return null;
}

const CLIMB_GAP_M = 0.45; // people on a stair or escalator keep about one step (16 in) between them, along the track
const CLIMB_GO_M = 0.75; // and one who waits climbs on once the gap is a tread (about 11 in) more, not at once (as LINE_GO_M)

/**
 * Whether someone on a stair or escalator, or about to step on, must wait for the person in front of them.
 * @param {{s: number, route: object[], inLine: boolean}} person whose next leg may be a climb, and whether they waited the frame before
 * @param {object[]} people everyone at the station; of two on the same spot the earlier one goes first
 */
export function climbBlocked(person, people) {
  const leg = person.route[0];
  if (leg.mode === 'walk') return false;
  const left = Math.abs(leg.s - person.s);
  const turn = people.indexOf(person);
  // nor do they climb onto a landing where someone still stands at its edge: they stepped up onto those waiting there
  const gap = person.inLine ? CLIMB_GO_M : CLIMB_GAP_M;
  if (leg.u && people.some((other) => other !== person && other.route[0]?.mode === 'walk' && Math.abs(other.h - leg.u) < LANDING_LEVEL_M && Math.hypot(other.s - leg.s, other.l - leg.l) < gap)) return true;
  return people.some((other, i) => {
    const theirs = other.route[0];
    if (i === turn || !theirs || theirs.mode === 'walk' || theirs.s !== leg.s || theirs.l !== leg.l) return false;
    const ahead = left - Math.abs(leg.s - other.s);
    return ahead < (person.inLine ? CLIMB_GO_M : CLIMB_GAP_M) && (ahead > 0 || (ahead === 0 && i < turn));
  });
}

const LANDING_LEVEL_M = 0.1; // two on a landing are this near its height
const PASSING_M = 0.55; // how close two people's centres come when one walks past the other
const HELD_UP_S = 1; // a walker who gets no nearer for this long stops making way for others (heldUp)
const SQUEEZE_M = 1.5; // and goes this far before making way again

const LINE_M = 0.6; // people on their way to the same stair or escalator follow each other this far apart
// and one who has stopped walks on only once the one in front is this far: with a single distance the follower
// stopped and went again every other frame, and each start restarts the walk, so they flickered
const LINE_GO_M = 1.0;

/** The way a person still has to go on foot, to their spot or the foot of their exit, over the corners of their route. */
export function wayOnFoot(person) {
  let way = 0;
  let at = person;
  for (const leg of person.route) {
    if (leg.mode !== 'walk') break;
    const ds = leg.s - at.s, dl = leg.l - at.l;
    way += Math.sqrt(ds * ds + dl * dl); // Math.hypot leaves garbage, for everyone on their way out, every frame
    at = leg;
  }
  return way;
}

/**
 * Whether someone on their way out waits for a person just in front, who is nearer to the same exit. Without
 * this line everybody pushed for the one spot before the escalator and the crowd went round in circles.
 * @param {object} person with exit, way (wayOnFoot) and inLine (whether they waited the frame before)
 * @param {object[]} people everyone at the station
 */
export function waitsInLine(person, people) {
  const turn = people.indexOf(person);
  const gap = person.inLine ? LINE_GO_M : LINE_M;
  // on a landing, only those on it: the one climbing up to it is behind them, whom climbBlocked holds back
  const landed = Math.abs(person.h) >= LANDING_LEVEL_M;
  // just in front as the crow flies, and along the way no further on than one who waited would start again: one standing
  // beside a stair's run-out, the walkers on it were always within the gap though over a metre on, so they gave way to
  // each of them, for good. Joining only nearer than that along the way bunched the lines to the stairs,
  // and at 10 fps they stood twice as long (El Cerrito del Norte); one who just set off walks on (SET_OFF_S)
  const near = (o) => (o.s - person.s) * (o.s - person.s) + (o.l - person.l) * (o.l - person.l) < gap * gap && person.way - o.way < LINE_GO_M;
  return people.some((o, i) => o.exit === person.exit && i !== turn && near(o) && (!landed || Math.abs(o.h - person.h) < LANDING_LEVEL_M) && (o.way < person.way || (o.way === person.way && i < turn)));
}

const HURRY = 1.2; // stepping aside makes nobody faster than this many times their pace, or their feet would slide

/**
 * Where a walker who has just stepped (ds, dl) to (s, l) should be instead, so they go round the people in
 * `others` ({ s, l }, and room: how far to keep from it, if not PASSING_M) rather than through them. They keep their distance, and step aside to their right
 * to pass someone in their way, as people keep right. What stands on the platform is peopleFloor.js's business.
 * facing (radians, as person.yaw) is where their body faces, if not along the step: it lags behind a sharp turn.
 */
export function steer(s, l, ds, dl, others, facing = Math.atan2(dl, ds)) {
  const stride = Math.hypot(ds, dl);
  if (stride === 0) return { s, l };
  const was = { s: s - ds, l: l - dl };
  for (const o of others) {
    const gs = s - o.s;
    const gl = l - o.l;
    const gap = Math.sqrt(gs * gs + gl * gl); // Math.hypot leaves garbage for every pair of people, every frame
    const room = o.room ?? PASSING_M;
    if (gap >= room || gap === 0) continue;
    const push = room - gap;
    s += (gs / gap) * push;
    l += (gl / gap) * push;
    if (gs * ds + gl * dl < 0) {
      // they are ahead: also step to the right of the way we walk
      s += (dl / stride) * push;
      l -= (ds / stride) * push;
    }
  }
  // Held up, a walker steps aside or stops, but never back along their own way, nor behind where they face:
  // still turning onto a new leg at the foot of a stair, a push off that leg pointed behind them. The walk
  // plays at the pace they move, so either reads as walking backwards, at the doors as backwards into the train.
  // Where the two disagree (facing more than a right angle off the leg) the facing wins: it is what the eye reads.
  for (const [fs, fl] of [[ds / stride, dl / stride], [Math.cos(facing), Math.sin(facing)]]) {
    const back = Math.min(0, (s - was.s) * fs + (l - was.l) * fl);
    s -= back * fs;
    l -= back * fl;
  }
  const moved = Math.hypot(s - was.s, l - was.l);
  const k = Math.min(1, (HURRY * stride) / (moved || 1));
  return { s: was.s + (s - was.s) * k, l: was.l + (l - was.l) * k };
}

/**
 * Whether a walker has been held up by the people in the way: no nearer to where they are going for
 * HELD_UP_S. Someone standing on that very spot, or in a narrow place beside a stair, used to keep a
 * walker stepping on the spot for good. Then they squeeze through for SQUEEZE_M. It keeps count on the goal, since
 * the corners before it come and go.
 * @param {{nearest?: number, waited?: number, through?: number}} leg the goal, the last leg of the walk
 * @param {number} left metres still to go on it
 * @param {number} dt seconds
 */
export function heldUp(leg, left, dt) {
  if (left > leg.through) return true;
  if (!(left > leg.nearest - 0.01)) Object.assign(leg, { nearest: left, waited: 0 });
  else leg.waited += dt;
  if (leg.waited < HELD_UP_S) return false;
  Object.assign(leg, { through: left - SQUEEZE_M, nearest: left, waited: 0 });
  return true;
}
