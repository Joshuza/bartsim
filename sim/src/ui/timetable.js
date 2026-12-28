// The run's timetable: when BART's train is due at each station, and the time of day. The HUD lists the next
// stations with BART's times, and nothing judges the player's train against them. The platform
// boards use how late or early the player's train runs (delaySeconds) to say when it comes.
//
// The times come from the track (track.js): the scheduled run time of each leg from BART's GTFS
// feed (scheduledSeconds, doors closed to arrival, the same measure the results use) and the time
// the train stands at each station (dwellSeconds plus the door closing, config.js STOP). The run's
// clock starts as the train leaves the first station (operation.js stepHeld), and so does the timetable.
// Times are seconds on the run's clock (run.clock); the HUD adds the time of day.
//
// Plain arithmetic, so node tests it (test/timetable.test.js).
import { ATC, STOP, TRAIN } from '../config.js';

/**
 * Scheduled arrival and departure of each station, in seconds on the run's clock, or null
 * from the first leg the data has no time for.
 * @param {{stations: object[], scheduledSeconds: Function, dwellSeconds: Function}} track
 * @returns {{name: string, arriveS: number | null, departS: number | null}[]}
 */
export function runTimetable(track) {
  const { stations } = track;
  const rows = [{ name: stations[0].name, arriveS: null, departS: 0 }];
  for (let i = 1; i < stations.length; i++) {
    const leg = track.scheduledSeconds(stations[i - 1], stations[i]);
    const departed = rows[i - 1].departS;
    const arriveS = leg == null || departed == null ? null : departed + leg;
    const departS = arriveS == null ? null : arriveS + track.dwellSeconds(stations[i]) + STOP.doorCloseS;
    rows.push({ name: stations[i].name, arriveS, departS });
  }
  return rows;
}

/**
 * How late the train is running, in seconds, negative when it runs early, or null when the
 * timetable has no time for it. Running: when it will reach the next stop at the speeds ahead of it, against when it
 * should (a train ahead of its time was still "2 MIN" away as it pulled in). Without a track, how late or early
 * it left the last station, plus any time over the leg's schedule. At a platform: when it will leave, against when it should.
 * @param {{phase: string, target: number, clock: number, legClock?: number, phaseTime?: number}} run
 * @param {ReturnType<typeof runTimetable>} table
 * @param {object} [track] from createTrack
 */
export function delaySeconds(run, table, track) {
  if (run.phase === 'finished') return null;
  if (run.held) return 0;
  const from = table[run.target - 1];
  if (!from || from.departS == null) return null;
  if (run.phase === 'running') {
    const to = table[run.target];
    if (!to || to.arriveS == null) return null;
    if (track) return run.clock + secondsToMark(run, track) - to.arriveS;
    const departedAt = run.clock - run.legClock;
    const legS = to.arriveS - from.departS;
    return departedAt - from.departS + Math.max(0, run.legClock - legS);
  }
  // Standing: the dwell left, then the doors take STOP.doorCloseS to close.
  const leavesAt = run.clock + (run.phaseTime ?? 0) + (run.phase === 'dwell' ? STOP.doorCloseS : 0);
  return leavesAt - from.departS;
}

/**
 * Put a run started out on the line (?s=) on the timetable's clock at that point: the last
 * station's departure plus the share of the leg already behind the train, so it starts neither
 * early nor late (an hour "early" otherwise, from a clock that began at the first station).
 * Changes run.clock and run.legClock in place; leaves a run it has no times for as it is.
 * @param {{phase: string, target: number, clock: number, legClock: number, train: {s: number}}} run
 * @param {ReturnType<typeof runTimetable>} table
 * @param {{stations: object[], stopPoint: Function}} track
 */
export function joinTimetable(run, table, track) {
  if (run.phase === 'finished') return;
  const from = table[run.target - 1];
  const to = table[run.target];
  if (from?.departS == null || to?.arriveS == null) return;
  const a = track.departurePoint(track.stations[run.target - 1]); // past a reversal, where the turned train stands
  const b = track.stopPoint(track.stations[run.target]);
  const share = Math.min(1, Math.max(0, (run.train.s - a) / (b - a || 1)));
  run.legClock = share * (to.arriveS - from.departS);
  run.clock = from.departS + run.legClock;
  run.leftAtS = from.departS;
  run.underwayS = run.legClock;
}

/**
 * The next stations, each with its scheduled arrival.
 * @param {{phase: string, target: number}} run
 * @param {ReturnType<typeof runTimetable>} table
 * @param {number} count how many
 */
export function stationsAhead(run, table, count) {
  if (run.phase === 'finished') return [];
  return table.slice(run.target, run.target + count).map((row) => ({ name: row.name, dueS: row.arriveS }));
}

/**
 * Seconds until the train stops, if it runs on at the speed commands ahead and brakes for the mark
 * at the programmed stop's rate. An estimate for the sign, to the few seconds a driver cares about:
 * each stretch at its command, plus the time lost getting up to speed and braking at the end.
 * @param {number} v m/s now
 * @param {number} distanceM to the mark
 * @param {number} command the speed command now, m/s
 * @param {{at: number, command: number}[]} changes the commands ahead, `at` metres from the train, in order
 */
export function secondsToStop(v, distanceM, command, changes = []) {
  if (distanceM <= 0) return 0;
  const brake = ATC.brakeRate;
  if (distanceM <= (v * v) / (2 * brake)) return (2 * distanceM) / Math.max(v, 0.1); // braking already: evenly down to a stand
  // Never faster than a train can reach between here and the mark.
  const peak = Math.sqrt((2 * distanceM * TRAIN.accelMax * brake + brake * v * v) / (TRAIN.accelMax + brake));
  const held = (c) => Math.max(1, Math.min(c - ATC.regulateBelow, peak));
  const inside = changes.filter((c) => c.at > 0 && c.at < distanceM);
  let seconds = 0;
  let from = 0;
  let speed = held(command);
  for (const change of [...inside, { at: distanceM, command }]) {
    seconds += (change.at - from) / speed;
    from = change.at;
    if (change.at < distanceM) speed = held(change.command);
  }
  const first = held(command);
  const gettingGoing = v < first ? (first - v) ** 2 / (2 * TRAIN.accelMax * first) : 0;
  return seconds + gettingGoing + speed / (2 * brake);
}

/** Seconds until the running train stands on the mark of the station it runs to (secondsToStop). */
export function secondsToMark(run, track) {
  const { s, v } = run.train;
  const toStop = track.stopPoint(track.stations[run.target]) - s;
  const changes = track.commandsAhead(s, Math.max(0, toStop)).map((c) => ({ at: c.s0 - s, command: c.command }));
  return secondsToStop(v, toStop, run.speedCommand, changes);
}

/**
 * A time of day, given as seconds since midnight (past 24 h for a service after midnight).
 * US units read it as a 12-hour clock ("3:04 pm"), metric as a 24-hour one ("15:04").
 * @param {number} seconds
 * @param {string} units 'imperial' or 'metric'
 */
export function formatTimeOfDay(seconds, units) {
  const s = Math.floor(seconds) % (24 * 3600);
  const hours = Math.floor(s / 3600);
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  if (units === 'metric') return `${String(hours).padStart(2, '0')}:${mm}`;
  return `${hours % 12 || 12}:${mm} ${hours < 12 ? 'am' : 'pm'}`;
}
