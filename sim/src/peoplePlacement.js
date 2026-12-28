// Where passengers stand on each platform, how many there are, and where the
// train doors are. people.js puts copies of the people models (assets/people/people.glb) at
// these places and animates them; this file has no three.js or DOM, so node tests it
// (test-models/people.test.js checks that nobody waits in the trackway or on the yellow strip).
//
// Positions use the station frame of the Blender station scripts (blender/station_kit.py):
// s is arclength along the track (assets/sf/centerline.json), l is metres left of the
// player's track centre. Every SF platform is an island: its near edge faces the player's
// track and its far edge, mirrored about the island's centre line, faces the other track.

import { CAR, consistLength } from './config.js';
import { isFree } from './peopleFloor.js';
import { joinedCab } from './trains.js';

// Cross-sections, from the constants in each blender/build_station_<name>.py (measured from
// the film; see docs/station-modelling.md):
//   edge    platform edge, metres left of the track centre
//   strip   inner side of the yellow strip as the model draws it: the edge plus the 24 in ADA warning strip, plus
//           what lies in front of it: Glen Park's light nosing (to 1.75 m), the Mission stations' and the Oakland
//           lower level's coping (to 1.81 m). The first row of a line stands STAND_BACK_M behind it, toes off the
//           yellow (with the edge at 1.616 m, 7 cm short of the models', their toes were on it)
//   centre  the island's centre line (the far edge is at 2 * centre - edge)
//   inner   how close to the centre line people stand: clear of the columns, benches, stairs
//           and escalator enclosures that the station scripts put on or near the centre line
//   top     platform top above the top of rail; people.js stands everyone at this height, where the
//           station models put their floor
// people.js adds floor, where people can walk (peopleFloor.js).
// perFrame is how many people the film shows in one frame on that platform, averaged over the four
// frames in filmFrames. It is not used for the crowd, which
// comes from BART's ridership (crowdAt below); the test checks that the two agree at the film's hour.
const STRIP_M = 0.61; // 24 in, ADA 705
export const PLATFORMS = {
  'Balboa Park': { edge: 1.69, strip: 1.69 + STRIP_M, centre: 4.6, inner: 0.85, top: 0.991, down: 0.079, perFrame: 5, filmFrames: [26727, 26800, 26880, 26976] },
  'Glen Park': { edge: 1.7, strip: 1.75 + STRIP_M, centre: 5.69, inner: 1.0, top: 0.991, down: 0.079, perFrame: 2, filmFrames: [29989, 30063, 30143, 30239] },
  '24th Street / Mission': { edge: 1.69, strip: 2.42, centre: 4.95, inner: 0.75, top: 0.991, down: 0.079, perFrame: 6, filmFrames: [33956, 34029, 34109, 34203] },
  '16th Street / Mission': { edge: 1.69, strip: 2.42, centre: 4.95, inner: 0.75, top: 0.991, down: 0.079, perFrame: 8, filmFrames: [36882, 36954, 37033, 37126] },
  'Civic Center / UN Plaza': { edge: 1.69, strip: 1.69 + STRIP_M, centre: 7.0, inner: 1.1, top: 0.991, down: 0.079, perFrame: 11, filmFrames: [39918, 39993, 40078, 40182] },
  'Powell Street': { edge: 1.69, strip: 1.69 + STRIP_M, centre: 7.65, inner: 3.75, top: 0.991, down: 0.079, perFrame: 13, filmFrames: [42019, 42093, 42176, 42273] },
  'Montgomery Street': { edge: 1.69, strip: 1.69 + STRIP_M, centre: 7.65, inner: 3.75, top: 0.991, down: 0.079, perFrame: 18, filmFrames: [44168, 44273, 44386, 44507] },
  Embarcadero: { edge: 1.69, strip: 1.69 + STRIP_M, centre: 5.65, inner: 1.0, top: 0.991, down: 0.099, perFrame: 20, filmFrames: [46099, 46171, 46252, 46345] },
};
// At 12th and 19th St Oakland trains toward Millbrae stop a floor below the island, at a side platform of their own with
// a brick wall and its openings to the stairs (blender/build_station_red_oakland.py lower_level). With the island's floor
// down there, riders walked through that wall. Here centre is the wall (LOWER_NEAR); s runs as on the island and l
// from the lower track. The same names are in EXITS (peopleFlow.js) and floors.json.
export const LOWER_LEVEL = ' (lower level)';
const LOWER_PLATFORM = { kind: 'side', edge: 1.66, strip: 1.81 + STRIP_M, centre: 5.2, inner: 0.9, top: 0.991, down: 0.079 };
for (const name of ['12th Street / Oakland City Center', '19th Street Oakland']) PLATFORMS[name + LOWER_LEVEL] = LOWER_PLATFORM;
// Daly City's platform 3, across two tracks from the island: the trains that end there empty onto it, so people
// only leave by it. In the island's frame, with `track` the west track's middle: that track, the edge and the yellow strip as
// blender/build_station_daly_city.py has them, centre the low wall behind. Its two ways down, under glass behind that wall, are
// side_south and side_north in daly_city_hall.py WAYS (BART and 511's Transit Stops sheet for the station, 24 August 2026).
// Its floor map is under `own` in floors.json.
export const OWN_PLATFORMS = {
  'Daly City': {
    platform: { kind: 'side', track: 15.3, edge: 16.966, strip: 16.966 + STRIP_M, centre: 20.0, inner: 0.9, top: 0.991, down: 0.079 },
    exits: [{ s: -2497.0, l: 21.14, dir: -1, rise: -30, kind: 'escalator' }, { s: -2458.8, l: 21.14, dir: 1, rise: -32.5, kind: 'stair' }],
  },
};
export const FRAMES_PER_PLATFORM = 3; // a film frame shows about 70 m of a 213 m platform
// A waiting person's centre keeps this far behind the yellow strip. Facing the track their toes reach up to 0.31 m
// ahead of it (measured in game at Montgomery, Embarcadero and 24th St), so they
// stand 5 cm off the yellow: riders wait behind the strip until the train has stopped.
export const STAND_BACK_M = 0.36;
const END_MARGIN_M = 5; // the ends of the platform hold gates, steps and end rooms
const SPACING_M = 0.75; // people stand at least this far apart (centre to centre)
// How people wait for a train. At rush hour BART riders line up at the door marks on the platform, and the
// lines grow back across it with empty floor between the doors (GJEL, 30 Aug 2017, gjel.com/archives/bart-should-
// eliminate-platform-door-markings-for-new-train-fleet; bart.gov/node/21896 on the door decals). The cars by the
// stairs and escalators fill most and those at the ends least (BART's crowding answers, bart.gov/node/24651), and
// waiting riders gather near the stairs on any metro platform (Tehnicki Vjesnik, Jan 2023, doaj.org/article/
// 1edccf2c22e04557850bb3b494539303).
const LINE_SHARE = [0.3, 0.8]; // of the riders on a side, this share stands in the door lines: off peak, and at rush
const RUSH_PER_M = 0.4; // riders per metre of platform on one side that make a rush (Montgomery at 17:30: 82 on 195 m)
const LINE_FLANK_M = [1.4, 2.15]; // a door has a line either side of its mark, two abreast, past the way out of it
const LINE_ROWS = 6; // a line is at most this many deep; then people spread out
const EXIT_SPREAD_M = 12; // the crowd thickens within about this of the foot of a stair or escalator
const AWAY_SHARE = 0.2; // and far from every stair it is this thick, against the floor right by one
// at the very ends of the platform the crowd is this thick, against its middle; at 0.35 the
// stopping end looked bare from an arriving cab, 0.6 keeps it near the even spread
const END_SHARE = 0.6;
const END_RAMP_M = 30; // and it thickens over this much platform
// which way people waiting look (pickFacing), in radians from the track. GUESS, by eye from platform films
const TO_TRACK_SHARE = 0.6;
const TO_TRACK = 0.55;
const ALONG = 1.5;
const AWAY = 2.5;
const TALK_SHARE = 0.6; // of those who stand by a friend, how many are turned to each other
const TWINS_M = 12; // the same person is seen again only this far off, where there are enough others

// How many people wait. People arrive on a platform at the rate BART counts them entering the
// station in that hour (assets/people/ridership.json, from pipeline/people_ridership.py: average
// weekday entries in 2025, split by the direction each rider goes), and those seen from a train
// pulling in are the ones who came since the train before. So the crowd grows with the gap between
// trains: at 15:00 there are 15 an hour through San Francisco, 6 at Berkeley and 3 at Millbrae.
// WAIT_SHARE is how much of that gap's riders are there. It was fitted to the film in San Francisco
// (3.2 of the 4 minutes): with it, the eight stations' crowds match the film's counts (perFrame times
// FRAMES_PER_PLATFORM) best at 19:00, and the film's East Bay half has low evening sun
// (docs/footage-map.md), which puts its San Francisco half at about that hour.
// [ESTIMATE] that the share is the same elsewhere. Riders begin to time their arrival where the gap is
// over about 11 minutes (Fan and Machemehl 2009, https://www.researchgate.net/publication/245563154),
// which shortens their wait, but they too stand there when their train comes.
// BART's Cab Cam (2025, hour unknown) shows Downtown Berkeley about as busy as Embarcadero on the same ride, which fits.
// Known limit: every train counts for every rider. Counting each line's own riders needs a share per line, and a film to fit it to.
const WAIT_SHARE = 0.8;
const LONGEST_GAP_MIN = 20; // the widest gap by day; before dawn the count is of southbound trains, of which there may be none
export const FILM_HOUR = 19;

/** One hourly series of a station in ridership.json at a time of day in hours (17.5 for 17:30), blending the whole hours. */
export function hourly(entries, name, hours) {
  const h0 = Math.floor(hours) % 24;
  const w = hours - Math.floor(hours);
  return entries[name][h0] * (1 - w) + entries[name][(h0 + 1) % 24] * w;
}

/** How many minutes' worth of riders stand on the platform when a train pulls in. */
export function waitMinutes(entries, hours) {
  return WAIT_SHARE * Math.min(LONGEST_GAP_MIN, 60 / hourly(entries, 'trains_per_hour', hours));
}

/**
 * People waiting on each side of the island at a time of day, before the random spread of one visit:
 * { near: for trains toward the East Bay (the player's), far: for southbound trains }.
 * @param {{toward_east_bay: number[], southbound: number[], trains_per_hour: number[]}} entries one station of ridership.json
 * @param {number} hours time of day in hours, 17.5 for 17:30; between whole hours the rates are blended
 */
export function crowdAt(entries, hours) {
  const waiting = (side) => (hourly(entries, side, hours) / 60) * waitMinutes(entries, hours);
  return { near: waiting('toward_east_bay'), far: waiting('southbound') };
}

/** The band of l where people wait on one side of the island ('near' faces the player's track). */
export function waitingBand(platform, side) {
  const lo = platform.strip + STAND_BACK_M;
  const hi = platform.centre - platform.inner;
  return side === 'near' ? [lo, hi] : [2 * platform.centre - hi, 2 * platform.centre - lo];
}

const PATH_HALF_M = 1.05; // the way out of a door is this wide to either side: the opening (1.37 m) and a shoulder
const PATH_DEEP_M = 1.5; // and reaches this far in from the yellow strip: after that people getting off go their own ways

/** Whether somebody standing at (s, l) would be in the way of people getting off at one of the doors ({ near, far }: each side's, by s). */
export function inDoorPath(platform, doors, s, l) {
  const far = 2 * platform.centre - l;
  const side = l < far ? 'near' : 'far';
  return Math.min(l, far) < platform.strip + PATH_DEEP_M && doors[side].some((door) => Math.abs(door - s) < PATH_HALF_M);
}

const LINE_FRONT_M = 0.8; // a door line's first two rows reach this far back from where waiting starts (STAND_BACK_M)
const LINE_REACH_M = LINE_FLANK_M[1] + 0.35; // and a shoulder past its outer file, along the edge

/** Whether somebody at (s, l) stands at the front of a door's lines (lineSpot), where those boarding it line up. */
export function inDoorLine(platform, doors, s, l) {
  const far = 2 * platform.centre - l;
  const side = l < far ? 'near' : 'far';
  return Math.min(l, far) < platform.strip + STAND_BACK_M + LINE_FRONT_M && doors[side].some((door) => Math.abs(door - s) < LINE_REACH_M);
}

const NEAR_SPOT_M = 3; // how far along the edge someone looks for room to wait (nearestFreeSpot)

/**
 * The nearest spot to (s, l) on a side's half of the platform, from where waiting starts to the centre line and within
 * NEAR_SPOT_M along the edge, that isFree allows; null if none. Past the waiting band too: at Montgomery the band ends
 * 1.6 m behind the strip, a crowd fills the row behind the door lines, and the room left is among the stairs.
 */
export function nearestFreeSpot(platform, side, s, l, isFree) {
  const band = waitingBand(platform, side);
  const [lo, hi] = side === 'near' ? [band[0], platform.centre] : [platform.centre, band[1]];
  const spots = [];
  for (let at = lo; at <= hi; at += 0.3) for (let ds = -NEAR_SPOT_M; ds <= NEAR_SPOT_M; ds += 0.5) spots.push({ s: s + ds, l: at });
  const away = (spot) => Math.hypot(spot.s - s, spot.l - l);
  return spots.sort((a, b) => away(a) - away(b)).find((spot) => isFree(spot.s, spot.l)) ?? null;
}

/** Whether someone can stand at (s, l): on the platform's floor clear of what stands on it, behind both yellow strips, clear of the ends. */
export function isStandingSpot(platform, station, s, l) {
  if (s < station.s_platform_start + END_MARGIN_M || s > station.s_platform_end - END_MARGIN_M) return false;
  const back = platform.strip + STAND_BACK_M;
  return l >= back && l <= 2 * platform.centre - back && isFree(platform.floor, s, l);
}

/** Whether a waiting spot is on the platform surface: behind the yellow strip on either side, clear of the centre line and the ends. */
export function isWaitingSpot(platform, station, s, l) {
  if (s < station.s_platform_start + END_MARGIN_M || s > station.s_platform_end - END_MARGIN_M) return false;
  if (!isFree(platform.floor, s, l)) return false;
  return ['near', 'far'].some((side) => {
    const [lo, hi] = waitingBand(platform, side);
    return l >= lo && l <= hi;
  });
}

/**
 * A platform and its ways out, moved into the frame of the route being driven. PLATFORMS, EXITS and
 * assets/people/platforms_red.json are in the Red north frame (centerline_red.json, whose SF stations
 * sit at the same s as centerline.json). sign is +1 when the route runs the same way and -1 when it
 * runs back (toward Millbrae): its player drives the island's other track, so the island is mirrored
 * about its centre line and the player's side is still 'near'. flip -1 is a platform on the route's
 * right: people.js multiplies l by it when it places people. swap: the ridership's two directions
 * trade sides, since 'near' is now the southbound riders.
 * @param {object} platform PLATFORMS entry (kind 'side' for a side platform, island otherwise)
 * @param {object[]} exits EXITS entry
 * @param {number} refCentre the station's s_center in the Red north frame
 * @param {number} routeCentre its s_center on the route
 * @param {1 | -1} sign
 * @param {string} side the route's platform_side ('left', 'right' or 'both')
 */
export function inRouteFrame(platform, exits, refCentre, routeCentre, sign, side) {
  const s = (x) => routeCentre + sign * (x - refCentre);
  const mirror = sign < 0 && platform.kind !== 'side';
  const l = (x) => (mirror ? 2 * platform.centre - x : x);
  return {
    platform,
    exits: exits.map((e) => ({ ...e, s: s(e.s), l: l(e.l), dir: sign * e.dir, ...(e.rail !== undefined && { rail: l(e.rail) }) })),
    flip: side === 'right' ? -1 : 1,
    swap: sign < 0,
  };
}

/** A small seeded random generator (mulberry32), so a visit's crowd can be made again for a test. */
export function seededRandom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// What waiting people do, by share. Everyone has a phone in their left hand; about half look at it.
const CLIP_SHARES = [
  ['idle', 0.3],
  ['wait', 0.25],
  ['phone', 0.35],
  ['call', 0.1],
];

export function pickClip(random) {
  let x = random();
  for (const [clip, share] of CLIP_SHARES) if ((x -= share) < 0) return clip;
  return 'idle';
}

/**
 * What happens when a train opens its doors, from the same ridership (pipeline/people_ridership.py):
 * boardShare, the share of the people waiting on that side whom this train takes (East Bay-bound,
 * riders for the stations its line serves; a southbound train to Daly City takes only riders going
 * no further, one to SFO or Millbrae takes all), and alighting, how many people step off it (riders arriving per hour over trains per hour).
 * @param {object} entries one station of ridership.json
 * @param {number} hours time of day in hours
 * @param {'near' | 'far'} side near: the player's East Bay-bound train; far: a southbound train
 * @param {{line?: string, destination?: string}} train the line of an East Bay-bound train, the destination of a southbound one
 */
export function trainExchange(entries, hours, side, { line, destination }) {
  const at = (name) => hourly(entries, name, hours);
  const share = (part, whole) => (at(whole) > 0 ? at(part) / at(whole) : 1);
  const boardShare =
    side === 'near' ? share(line === 'Yellow' ? 'east_bay_on_yellow' : 'east_bay_on_red', 'toward_east_bay') : destination === 'Daly City' ? share('southbound_by_daly_city', 'southbound') : 1;
  const trains = Math.max(1, at('trains_per_hour'));
  return { boardShare, alighting: at(side === 'near' ? 'arriving_from_south' : 'arriving_from_east_bay') / trains };
}

/** Facing the track on one side (yaw is radians from the track's direction toward its left). */
export const towardTrack = (side) => (side === 'near' ? -Math.PI / 2 : Math.PI / 2);

/**
 * How far from the track someone waiting is turned, in radians. Most look across at it; a good part look along the
 * platform, to where the train comes from or up at a sign; and a few, never in a door's line, have their back half to it.
 */
export function pickFacing(random, inLine = false) {
  const [way, x] = [random() < 0.5 ? -1 : 1, random()];
  if (random() < TO_TRACK_SHARE) return way * x * TO_TRACK;
  return way * (TO_TRACK + x * ((inLine ? ALONG : AWAY) - TO_TRACK));
}

const PASS_M = 4; // two of the same look do not walk past each other nearer than this
const PATH_STEP_M = 1; // a way is looked at in points this far apart

/** Points every PATH_STEP_M along a way from (s, l) through route's legs ({ s, l }), the last leg's end included. */
export function pathPoints(from, route) {
  const points = [];
  let at = from;
  for (const leg of route) {
    const n = Math.max(1, Math.ceil(Math.hypot(leg.s - at.s, leg.l - at.l) / PATH_STEP_M));
    for (let k = 1; k <= n; k++) points.push({ s: at.s + ((leg.s - at.s) * k) / n, l: at.l + ((leg.l - at.l) * k) / n });
    at = leg;
  }
  return points;
}

/**
 * How near two people come walking a and b ({ s, l } points PATH_STEP_M apart) in step, each from the start of theirs at
 * the same time; one at the end of their way stays there. So a copy on its way to the same stair counts as met however
 * far ahead it is: it waits at the stair's foot. Letting those who leave be gone there scored no better over the line.
 */
function closest(a, b) {
  let least = Infinity;
  for (let k = 0; k < Math.max(a.length, b.length); k++) {
    const [p, q] = [a[Math.min(k, a.length - 1)], b[Math.min(k, b.length - 1)]];
    least = Math.min(least, Math.hypot(p.s - q.s, p.l - q.l));
  }
  return least;
}

/**
 * Which person to put at (s, l): one who does not stand, sit or walk to a spot near it already, as long as there is one.
 * With way, the points they will walk through (pathPoints), also one who is not on or beside that way, nor walking past
 * it: off a train two people with the same look walked to the same stair side by side, and one coming down a stair
 * walked past their copy waiting by a door (Embarcadero).
 * @param {number[]} looks the looks to pick from
 * @param {{s: number, l: number}[]} [way]
 */
export function strangerAt(people, s, l, looks, random, way = []) {
  const room = lookRoom(people, s, l, looks, way);
  const apart = looks.filter((v) => room.get(v).at >= 1);
  const others = apart.filter((v) => room.get(v).way >= 1);
  if (others.length) return others[Math.floor(random() * others.length)];
  // no look is clear of the spot and the way both: of those clear of the spot the one whose copies pass farthest off;
  // with none, as in a packed crowd, the one whose nearest copy is farthest off, so no two stand side by side
  const [pool, by] = apart.length ? [apart, 'way'] : [looks, 'at'];
  const start = Math.floor(random() * pool.length); // ties go round from a random look, not always the first
  return pool.map((_, k) => pool[(k + start) % pool.length]).reduce((best, v) => (room.get(v)[by] > room.get(best)[by] ? v : best));
}

/**
 * For each look, { at, way }: how far its nearest copy is from (s, l), and how near any copy comes to way walking in
 * step (strangerAt), as shares of the room each needs: 1 or more is far enough. A look nobody has gets Infinity.
 */
export function lookRoom(people, s, l, looks, way = []) {
  const at = (p) => Math.hypot((p.spot ?? p).s - s, (p.spot ?? p).l - l) / TWINS_M;
  const passing = (p) => (way.length ? closest(way, p.route?.length ? pathPoints(p, p.route) : [p.spot ?? p]) / PASS_M : Infinity);
  const room = new Map(looks.map((v) => [v, { at: Infinity, way: Infinity }]));
  for (const p of people) {
    const r = room.get(p.variant);
    if (r) room.set(p.variant, { at: Math.min(r.at, at(p)), way: Math.min(r.way, passing(p)) });
  }
  return room;
}

/**
 * Give everyone of a crowd a look (variant), once all have their places, seats too: along the platform from one end, so
 * each needs to differ only from those just before. Dealt while the places were still being picked, the last in a busy
 * crowd found every look taken around them, and a sitter moved next to their double.
 * @param {object[]} crowd placeCrowd's, after seatCrowd
 * @param {number[]} looks
 * @param {(look: number) => boolean} canSit whether that person has the sitting clips
 * @param {() => number} random
 */
export function dealLooks(crowd, looks, canSit, random) {
  const sitting = looks.filter(canSit);
  const along = [...crowd].sort((a, b) => a.s - b.s);
  const dealt = looksApart(along.map((p) => ({ s: p.s, l: p.l, looks: p.seat ? sitting : looks })), random);
  const lookOf = new Map(along.map((p, i) => [p, dealt[i]]));
  return crowd.map((p) => ({ ...p, variant: lookOf.get(p) }));
}

/**
 * A look for each place in turn, as far as can be from those before it with the same one (strangerAt).
 * @param {{s: number, l: number, looks: any[]}[]} places in metres, and the looks each can have
 */
export function looksApart(places, random) {
  const dealt = [];
  for (const { s, l, looks } of places) dealt.push({ s, l, variant: strangerAt(dealt, s, l, looks, random) });
  return dealt.map((p) => p.variant);
}

/**
 * Which line of a door someone joins, by its side (sign): the one they head for unless the same person already stands
 * in it, then the one across the door if usable(-sign) and no copy stands there either, else 0 and they wait for a
 * later train. Riders join from far along the platform, so one line could hold two copies 0.7 m apart (Embarcadero).
 * @param {{[-1]: {variant: number}[], [1]: {variant: number}[]}} queue the door's two lines
 * @param {number} sign the side they head for, -1 or 1
 * @param {number} variant their look
 * @param {(sign: number) => boolean} usable whether they can take the other line
 * @returns {number} -1, 1 or 0
 */
export function lineWithoutTwin(queue, sign, variant, usable) {
  const twin = (k) => queue[k].some((p) => p.variant === variant);
  if (!twin(sign)) return sign;
  return !twin(-sign) && usable(-sign) ? -sign : 0;
}

/**
 * The waiting crowd of one visit: [{ s, l, side, facing, clip, phase }]; who they are comes after (dealLooks).
 * facing is radians away from looking straight across at the track on that side (pickFacing).
 * Some stand in twos and threes, and most of those turn to each other.
 * @param {object} platform PLATFORMS entry
 * @param {object} station centerline.json station
 * @param {{near: number, far: number}} counts people to place on each side
 * @param {() => number} random
 * @param {(s: number, l: number) => boolean} [inTheWay] places to be kept clear, as the paths out of the doors
 * @param {{marks: {near: number[], far: number[]}, exitsS: number[]}} [layout] the door marks on each side and where
 *   the stairs and escalators come down: with them people bunch as real riders do; without, they spread evenly
 */
export function placeCrowd(platform, station, counts, random, inTheWay = () => false, layout = null) {
  const people = [];
  const fits = (s, l) => isWaitingSpot(platform, station, s, l) && !inTheWay(s, l) && people.every((p) => Math.hypot(p.s - s, p.l - l) >= SPACING_M);
  const s0 = station.s_platform_start + END_MARGIN_M;
  const length = station.s_platform_end - END_MARGIN_M - s0;
  const count = counts.near + counts.far;
  const placedOn = { near: 0, far: 0 };
  const where = layout && crowdShape(s0, length, layout.exitsS);
  const lines = new Map(); // door line -> how many stand in it
  const lineShare = (side) => LINE_SHARE[0] + (LINE_SHARE[1] - LINE_SHARE[0]) * Math.min(1, counts[side] / length / RUSH_PER_M);
  for (let tries = 0; people.length < count && tries < count * 40; tries++) {
    const side = placedOn.near < counts.near ? 'near' : 'far';
    const sameSide = people.filter((p) => p.side === side);
    const [lo, hi] = waitingBand(platform, side);
    const inLine = where && layout.marks[side].length > 0 && random() < lineShare(side);
    const spot = inLine ? lineSpot(lines, layout.marks[side], where(random), side, lo, hi, fits, random) : null;
    const friend = !spot && sameSide.length > 0 && random() < 0.3 ? sameSide[Math.floor(random() * sameSide.length)] : null;
    const s = spot ? spot.s : friend ? friend.s + (random() - 0.5) * 2.2 : where ? where(random) : s0 + random() * length;
    const l = spot ? spot.l : friend ? friend.l + (random() - 0.5) * 1.4 : lo + random() * (hi - lo);
    if (!spot && !fits(s, l)) continue;
    if (spot) lines.set(spot.line, (lines.get(spot.line) ?? 0) + 1);
    placedOn[side] += 1;
    const person = { s, l, side, facing: pickFacing(random, !!spot), clip: pickClip(random), phase: random() };
    people.push(person);
    if (friend && random() < TALK_SHARE) for (const [a, b] of [[person, friend], [friend, person]]) {
      a.facing = Math.atan2(b.l - a.l, b.s - a.s) - towardTrack(side) + (random() - 0.5) * 0.6;
    }
  }
  return people;
}

/**
 * Picks where along the platform someone waits, from s0 for length metres: thicker within EXIT_SPREAD_M of the foot
 * of each stair or escalator (exitsS) and thinner toward the ends. Returns (random) => s.
 */
export function crowdShape(s0, length, exitsS) {
  const weight = (s) => {
    const ends = Math.min(1, Math.min(s - s0, s0 + length - s) / END_RAMP_M);
    const byExits = exitsS.reduce((sum, e) => sum + Math.exp(-0.5 * ((s - e) / EXIT_SPREAD_M) ** 2), 0);
    return (END_SHARE + (1 - END_SHARE) * ends) * (AWAY_SHARE + Math.min(1, byExits));
  };
  let most = 0;
  for (let s = s0; s <= s0 + length; s += 1) most = Math.max(most, weight(s));
  return (random) => {
    for (;;) {
      const s = s0 + random() * length;
      if (random() * most <= weight(s)) return s;
    }
  };
}

/**
 * A place at the back of a door line near s: a line stands either side of a door's path, two abreast (LINE_FLANK_M),
 * and grows back from the yellow strip, a row every SPACING_M, as deep as the waiting band allows (LINE_ROWS at most). When the
 * lines at the nearest door are full people join the next door's. Null when the nearest three are full.
 * @param {Map<string, number>} lines how many stand in each line so far
 */
function lineSpot(lines, marks, s, side, lo, hi, fits, random) {
  const rows = Math.min(LINE_ROWS, Math.floor((hi - lo) / SPACING_M) + 1);
  const nearest = [...marks].sort((a, b) => Math.abs(a - s) - Math.abs(b - s)).slice(0, 3);
  const first = random() < 0.5 ? -1 : 1;
  for (const mark of nearest) {
    for (const flank of [first, -first]) {
      const line = `${side}:${mark.toFixed(1)}:${flank}`;
      const k = lines.get(line) ?? 0;
      const deep = Math.min(Math.floor(k / LINE_FLANK_M.length) * SPACING_M + (random() - 0.5) * 0.1, hi - lo);
      const out = LINE_FLANK_M[k % LINE_FLANK_M.length] + (random() - 0.5) * 0.15;
      const at = { s: mark + flank * out, l: side === 'near' ? lo + Math.max(0, deep) : hi - Math.max(0, deep), line };
      if (k < rows * LINE_FLANK_M.length && fits(at.s, at.l)) return at;
    }
  }
  return null;
}

/**
 * Where a train's doorways are, as distances behind its front nose. The last car is a lead car turned round, and a train made
 * of two has two more lead cars in its middle (trains.js joinedCab).
 * @param {number} cars cars in the train
 * @param {typeof CAR} [car] whose cars they are (trains.js car), the player's unless given
 */
export function doorOffsets(cars, car = CAR) {
  const { pitchM, leadPitchM, noseOverhangM, leadDoorsM, middleDoorsM } = car;
  const out = [...leadDoorsM];
  for (let i = 1; i < cars - 1; i++) {
    const frontCoupler = i * pitchM + (leadPitchM - pitchM) - noseOverhangM;
    const cab = joinedCab(car, i, cars);
    if (cab === 'front') out.push(...leadDoorsM.map((d) => frontCoupler + noseOverhangM + d));
    else if (cab === 'back') out.push(...leadDoorsM.map((d) => frontCoupler + leadPitchM - noseOverhangM - d).reverse());
    else out.push(...middleDoorsM.map((d) => frontCoupler + d));
  }
  const lastNose = consistLength(cars, car) - 2 * noseOverhangM;
  out.push(...leadDoorsM.map((d) => lastNose - d).reverse());
  return out;
}

/** The nearest door to s within reach metres, or null. */
export function nearestDoor(doorsS, s, reach) {
  let best = null;
  for (const d of doorsS) if (Math.abs(d - s) <= reach && (best === null || Math.abs(d - s) < Math.abs(best - s))) best = d;
  return best;
}
