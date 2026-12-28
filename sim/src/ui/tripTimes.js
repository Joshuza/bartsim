// Which of the Play screen's times of day a train of the player's line really leaves the start station at, and when
// The run itself starts at BART's departure nearest the chosen time, or at the chosen time as an extra outside
// the line's hours (otherTrainsSchedule.js ownStart), and the screen gives the departure the trip will have.
// No DOM here, so node tests it (test-models/tripTimes.test.js).
import { ownDeparture, ownStart, parseTimeOfDay, TIMETABLE_NEAR_S } from '../otherTrainsSchedule.js';
import { dwellSeconds, scheduledSeconds } from '../track.js';

const DAY_S = 24 * 3600;

/**
 * @param {object | undefined} timetable BART's, the way the player goes (config.js OTHER_TRAINS); without it every time is offered
 * @param {object} data the direction's centerline
 * @param {{name: string}[]} stations the trip's, from its start on
 * @param {string} line "Red"
 * @param {string[]} times such as '17:30'
 * @returns {{departures: number[], running: boolean[], firstS: number | null, lastS: number | null}} for each time the
 *   trip's departure, in seconds after midnight, and whether BART's timetable has a train then; and the day's first and
 *   last. Where the timetable has none of the line's trains (it stops at SFO southbound) the run leaves at the chosen time
 */
export function startTimes(timetable, data, stations, line, times) {
  const wanted = times.map(parseTimeOfDay);
  const track = { stations, dwellSeconds, scheduledSeconds: (from, to) => scheduledSeconds(data, from, to) };
  const nearest = (s) => (timetable ? ownDeparture(timetable, track, s, line) : null);
  const firstS = nearest(0);
  if (firstS === null) return { departures: wanted, running: times.map(() => true), firstS, lastS: null };
  const running = wanted.map((s) => Math.abs(nearest(s) - s) <= TIMETABLE_NEAR_S);
  const departures = wanted.map((s) => ownStart(timetable, track, s, line));
  return { departures, running, firstS, lastS: nearest(2 * DAY_S) };
}
