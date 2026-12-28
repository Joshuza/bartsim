// What the views know about places along the line before the train gets there, so they never have to
// look for it while driving: which stops stand under a roof, and
// where to stand beside the track. Most of it is measured in the models (placesTable.js).
// cameras.js places the views with it, and people.js keeps passengers clear of where a camera stands.
import { smoothstep } from '../outsideView.js';
import { CAR_COUNTS, consistLength, TRAIN } from '../config.js';
import { ownArclength } from '../track.js';
import { PLACES } from './placesTable.js';
import { PATH } from './pathTable.js';
import { NEAR_PLACES } from './nearPlaces.js';
import { TUNNEL_PLACES } from './tunnelPlaces.js';

// Outside's default angle at a stop under a roof, from the end of the train: metres ahead, metres from the
// track's centre toward the platform, metres over the rail. Standing on the platform beside the end car, short of its joint
// with the next one and the two logos there. scripts/camera-places.mjs has it too.
const ON_PLATFORM = [-18, 3.2, 2.75];
const EASE_M = 40; // of track to get there, and back
const [USUAL_M, LONGEST_M] = [CAR_COUNTS.default, CAR_COUNTS.max].map((cars) => consistLength(cars));
const AT_END_M = 20; // it stands about this far in from the end of the train there
// Past SFO's roof the AirTrain's guideway and then Highway 101 stand over the track, on both ways out of the station. The usual
// angle went through them, so the one under the roof holds for this many metres more, coming and going.
const BRIDGES_M = { 'San Francisco International Airport': 365 };
// Where Outside stands on an underground platform: metres from the end of the train toward its middle, from the
// track's centre toward the platform, and over the rail. Each has 1.15 m or more free on every side at both ends of the
// train and in both directions, and sees the end cars. None stands 20 to 24 m in, at the joint of the first two cars, where the
// logo on the car beside it filled a side of the picture. Measured in the models (scripts/camera-room.mjs).
const STAND = [27, 3.1, 2.5];
const STANDS = {
  'San Bruno': [17, 3.4, 2.75], // columns stand 23 to 35 m in
  'South San Francisco': [19, 3.4, 2.75],
  'Glen Park': [27, 4.4, 2.75],
  'Civic Center / UN Plaza': [18, 3.7, 2.75],
  '19th Street Oakland': [18, 3.1, 2.75],
};
// Zooming out there goes back along the platform, on one straight line close to the train: metres from the track's
// centre and over the rail. It passes under the signs and between the train and the columns with 1 m free at every stop.
const LANE = { left: 2.62, h: 2.25, farthest: 170 };
const LANE_H = { 'Downtown Berkeley': 2.18 }; // its signs hang lower
// San Bruno's platform is too narrow beside the stairs at its north end: how far back from the front and from the rear.
const LANE_FARTHEST = { 'San Bruno': { north: [128, 0], south: [0, 126] } };
const TO_LANE_M = 6; // from the stand over to that line
const END_CAR = { inM: 11, h: 2.2 }; // what it looks at: the middle of the end car
// The spot on a platform: metres toward the platform, over the rail, and past where the train stops, so its front is in the picture.
const PLATFORM_SPOT = [3.2, 2.75, 12];
// But never past the platform's end: a 10-car train stops with its front at the end, and 12 m past it is the
// pit between the tracks. Then it stands this far short of the end, and the train pulls up beside it.
// At some stops a room or a wall fills the picture there, so a train that long has a spot of its own (full).
export const PLATFORM_END_SPARE_M = 1.5;
/** Where Trackside stands at a stop with this much platform past the front: [metres past the front, toward the platform, over the rail]. */
function onPlatform({ spot: [l, h, past = PLATFORM_SPOT[2]] = PLATFORM_SPOT, full = [l, h, PLATFORM_END_SPARE_M] }, roomM) {
  return past <= roomM - PLATFORM_END_SPARE_M ? [past, l, h] : [roomM - full[2], full[0], full[1]];
}
const ROUND_M = [-24, -18, -12, -6, 0, 6, 12, 18, 24]; // Outside's path is the mean of its table at these places round the camera, so it has no corners
const NEAR_STATION_M = 120; // no spot beside the track this close before one on a platform

/** Where Outside stands on a station's underground platform: [metres in from either end of the train, from the track's centre toward the platform, over the rail]. */
export const outsideStand = (name) => STANDS[name] ?? STAND;

/**
 * Every place Outside or Trackside may stand on a station's platform, for the passengers to keep out of: Outside's
 * underground stand, under a canopy its angle, and Trackside's spot past the train's front, in either direction. A train
 * that turned round leaves the other way, so its spot is past the end that came in as its rear. Each is
 * [metres in from either end of the train (less than 0: beyond it), from the track's centre toward the platform, and true
 * when it is from the front end only].
 * @param {object} [table] placesTable.js
 * @param {number} [roomM] how much platform there is past the stopped train's front
 */
export function outsideStands(name, table = PLACES, roomM = Infinity) {
  const stops = ['north', 'south'].map((way) => table[way].stops[name] ?? {});
  const roofed = stops.filter((stop) => stop.hidden).map(({ angle = ON_PLATFORM }) => [-angle[0], angle[1]]);
  // and Trackside's spot just past the front of the stopped train (createPlaces spotAt), in either direction
  const trackside = stops.map((stop) => {
    const [past, l] = onPlatform(stop, roomM);
    return [-past, l, true];
  });
  const turned = stops.filter((stop) => stop.leaving).map(({ leaving: [l, , past = PLATFORM_SPOT[2]] }) => [TRAIN.lengthM + past, l, true]);
  return [outsideStand(name).slice(0, 2), ...roofed, ...trackside, ...turned];
}

/** Column i of a path's rows [m, left, up] at m, straight from one row to the next. */
function pathAt(path, m, i) {
  let low = 0;
  let high = path.length - 1;
  if (m <= path[0][0]) return path[0][i];
  if (m >= path[high][0]) return path[high][i];
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (path[middle][0] <= m) low = middle;
    else high = middle;
  }
  const [a, b] = [path[low], path[high]];
  return a[i] + ((b[i] - a[i]) * (m - a[0])) / (b[0] - a[0]);
}

/** The path at m without its corners: [left, up]. */
export const rounded = (path, m) => [1, 2].map((i) => ROUND_M.reduce((sum, d) => sum + pathAt(path, m + d, i), 0) / ROUND_M.length);

/**
 * @param {object} track from createTrack
 * @param {{points: number[][]}} centerline
 * @param {object} [table] placesTable.js, kept on the forward line's arclength as the models are
 * @param {object} [path] pathTable.js, the same
 */
export function createPlaces(track, centerline, table = PLACES, path = PATH) {
  const back = track.modelDir < 0;
  const own = back ? ownArclength(centerline.points) : (m) => m;
  const on = (m) => m >= Math.min(track.modelS(track.start), track.modelS(track.length)) && m <= Math.max(track.modelS(track.start), track.modelS(track.length));
  const { stops, spots } = table[back ? 'south' : 'north'];
  const side = (station) => (station.platform_side === 'right' ? -1 : 1);

  /** On the track, the same for every train: measured with one of the usual length, and as far as the ends of the longest one stop. */
  const underRoof = (station, [from, to]) => {
    const mark = track.stopPoint(station, USUAL_M);
    const longest = track.stopPoint(station, LONGEST_M);
    return [from <= AT_END_M - USUAL_M ? Math.min(mark + from, longest - LONGEST_M + AT_END_M) : mark + from, to >= -AT_END_M ? Math.max(mark + to, longest - AT_END_M) : mark + to];
  };
  const platforms = track.stations.map((station) => {
    const stop = stops[station.name] ?? {};
    const { hidden, angle = ON_PLATFORM, spot = PLATFORM_SPOT, leaving = spot } = stop;
    const roof = hidden && underRoof(station, hidden); // where the camera is under the canopy, if that hides the train
    return { station, roof, angle, stop, leaving, left: side(station) };
  });
  const spotAt = (stop, from, left, roomM = Infinity) => {
    const [m, l, h] = onPlatform(stop, roomM);
    return { s: from + m, from, at: [m, l * left, h], platform: true };
  };
  const onPlatforms = platforms.flatMap((p) => {
    const stop = track.stopPoint(p.station);
    const arriving = spotAt(p.stop, stop, p.left, p.station.s_platform_end - stop);
    // A train that turns round leaves from the platform's other end, with its other side to it.
    return p.station.reverse ? [arriving, spotAt({ spot: p.leaving }, track.departurePoint(p.station), -p.left)] : [arriving];
  });
  const { places: more, sees: seen } = NEAR_PLACES[back ? 'south' : 'north'];
  const seesAt = (m) => seen.find(([at]) => at === m)?.[1];
  const beside = spots.filter(([m]) => on(m)).map(([m, l, h]) => ({ s: own(m), from: own(m), at: [0, l, h], platform: false, sees: seesAt(m) }));
  const clear = beside.filter(({ s }) => !onPlatforms.some((p) => s > p.s - NEAR_STATION_M && s < p.s + 1));
  const inOrder = [...clear, ...onPlatforms].sort((p, q) => p.s - q.s);
  const stands = platforms.map(({ station, left }) => {
    const [a, l, h] = outsideStand(station.name);
    const mark = track.stopPoint(station);
    const [front, rear] = LANE_FARTHEST[station.name]?.[back ? 'south' : 'north'] ?? [LANE.farthest, LANE.farthest];
    /** Where it stands this far back along the platform, or at the stand itself if that is farther. */
    const standing = (farthest, way) => (m) => {
      const at = Math.min(Math.max(m, a), Math.max(farthest, a));
      const share = smoothstep(a, a + TO_LANE_M, at);
      return [way * at, (l + (LANE.left - l) * share) * left, h + ((LANE_H[station.name] ?? LANE.h) - h) * share];
    };
    const stand = (from, way, farthest) => ({ from, nearest: a, farthest: Math.max(farthest, a), back: standing(farthest, way), look: [way * END_CAR.inM, 0, END_CAR.h] });
    // A train that turned round starts from its new front, with its other side to the platform.
    const start = { s: track.departurePoint(station), left: station.reverse ? -left : left };
    return { name: station.name, left, mark, start, front: stand(mark, -1, front), rear: stand(mark - TRAIN.lengthM, 1, rear) };
  });

  const paths = path[back ? 'south' : 'north'];
  const nearer = [...TUNNEL_PLACES[back ? 'south' : 'north'], ...more].filter(([m]) => on(m)).map(([m, l, h, sees]) => ({ s: own(m), from: own(m), at: [0, l, h], platform: false, sees: seesAt(m) ?? sees })).sort((p, q) => p.s - q.s);

  return {
    /** Places that see the train where the next of `spots` does not yet, in order: the same, and sees: how far off, metres. */
    nearer,
    /** Where to stand beside the track, in the order the train comes to them: {s, from, at: [ahead of from, left, up], platform}. */
    spots: inOrder,
    /**
     * Where Outside stands on each platform if it is underground, until the player turns it, to see the train's front or its
     * rear: {name, left: 1 for a platform on the left and -1 on the right, mark, start: {s, left} of a trip that starts here, front, rear}, the last two {from, look, back(m): the point m from that end of the train, nearest, farthest}.
     */
    stands,

    /**
     * How far to the left and over the rail Outside stands in the open, clear of walls, decks and trees and with the train in sight (pathTable.js).
     * @param {number} s of the track beside the camera
     * @param {number} end which end of the train it watches: 1 the front, -1 the rear
     * @returns {[number, number]} as HOME in outside.js
     */
    clearOf(s, end) {
      const m = track.modelS(s);
      return rounded(paths[end > 0 ? 'front' : 'rear'], m);
    },

    /**
     * How far into an open stop under a canopy the default angle's camera is, 0 to 1, and the angle to look from there.
     * @param {number} s of the track beside the camera
     */
    under(s) {
      for (const { station, roof, angle, left } of platforms) {
        if (!roof) continue;
        // The way out of a reversal runs back along the way in, under the same roof, with the sides changed over.
        const turned = station.reverse && s > station.reverse.fold_s;
        const at = turned ? 2 * station.reverse.fold_s - s : s;
        const from = roof[0] - (BRIDGES_M[station.name] ?? 0);
        if (at <= from - EASE_M || at >= roof[1] + EASE_M) continue;
        const share = Math.min(smoothstep(from - EASE_M, from, at), 1 - smoothstep(roof[1], roof[1] + EASE_M, at));
        return { share, angle: [angle[0], angle[1] * (turned ? -left : left), angle[2]] };
      }
      return { share: 0, angle: ON_PLATFORM };
    },
  };
}
