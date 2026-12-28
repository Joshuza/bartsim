// Where each train on the other track is at any moment of the day. The trains run BART's
// real weekday timetable (assets/sf/other_trains_southbound.json and other_trains_northbound.json,
// built by pipeline/build_other_trains.py) on the other track, which is the line the player would
// drive the other way (config.js OTHER_TRAINS). They are driven between stations by the same automatic train operation and train physics as the player's
// train (ato.js, train.js): they accelerate, hold under the speed codes, brake to the
// platform, stand for the film's dwell and close their doors. No three.js or DOM, so node
// can test it; otherTrains.js puts the cars in the scene.
//
// How the timetable becomes motion. BART's timetable gives whole minutes, and BART trains do
// not wait at stations to keep to it: in the film the train runs 0.2 to 3 minutes ahead of the
// timetable. They do keep the timetable's longer holds, such as the Orange Line's 3 minutes at MacArthur
// (withHolds). So each train runs freely (drive, stand, drive...) and its whole run is shifted in
// time so that, on average over its stations, it leaves each one when the timetable says. A train
// that runs freely slips against the timetable by about the same amount on the same stretch, so that
// much is allowed for (slipAlong): without it, trains that share only a part of the line would come
// out too close to each other there.
//
// Where a train joins or leaves the line. One that begins or ends its run at a platform stands there
// a while. The others come out of, or run into, a tunnel at a junction (the timetable's `ends`): each
// car is there from the moment it passes that point, so the train turns in or off car by car.
//
// Speed codes on the other track: each point
// takes the speed limit of the player's track beside it (track.js withFilmLimits). The codes for
// the opposite direction are not published; on shared box sections and crossovers they are
// likely the same, in the bores a guess.
import { CAR, consistLength, drivenAs, STOP } from './config.js';
import { atoDemand } from './ato.js';
import { createTrack, ownArclength } from './track.js';
import { createTrain, stepTrain } from './train.js';
import { TRAINS, trainOfTrip } from './trains.js';

// Simulation step, five of the game's: some fifty legs are driven while the loading screen waits, in 0.1 to 0.25 s
// instead of 0.6, and a train takes a quarter of a second longer over each.
const STEP_S = 0.25;
const SAMPLE_S = 0.5; // a leg's position is kept this often and interpolated between
const LIMIT_STEP_M = 10; // the other track's speed limits are read off the player's track this often
// A train that comes out of a junction has started, and one that leaves by it will stop, this far
// beyond it, unseen, so that it passes the junction at speed.
const RUN_UP_M = 1200;
const LEG_TIMEOUT_S = 900;
const HELD_S = 120; // a stand this long in the timetable is a hold, not rounding (withHolds)

/**
 * Seconds a train stands at a station: the film's dwell where it has one (config.js STOP), else BART's 20 s plus door closing.
 * @param {string} name
 * @param {{doorCloseS: number}} [times] the train's own door times (trains.js doors), or the player's
 */
export const standSeconds = (name, times = STOP) => STOP.filmStandS[name] ?? STOP.dwellS + times.doorCloseS;

/**
 * Whether the doors of a train at a platform are open: from doorWaitS after it stopped, as the player's do, until
 * doorCloseS before it leaves, by its own door times: the two kinds of train differ.
 * @param {{ standing: boolean, stoodS: number, standLeftS: number }} where from at(), or one of otherTrains.nearby
 * @param {{ doorWaitS: number, doorCloseS: number }} [times] trains.js doors
 */
export const doorsOpenAt = (where, times = where.doorTimes ?? STOP) => where.standing && where.stoodS >= times.doorWaitS && where.standLeftS > times.doorCloseS;

/** Which train runs a trip of the timetable, as an id of trains.js, and how long that makes it. */
export const kindOf = (trip) => trainOfTrip(trip.id, CAR.train);
const lengthOf = (trip) => consistLength(trip.cars, TRAINS[kindOf(trip)].car);

/** The player's arclength beside a point of the other track. One of the two lines carries the other's arclength as its fifth column. */
function besidePlayer(pts, playerPoints) {
  if (pts[0].length < 5) {
    if (!(playerPoints?.[0].length > 4)) throw new Error('neither track has a fifth column, s_main, to say where they lie beside each other');
    return ownArclength(playerPoints);
  }
  const step = pts[1][0] - pts[0][0];
  return (s) => {
    const x = Math.min(Math.max(s / step, 0), pts.length - 1);
    const i = Math.min(Math.floor(x), pts.length - 2);
    return pts[i][4] + (pts[i + 1][4] - pts[i][4]) * (x - i);
  };
}

/**
 * The other track as a track object (track.js), with speed limits read off the player's track beside it.
 * @param {object} otherData the other track's centerline (points [s, east, north, up] or [.., s_main])
 * @param {object} mainTrack the player's track, from createTrack(withFilmLimits(...))
 * @param {number[][]} [playerPoints] the points of the player's centerline, for another track without a fifth column
 * @returns {{track: object, sMainAt(s: number): number, forwardToOwn(m: number): number}} forwardToOwn: from
 *   the forward line's arclength (the timetable's `ends`) to the other track's own
 */
export function createOtherTrack(otherData, mainTrack, playerPoints) {
  const pts = otherData.points;
  const sMainAt = besidePlayer(pts, playerPoints);
  const length = pts[pts.length - 1][0];
  const limits = [];
  for (let s = pts[0][0]; s < length; s += LIMIT_STEP_M) {
    const kmh = mainTrack.limitAt(sMainAt(s + LIMIT_STEP_M / 2)) * 3.6;
    const last = limits.at(-1);
    if (last && Math.abs(last.kmh - kmh) < 1e-6) last.s1 = Math.min(s + LIMIT_STEP_M, length);
    else limits.push({ s0: s, s1: Math.min(s + LIMIT_STEP_M, length), kmh, source: 'beside' });
  }
  return { track: createTrack({ ...otherData, speed_limits: limits }), sMainAt, forwardToOwn: pts[0].length > 4 ? ownArclength(pts) : (m) => m };
}

/**
 * The siding some trains end on beside the other track (build_other_trains.py `siding`): the same track with the same
 * arclength, moved sideways between two switches, and its platform on the other side of the train.
 * @param {object} track the other track
 * @param {{station: string, platform_side: string, from_s: number, step_m: number, left_m: number[]}} siding
 */
export function besideTrack(track, { station, platform_side: side, from_s: from, step_m: step, left_m: left }) {
  const ahead = [0, 0, 0];
  return {
    ...track,
    stations: track.stations.map((st) => (st.name === station ? { ...st, platform_side: side } : st)),
    at(s, out = [0, 0, 0]) {
      track.at(s, out);
      const x = (s - from) / step;
      if (x <= 0 || x >= left.length - 1) return out;
      const i = Math.floor(x);
      const aside = left[i] + (left[i + 1] - left[i]) * (x - i);
      track.at(s + 1, ahead);
      const [dx, dz] = [ahead[0] - out[0], ahead[2] - out[2]];
      const run = Math.hypot(dx, dz);
      out[0] += (dz / run) * aside; // left of the way it runs: x east, z south
      out[2] -= (dx / run) * aside;
      return out;
    },
  };
}

const BESIDE_M = 2; // the middle of a track, by its points 2 m apart, against where a platform wants it

/**
 * Whether the trains the other way stop on a track through this point, at this station. At MacArthur they stop at the next
 * platform over, at SFO on the player's own track and at 12th and 19th St a floor away.
 * @param {{stations: object[], points: number[][]}} otherData the other track's centerline (points [s, east, north, up])
 * @param {string} name the station
 * @param {number[]} at [x, y, z] in the scene
 */
export function stopsBeside({ stations, points }, name, [x, y, z]) {
  const station = stations.find((st) => st.name === name);
  if (!station) return false;
  return points.some(([s, east, north, height]) => s > station.s_platform_start && s < station.s_platform_end
    && Math.hypot(east - x, north + z) < BESIDE_M && Math.abs(height - y) < BESIDE_M);
}

/**
 * Drive from standing at fromS to a stop at toS under automatic train operation.
 * @returns {{duration: number, s: Float64Array, v: Float64Array}} position and speed every SAMPLE_S
 */
export function simulateLeg(track, fromS, toS, trainLength) {
  const train = createTrain(fromS);
  const s = [fromS];
  const v = [0];
  let t = 0;
  let next = SAMPLE_S;
  while (t < LEG_TIMEOUT_S) {
    train.autoDemand = atoDemand(train, track, toS).demand;
    stepTrain(train, track.grade(train.s, trainLength), STEP_S);
    t += STEP_S;
    if (t >= next - 1e-9) {
      s.push(train.s);
      v.push(train.v);
      next += SAMPLE_S;
    }
    if (train.v === 0 && train.s > fromS + 1) break; // stopped, after moving off (the brake takes a moment to release)
  }
  if (Math.abs(train.s - toS) > 1) throw new Error(`a leg from ${fromS} to ${toS} stopped at ${train.s.toFixed(1)}`);
  return { duration: (s.length - 1) * SAMPLE_S, s: Float64Array.from(s), v: Float64Array.from(v) };
}

/** Position and speed t seconds into a leg, written into `out`. */
export function legAt(leg, t, out = {}) {
  const x = Math.min(Math.max(t / SAMPLE_S, 0), leg.s.length - 1);
  const i = Math.min(Math.floor(x), leg.s.length - 2);
  const k = x - i;
  out.s = leg.s[i] + (leg.s[i + 1] - leg.s[i]) * k;
  out.v = leg.v[i] + (leg.v[i + 1] - leg.v[i]) * k;
  return out;
}

/**
 * The legs of every trip, each driven once for each kind and length of train however many trips share it.
 * @param {object} track the other track
 * @param {Record<string, number>} ends where trains join and leave, on the track's own arclength
 * @param {Map<string, object>} [driven] legs driven already (driveLegs), by `from|to|length|kind`
 * @param {(from: number, to: number, length: number, kind: string) => object} [drive] how a leg not among them is made
 */
function createLegs(track, ends, driven = new Map(), drive = (from, to, length, kind) => drivenAs(kind, () => simulateLeg(track, from, to, length))) {
  const legFor = (length, kind) => (from, to) => {
    const key = `${from}|${to}|${length}|${kind}`;
    if (!driven.has(key)) driven.set(key, drive(from, to, length, kind));
    return driven.get(key);
  };
  // Without a word about it (undefined), a trip runs in and out past the ends of the track.
  const endAt = (name, trackEnd) => (name === undefined ? trackEnd : name === null ? null : ends[name]);

  /** What planTrip needs of one trip's legs, and from where to where on the track the train is there to see. */
  return (trip) => {
    const length = lengthOf(trip);
    const leg = legFor(length, kindOf(trip));
    const first = trip.first ?? 0;
    const marks = track.stations.slice(first, first + trip.times.length).map((st) => track.stopPoint(st, length, TRAINS[kindOf(trip)].car));
    const from = endAt(trip.enter, track.start);
    const to = endAt(trip.leave, track.length);
    if (Number.isNaN(from) || from === undefined || to === undefined) throw new Error(`trip ${trip.id} has an end the timetable does not place: ${trip.enter}, ${trip.leave}`);
    return {
      marks,
      entry: from === null ? null : leg(from - RUN_UP_M, marks[0]),
      between: marks.slice(1).map((mark, i) => leg(marks[i], mark)),
      exit: to === null ? null : leg(marks.at(-1), to + RUN_UP_M),
      from: from ?? track.start,
      to: to ?? track.length,
    };
  };
}

/**
 * A trip's stands, each at least the timetable's hold where it holds the train mid-run. BART's timetable
 * gives whole minutes, so 0 or 1 minute between arrival and departure is rounding; a longer one is a hold:
 * all but the first Orange Line train of the day toward Berryessa stand 3 minutes at MacArthur (BART GTFS,
 * weekday 2026), and the Cab Cam ride stood about 150 s there (youtube a6C6z0BRYEM).
 */
function withHolds(trip, stands) {
  return stands.map((s, i) => {
    const hold = i > 0 && i < stands.length - 1 ? trip.times[i][1] - trip.times[i][0] : 0;
    return hold >= HELD_S ? Math.max(s, hold) : s;
  });
}

/** When a train running freely leaves each of its stations, counted from leaving the first. */
function freeDepartures(legs, stands) {
  const departs = [0];
  legs.between.forEach((leg, i) => departs.push(departs[i] + leg.duration + stands[i + 1]));
  return departs;
}

/**
 * How many seconds the timetable has gained on a freely running train by each station of the track, on
 * average over the trips, less the mean over the stations.
 * @param {{trip: object, legs: object, stands: number[]}[]} runs
 * @param {number} count stations on the track
 */
function slipAlong(runs, count) {
  const sums = new Array(count).fill(0);
  const trips = new Array(count).fill(0);
  for (const { trip, legs, stands } of runs) {
    const free = freeDepartures(legs, stands);
    for (let i = 1; i < free.length; i++) {
      const station = (trip.first ?? 0) + i;
      sums[station] += trip.times[i][1] - trip.times[i - 1][1] - (free[i] - free[i - 1]);
      trips[station] += 1;
    }
  }
  let slip = 0;
  const along = sums.map((sum, i) => (slip += trips[i] ? sum / trips[i] : 0));
  const mean = along.reduce((a, b) => a + b, 0) / count;
  return along.map((s) => s - mean);
}

/**
 * One trip's run as phases in seconds after midnight: [{ t0, t1, leg } | { t0, t1, s, station }].
 * @param {{times: number[][], first?: number, stand_before_s?: number, stand_after_s?: number}} trip from the
 *   timetable: [arrival, departure] at each of its stations, and how long it stands where its run begins or ends
 * @param {{marks: number[], entry: object | null, between: object[], exit: object | null}} legs
 * @param {number[]} stands seconds standing at each of its stations
 * @param {number[]} [slip] slipAlong, for every station of the track
 */
export function planTrip(trip, legs, stands, slip = []) {
  const first = trip.first ?? 0;
  const departs = freeDepartures(legs, stands);
  // Shift so it leaves each station, on average, when the timetable says.
  const shift = trip.times.reduce((sum, [, dep], i) => sum + dep - departs[i] - (slip[first + i] ?? 0), 0) / departs.length;
  const phases = [];
  const standing = legs.marks.map((_, i) => (i === 0 && trip.stand_before_s) || (i === legs.marks.length - 1 && trip.stand_after_s) || stands[i]);
  let t = shift - standing[0] - (legs.entry?.duration ?? 0);
  const add = (duration, phase) => {
    phases.push({ t0: t, t1: t + duration, ...phase });
    t += duration;
  };
  if (legs.entry) add(legs.entry.duration, { leg: legs.entry });
  legs.marks.forEach((s, i) => {
    add(standing[i], { s, station: first + i });
    const leg = legs.between[i] ?? legs.exit;
    if (leg) add(leg.duration, { leg });
  });
  return phases;
}

/** Where the timetable's trains join and leave the other track, on its own arclength. */
const ownEnds = (timetable, forwardToOwn) => Object.fromEntries(Object.entries(timetable.ends ?? {}).map(([name, m]) => [name, forwardToOwn(m)]));

/**
 * Drive every leg the timetable needs, with `rest` between legs (nextFrame.js createRest). All in one go they held the
 * loading bar still for 100 to 270 ms.
 * @returns {Promise<Map<string, object>>} createSchedule's `driven`
 */
export async function driveLegs(timetable, track, forwardToOwn = (m) => m, rest = async () => {}) {
  const wanted = new Map(); // the legs the trips ask for, each as [from, to, length, kind]
  const noteLegs = createLegs(track, ownEnds(timetable, forwardToOwn), wanted, (...leg) => leg);
  for (const trip of timetable.trips) noteLegs(trip);
  const driven = new Map();
  for (const [key, [from, to, length, kind]] of wanted) {
    driven.set(key, drivenAs(kind, () => simulateLeg(track, from, to, length)));
    await rest();
  }
  return driven;
}

/**
 * The trains of the timetable, ready to ask where each one is.
 * @param {{trips: object[], ends?: Record<string, number>}} timetable other_trains_southbound.json or other_trains_northbound.json
 * @param {object} track the other track (createOtherTrack(...).track)
 * @param {(m: number) => number} [forwardToOwn] createOtherTrack(...).forwardToOwn, for the timetable's ends
 * @param {Map<string, object>} [driven] the legs from driveLegs; any not there are driven now
 */
export function createSchedule(timetable, track, forwardToOwn = (m) => m, driven = undefined) {
  const legsOf = createLegs(track, ownEnds(timetable, forwardToOwn), driven);
  const stands = track.stations.map((st) => standSeconds(st.name));
  const standsOf = Object.fromEntries(Object.entries(TRAINS).map(([kind, { doors }]) => [kind, track.stations.map((st) => standSeconds(st.name, doors))]));
  const runs = timetable.trips.map((trip) => {
    const first = trip.first ?? 0;
    return { trip, legs: legsOf(trip), stands: withHolds(trip, standsOf[kindOf(trip)].slice(first, first + trip.times.length)) };
  });
  const slip = slipAlong(runs, track.stations.length);
  const trains = runs.map(({ trip, legs, stands: own }) => {
    const phases = planTrip(trip, legs, own, slip);
    const stops = legs.marks.map((s, i) => ({ name: track.stations[(trip.first ?? 0) + i].name, s }));
    return { trip, phases, stops, from: legs.from, to: legs.to, start: phases[0].t0, end: phases.at(-1).t1, kind: kindOf(trip), lengthM: lengthOf(trip), now: {} };
  });
  const runningNow = []; // filled anew by running(), with each train's own `now`
  // A train whose run ends at a station is not due there for riders: BART's boards and voice give the trains leaving
  // (the Green and Blue Lines at Daly City, the Orange at Richmond).
  const endsAt = (train, station) => train.trip.destination === track.stations[station]?.name;
  return {
    trains,
    stands,

    /**
     * Where a train is at clock time t (seconds after midnight): { s, v, standing, station, legLeftS } with s the
     * front of the train on the other track and legLeftS the seconds until it next stops, or null when no part
     * of it is between the places where it joins and leaves (train.from and train.to). Written into `out`.
     */
    at(train, t, out = {}) {
      if (t < train.start || t > train.end) return null;
      const phase = train.phases.find((p) => t <= p.t1);
      out.standing = !phase.leg;
      out.station = phase.leg ? null : phase.station;
      out.stoodS = phase.leg ? null : t - phase.t0;
      out.standLeftS = phase.leg ? null : phase.t1 - t;
      out.legLeftS = phase.leg ? phase.t1 - t : null;
      if (phase.leg) {
        legAt(phase.leg, t - phase.t0, out);
        return out.s > train.from && out.s - train.lengthM < train.to ? out : null;
      }
      out.s = phase.s;
      out.v = 0;
      return out;
    },

    /**
     * The next train to stop at a station after clock time t, and the seconds until it stops
     * there: { train, inS }, or null when no train is due. For the platform's arrival-time line; none ending there.
     * @param {number} station index into the other track's stations
     * @param {number} t seconds after midnight
     * @param {(where: {train: object}) => boolean} [isOut] trains to leave out
     */
    nextArrival(station, t, isOut = () => false) {
      let best = null;
      for (const train of trains) {
        if (endsAt(train, station) || isOut({ train })) continue;
        const stop = train.phases.find((p) => !p.leg && p.station === station && p.t0 > t);
        if (stop && (!best || stop.t0 - t < best.inS)) best = { train, inS: stop.t0 - t };
      }
      return best;
    },

    /**
     * The trains standing at or due at a station at clock time t, soonest first, for the platform
     * signs: [{ train, inS, standing }], inS 0 for one standing there, none ending there.
     * @param {number} station index into the other track's stations
     * @param {number} t seconds after midnight
     * @param {number} count how many at most
     * @param {(where: {train: object}) => boolean} [isOut] trains to leave out
     */
    arrivals(station, t, count, isOut = () => false) {
      const out = [];
      for (const train of trains) {
        if (endsAt(train, station) || isOut({ train })) continue;
        const stop = train.phases.find((p) => !p.leg && p.station === station && p.t1 > t);
        if (stop) out.push({ train, inS: Math.max(0, stop.t0 - t), standing: stop.t0 <= t });
      }
      return out.sort((a, b) => a.inS - b.inS).slice(0, count);
    },

    /** [{ train, s, v, standing, station, stoodS, standLeftS }] for every train running at t: the same list each time, filled anew. */
    running(t) {
      runningNow.length = 0;
      for (const train of trains) {
        const where = this.at(train, t, train.now);
        if (!where) continue;
        where.train = train;
        runningNow.push(where);
      }
      return runningNow;
    },
  };
}

/**
 * The clock (seconds after midnight) at run.clock = 0, when the player's train leaves its first station: the
 * departure of a train of its own line from there in BART's timetable nearest the chosen time, so that it runs as
 * one of BART's trains (weekday Red trains leave Millbrae and Richmond at :11, :31 and :51). Where the
 * timetable has a trip only further on (its northbound Red trips begin past SFO), the start counts back from the
 * trip's arrival there by the run's legs and BART's own stands on the way, the 120 s turn at SFO included.
 * @param {{stations: string[], trips: {line: string, first?: number, times: number[][]}[]}} timetable the player's
 *   direction (config.js OTHER_TRAINS), whose times are [arrive, depart] from the trip's `first` station
 * @param {{stations: object[], scheduledSeconds: Function, dwellSeconds: Function}} track the player's track (createTrack)
 * @param {number} timeOfDayS the chosen time
 * @param {string} ownLine "Red"
 * @returns {number | null} null when the timetable has no train of that line
 */
export function ownDeparture(timetable, track, timeOfDayS, ownLine) {
  let best = null;
  for (const { startS } of ownLineStarts(timetable, track, ownLine)) {
    if (best == null || Math.abs(startS - timeOfDayS) < Math.abs(best - timeOfDayS)) best = startS;
  }
  return best;
}

// BART's Red trains are 20 minutes apart (GTFS v05, weekday): a departure this near the chosen time is the trip's train.
export const TIMETABLE_NEAR_S = 20 * 60;

/**
 * When the player's train leaves its first station: BART's departure of its line nearest the chosen time
 * (ownDeparture) where one leaves within TIMETABLE_NEAR_S of it. Outside the line's hours, or without a timetable,
 * the train runs as an extra at the chosen time itself, and the other trains keep to the timetable.
 * Arguments as ownDeparture's.
 * @returns {number}
 */
export function ownStart(timetable, track, timeOfDayS, ownLine) {
  const nearest = timetable ? ownDeparture(timetable, track, timeOfDayS, ownLine) : null;
  return nearest !== null && Math.abs(nearest - timeOfDayS) <= TIMETABLE_NEAR_S ? nearest : timeOfDayS;
}

const SAME_TRAIN_S = 60; // a start this close to the player's is its own train: BART's are 20 minutes apart

/**
 * How many trains of the player's line BART runs in front of the player's own train that day, and how many behind
 * it, so that the platform boards list no train before the day's first or after its last (platformSignText.js
 * ownTrackTrains), and how long each of them is, nearest first: BART runs Red trains of 5 cars off peak and 10 at
 * the peaks, which the timetable's trips carry. Arguments as ownDeparture's; startS is the player's
 * departure, one of the timetable's (ownDeparture).
 * @returns {{ahead: number, behind: number, aheadCars: (number | undefined)[], behindCars: (number | undefined)[]}}
 */
export function ownLineAround(timetable, track, startS, ownLine) {
  const trains = ownLineStarts(timetable, track, ownLine).sort((a, b) => a.startS - b.startS);
  const front = trains.filter((t) => t.startS < startS - SAME_TRAIN_S).reverse();
  const back = trains.filter((t) => t.startS > startS + SAME_TRAIN_S);
  return { ahead: front.length, behind: back.length, aheadCars: front.map((t) => t.cars), behindCars: back.map((t) => t.cars) };
}

/** How many cars BART ran on the player's own departure (one of the timetable's, ownDeparture): what its riders were counted in. */
export const ownTrainCars = (timetable, track, startS, ownLine) =>
  ownLineStarts(timetable, track, ownLine).find((t) => Math.abs(t.startS - startS) <= SAME_TRAIN_S)?.cars;

/** When each of the timetable's trains of the player's line leaves, or would leave, the trip's first station, and its cars. */
function ownLineStarts(timetable, track, ownLine) {
  const { stations } = track;
  // From leaving the first station to reaching each one, on BART's legs and stands.
  const toReach = [0];
  for (let i = 1; i < stations.length; i++) {
    const stand = i === 1 ? 0 : (stations[i - 1].reverse?.dwell_s ?? track.dwellSeconds(stations[i - 1]) + STOP.doorCloseS);
    toReach.push(toReach[i - 1] + stand + (track.scheduledSeconds(stations[i - 1], stations[i]) ?? NaN));
  }
  const starts = [];
  for (const trip of timetable.trips) {
    if (trip.line.split('-')[0] !== ownLine) continue; // "Red-N" is the Red Line
    const timeAt = (st) => trip.times[timetable.stations.indexOf(st.name) - (trip.first ?? 0)];
    const k = stations.findIndex((st) => timeAt(st) != null);
    if (k < 0) continue;
    const startS = k === 0 ? timeAt(stations[0])[1] : timeAt(stations[k])[0] - toReach[k];
    if (Number.isFinite(startS)) starts.push({ startS, cars: trip.cars });
  }
  return starts;
}

/** "15:30" -> seconds after midnight, or null when it is not a time. */
export function parseTimeOfDay(text) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(String(text ?? '').trim());
  if (!m || Number(m[1]) > 27 || Number(m[2]) > 59) return null;
  return Number(m[1]) * 3600 + Number(m[2]) * 60;
}

