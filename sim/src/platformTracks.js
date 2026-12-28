// Which track a red LED platform sign is for, and the trains on the tracks that the game does not run
// (platformSigns.js). BART hangs one board for each platform: every photo of 2025 and 2026 shows one
// platform's trains over a printed "PLATFORM 1" or "PLATFORM 2". Plain arithmetic, tested in node.

import { parseTimeOfDay as clockS } from './otherTrainsSchedule.js';

const MIDWAY_M = 0.8; // a board whose distances to two tracks differ by less hangs over the island's middle
const SAME_FLOOR_M = 1.5; // tracks whose height below a board differs by less are on one floor

/**
 * The tracks a board is for: the nearest on the floor it hangs over, or the nearest two for a board over
 * the middle of an island. ASSUMED: such a board gives each of its faces to one of them.
 * @param {number} l metres left of the player's track
 * @param {number} y the board's height
 * @param {{id: string, l: number, y: number}[]} tracks the player's track first
 * @returns {string[]} one or two track ids
 */
export function tracksFor(l, y, tracks) {
  const below = tracks.filter((t) => t.y < y);
  const floor = Math.min(...below.map((t) => y - t.y));
  const near = (below.length ? below.filter((t) => y - t.y < floor + SAME_FLOOR_M) : tracks).map((t) => ({ id: t.id, d: Math.abs(l - t.l) }));
  const [first, second] = [...near].sort((a, b) => a.d - b.d);
  if (!second || second.d - first.d > MIDWAY_M) return [first.id];
  return near.filter((t) => t === first || t === second).map((t) => t.id);
}

// Tracks beside a platform that neither the player nor the other trains run on: metres left of the Richmond-bound
// track (the station builders' measures from OpenStreetMap), and their trains as minutes past each 20, with the
// day's first and last, all departures in BART's GTFS feed of 2026 (v05, weekdays). After 19:30 the Pittsburg / Bay
// Point trains and every other SFO train stop. A track with no trains there shows the time.
// 9 cars: "9-CAR, YL LINE" at South San Francisco, August 2026. ASSUMED: 9 all day, where BART runs its busiest
// Yellow trains at 10.
const yellow = (destination, minute, first, last = '24:00') => ({
  destination, minute, line: 'Yellow', cars: 9, firstS: clockS(first), lastS: clockS(last),
});
const THIRD_TRACKS = {
  MacArthur: [
    { l: 12.3, trains: [yellow('Antioch', 18, '05:18'), yellow('Pittsburg / Bay Point', 9, '05:29', '19:29')] },
    { l: 16.5, trains: [yellow('SFO Airport', 3, '05:23', '23:03'), yellow('SFO Airport', 14, '05:14', '19:34'), yellow('Millbrae', 3, '23:23', '24:23')] },
  ],
  '19th Street Oakland': [{ l: 11.8, trains: [yellow('Antioch', 14, '05:14'), yellow('Pittsburg / Bay Point', 6, '05:26', '19:26')] }],
  '12th Street / Oakland City Center': [{ l: 11.8, trains: [yellow('Antioch', 12, '05:12'), yellow('Pittsburg / Bay Point', 4, '05:24', '19:24')] }],
  // The west track, beside platform 3, where riders only get off. The middle one is the southbound trains' own.
  'Daly City': [{ l: 15.3, trains: [] }],
  // Every weekday Yellow train leaves SFO from track 1 (GTFS stop Y10-1, BART's feed of 2026, v04), the outer track
  // beside the island of Platform 2, whose board the Cab Cam shows left of the middle track at the stub end. Its own
  // board read "SAN FRANCISCO / PTS BAYPOINT" in May 2025. Track 3 has no weekday trains.
  'San Francisco International Airport': [
    { l: -9.0, trains: [yellow('Antioch', 8, '05:06', '23:59'), yellow('Pittsburg / Bay Point', 0, '05:00', '18:40')] },
    // [CABCAM] youtu.be/75uZBphGvhE 06:44: of the two red boards at the stub end, the one over the island at l > 0 reads
    // "PLATFORM 4" and shows the time, so it is this track's board, though it hangs nearer ours (board: its middle, l).
    { l: 8.85, trains: [], board: 3.0 },
  ],
  Millbrae: [{ l: -4.4, trains: [] }, { l: -16.4, trains: [] }],
};
const PATTERN_S = 20 * 60;
// The boards list trains the game does not run: the other lines' on the player's track, and those of the third tracks.
// One nearer than this is left out, so no board says ARRIVING for a train nobody will see.
const UNSEEN_LEAST_S = 2 * 60;
// The closest BART runs trains on one track: 24 an hour each way through the Transbay Tube, its busiest part
// ("Transbay Corridor Core Capacity Program", bart.gov/about/projects/corecapacity, 2025).
const SPACING_S = 3600 / 24;

/** Whether a train due in inS would come within BART's closest spacing of the player's own train at that platform. */
const behindOwn = (inS, own) => own != null && inS > own.fromS - SPACING_S && inS < own.toS + SPACING_S;

/**
 * A station's further tracks in the player's frame: metres left of the player's own track.
 * @param {string} station
 * @param {boolean} northbound whether the player runs on the Richmond-bound track
 * @param {number} otherL where the other direction's track lies, left of the player's
 * @param {boolean} [reverses] whether the line turns round there (SFO): the run's track lists such a station at its
 *   arrival platform both ways (track.js chainCenterlines), so l faces the bumper in both directions and is not mirrored
 */
export function thirdTracks(station, northbound, otherL, reverses = false) {
  const across = (l) => (northbound || reverses ? l : otherL - l);
  return (THIRD_TRACKS[station] ?? []).map(({ l, trains, board }, i) => ({
    id: `third ${i}`, l: across(l), trains, ...(board != null && { board: across(board) }),
  }));
}

const BOARD_M = 0.6; // a board's middle this close to where a track's board hangs makes it that track's

/** The track whose board hangs at l, where it is not the track nearest the board (SFO's Platform 4), else undefined. */
export const boardOf = (l, tracks) => tracks.find((t) => t.board != null && Math.abs(t.board - l) < BOARD_M);

/**
 * The trains due on one of those tracks, grouped by destination as signPages takes them: none before the day's
 * first of a pattern or after its last.
 * @param {{destination: string, minute: number, line: string, cars: number, firstS?: number, lastS?: number}[]} trains
 * @param {number} timeOfDayS
 */
export function patternArrivals(trains, timeOfDayS) {
  const groups = new Map();
  for (const { destination, minute, line, cars, firstS = 0, lastS = Infinity } of trains) {
    const inS = (((minute * 60 - timeOfDayS) % PATTERN_S) + PATTERN_S) % PATTERN_S;
    // A second of slack: the train due at its first or last minute exactly is still one of BART's.
    const due = [0, 1, 2, 3].map((k) => inS + k * PATTERN_S).filter((s) => s >= UNSEEN_LEAST_S && timeOfDayS + s > firstS - 1 && timeOfDayS + s < lastS + 1).slice(0, 2);
    if (!due.length) continue;
    if (!groups.has(destination)) groups.set(destination, { destination, line, cars, trains: [] });
    groups.get(destination).trains.push(...due.map((s) => ({ inS: s })));
  }
  return [...groups.values()].map((g) => ({ ...g, trains: g.trains.sort((a, b) => a.inS - b.inS).slice(0, 2) }));
}

/**
 * The other lines' trains due on the player's own track, from BART's timetable for the player's direction
 * (other_trains_northbound.json or _southbound.json), grouped by destination as signPages takes them. BART's board
 * lists every line that stops at its platform. These trains never come: the game runs only the player's on
 * its track. None where the player's line stops at a platform of its own, off that track (MacArthur's 3 and 4).
 * @param {{stations: string[], trips: {line: string, destination: string, cars: number, first?: number, times: number[][]}[]}} timetable
 * @param {string} station
 * @param {number} timeOfDayS
 * @param {string} ownLine the player's line, "Red", which ownTrackTrains lists
 * @param {number} [count] how many trains at most, the soonest, as the other track's board takes
 * @param {{fromS: number, toS: number} | null} [own] when the player's train is at that platform, in seconds from
 *   now (ownTrainAt): no train is listed closer to it than BART's closest spacing
 */
export function sameWayArrivals(timetable, station, timeOfDayS, ownLine, count = 6, own = null) {
  const at = timetable.stations.indexOf(station);
  if (at < 0) return [];
  // Boards refresh every 0.5 s, so only the other lines' trains still to come are kept, each as a small object.
  let ownStops = false;
  const later = [];
  for (const trip of timetable.trips) {
    // A train whose run ends here is not on the board (the Green and Blue Lines at Daly City run on to the yard).
    const arriveS = trip.destination === station ? undefined : trip.times[at - (trip.first ?? 0)]?.[0];
    if (arriveS == null) continue;
    const line = trip.line.split('-')[0]; // "Yellow-S" is the Yellow Line
    if (line === ownLine) ownStops = true;
    else if (arriveS - timeOfDayS >= UNSEEN_LEAST_S && !behindOwn(arriveS - timeOfDayS, own)) later.push({ trip, line, arriveS });
  }
  if (!ownStops) return [];
  const groups = new Map();
  const due = later.sort((a, b) => a.arriveS - b.arriveS).slice(0, count);
  for (const { trip: { destination, cars }, line, arriveS } of due) {
    if (!groups.has(destination)) groups.set(destination, { destination, line, cars, trains: [] }); // the soonest one's line
    groups.get(destination).trains.push({ inS: arriveS - timeOfDayS });
  }
  return [...groups.values()].map((g) => ({ ...g, trains: g.trains.slice(0, 2) }));
}

/**
 * The soonest of those trains, for the platform voice's arrival time on the player's own platform:
 * { cars, line, destination, inS }, or null. The groups come soonest first, so it is the first group's first train.
 * own as for sameWayArrivals.
 */
export function nextSameWay(timetable, station, timeOfDayS, ownLine, own = null) {
  const [first] = sameWayArrivals(timetable, station, timeOfDayS, ownLine, undefined, own);
  return first ? { cars: first.cars, line: first.line, destination: first.destination, inS: first.trains[0].inS } : null;
}
