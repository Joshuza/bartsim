// The end-of-run results screen: a log of the ride. The trip and who drove, its distance and
// stops, the run time, then each station's arrival and where the train stopped. Nothing is
// scored or tallied, or measured against the timetable.
//
// driverOf, stopWords, endWords and runFigures are plain functions, so node tests them
// (test/ui.test.js); showResults fills in the #results screen in index.html.
import { shortName } from './mapGeometry.js';
import { clock, distanceIn, preciseDistanceIn } from './units.js';

const STOP_WORDS = { ran_through: 'Ran through' };

// Who drove: the train made every stop itself, and worked the doors too or left them to the
// player (the HUD's Semi mode), or the player drove some of it.
const DRIVERS = { auto: 'Driven by the train', semi: 'Driven by the train. You closed the doors.', player: 'Driven by you' };

/**
 * Who drove the run, in words.
 * @param {{mode?: string, drove?: boolean, closedDoors?: boolean}[]} results
 */
export function driverOf(results) {
  const allAutomatic = results.length > 0 && results.every((r) => r.mode === 'auto' && !r.drove);
  const playerDoors = results.some((r) => r.closedDoors);
  if (!allAutomatic) return DRIVERS.player;
  return playerDoors ? DRIVERS.semi : DRIVERS.auto;
}

/** Where the train stopped, in words: "On the mark", "0.8 m short", "1.2 ft past", "Overshot by 37.7 m", "Doors not opened". */
export function stopWords(result, units) {
  if (result.status === 'overshot') return `Overshot by ${preciseDistanceIn(units, result.errorM)}`; // as the cab said it
  if (result.leftShut) return 'Doors not opened';
  if (result.status !== 'ok') return STOP_WORDS[result.status] ?? result.status;
  if (Math.abs(result.errorM) < 0.05) return 'On the mark';
  return `${preciseDistanceIn(units, result.errorM)} ${result.errorM < 0 ? 'short' : 'past'}`;
}

/** How the trip ended: "Arrived at Richmond", or "Trip over" when the train did not stop there. */
export function endWords(results) {
  const last = results.at(-1);
  return last?.status === 'ok' ? `Arrived at ${shortName(last.station)}` : 'Trip over';
}

/** Whether the results may show: the trip is over, the train stands, and there is a ride to log (a ?s= start past every stop has none). */
export const rideOver = (run) => run.phase === 'finished' && run.train.v === 0 && run.results.length > 0;

/** How many stations the train stopped at with its doors open: not those it ran through or overshot. */
export const stopsMade = (results) => results.filter(({ status }) => status === 'ok').length;

/**
 * The ride in two figures for the top of the results screen, each with a label and a line
 * under it: the distance and stations, and the run time. Nothing measures it against the timetable.
 * @param {number} stops how many stops the run made
 * @param {number} runS the whole run's time
 * @param {{distanceM: number}} ride the trip's length
 * @param {string} units 'imperial' or 'metric'
 * @returns {{label: string, value: string, detail: string}[]}
 */
export function runFigures(stops, runS, ride, units) {
  return [
    { label: 'Distance', value: distanceIn(units, ride.distanceM), detail: `${stops} stop${stops === 1 ? '' : 's'}` }, // as the trip says it before the run
    { label: 'Trip time', value: clock(runS), detail: 'from the first station to the last' },
  ];
}

const cell = (text, className = '') => Object.assign(document.createElement('td'), { textContent: text, className });
const span = (text, className = '') => Object.assign(document.createElement('span'), { textContent: text, className });

/** The figures in a definition list: label, value, and the line under it. */
function showFigures(figures) {
  const list = document.getElementById('results-figures');
  list.replaceChildren(
    ...figures.map(({ label, value, detail }) => {
      const item = document.createElement('div');
      item.append(Object.assign(document.createElement('dt'), { textContent: label, className: 'caption' }));
      item.append(Object.assign(document.createElement('dd'), { textContent: value }));
      item.append(Object.assign(document.createElement('dd'), { textContent: detail, className: 'detail' }));
      return item;
    }),
  );
}

/**
 * Fill in and show the results screen.
 * @param {object} run from createRun, finished
 * @param {string} units 'imperial' or 'metric'
 * @param {{name: string, distanceM: number}} ride the trip: its name ("Balboa Park to West Oakland") and length
 */
export function showResults(run, units, ride) {
  const driver = driverOf(run.results);
  const rows = document.getElementById('results-rows');
  rows.replaceChildren();
  for (const result of run.results) {
    const stopped = cell('', 'stopped');
    stopped.append(span(stopWords(result, units)));
    // Which stops the train made itself, when the player drove the rest.
    if (driver === DRIVERS.player && result.mode === 'auto') stopped.append(span('automatic', 'mode'));
    const row = document.createElement('tr');
    row.append(
      cell(shortName(result.station), 'station'), // as the HUD and the route map name it
      cell(result.arrivedS == null ? '' : clock(result.arrivedS), 'time'),
      stopped,
    );
    rows.append(row);
  }
  document.getElementById('results-label').textContent = endWords(run.results);
  document.getElementById('results-trip').textContent = ride.name;
  document.getElementById('results-driver').textContent = driver;
  showFigures(runFigures(stopsMade(run.results), run.endedS ?? run.clock, ride, units)); // the clock runs on after the last stop
}
