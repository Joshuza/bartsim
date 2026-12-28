// A trip: one line, a direction on it, and the station to start from; the run goes on to the
// end of the line, as a BART train does. The title screen picks it (ui/tripPicker.js)
// and game.js drives it. Each direction has its own centerline (ui/routes.js), whose
// stations run in the order the train meets them.
//
// Stations are named as the centerline names them ("24th Street / Mission"); the player
// sees BART's short names ("24th St Mission", ui/mapGeometry.js shortName). No DOM here, so
// node tests it (test/trip.test.js).
import { CAR } from '../config.js';
import { crowdAt } from '../peoplePlacement.js';
import { dwellSeconds, scheduledSeconds } from '../track.js';
import { shortName } from './mapGeometry.js';
import { runTimetable } from './timetable.js';
import { distanceIn } from './units.js';

const TRIP_STORAGE_KEY = 'bartsim.trip';

// The trip of a first visit, until a station is picked: the Red line north from Downtown Berkeley, four
// stops to Richmond, out of the subway onto the elevated line. From Glen Park it was 17 stops and 49 minutes, long
// for a first try.
export const DEFAULT_TRIP = { line: 'red', direction: 'north', from: 'Downtown Berkeley' };
// The test version for phones starts where the line holds the least: the subway from Embarcadero toward Millbrae.
export const PHONE_TRIP = { line: 'red', direction: 'south', from: 'Embarcadero' };
// A check that skips the title (?s=, ?play=) and names no trip runs the San Francisco subway north, as every check did
// before: its places along the line (?s=7300) lie on that trip.
export const CHECK_TRIP = { line: 'red', direction: 'north', from: 'Glen Park' };
export const DEFAULT_DIRECTION = 'north'; // the way the film rides, and every line's first direction

const SIDEWAYS = 0.3; // a neighbour drawn at least this far to one side, for each metre away, lies that way on the map

/**
 * Which way along the line an arrow key goes on the Play screen's first step: 1 toward its north end (Richmond),
 * -1 toward its south end (Millbrae), 0 for any other key. Up is north and down south, as the line runs on the map. Left
 * and right go to the neighbour drawn that way of the station shown; where the line runs straight up and down, with no
 * station shown yet, or with no map, left is south and right north.
 * @param {string} key
 * @param {number | null} at the station shown, as a place in the line from its south end
 * Pressed again, a key keeps on the way it last went, and stops (0) at the end of the line or where the line turns
 * clearly the other way, so it never goes back and forth between two stations (Glen Park and Balboa Park, Civic Center).
 * @param {(k: number) => [number, number] | null} placeAt where place k is drawn on the map (x to the right, y down), or null
 * @param {{ key: string, by: number } | null} [last] the arrow pressed before, and the way it went
 */
export function arrowStep(key, at, placeAt, last = null) {
  if (key === 'ArrowUp') return 1;
  if (key === 'ArrowDown') return -1;
  const side = { ArrowLeft: -1, ArrowRight: 1 }[key];
  if (!side) return 0;
  const here = at === null ? null : placeAt(at);
  if (!here) return side;
  const lean = (by) => {
    const there = placeAt(at + by);
    if (!there) return -Infinity;
    return (side * (there[0] - here[0])) / (Math.hypot(there[0] - here[0], there[1] - here[1]) || 1);
  };
  if (last?.key === key && last.by) return lean(last.by) >= -SIDEWAYS ? last.by : 0;
  const [north, south] = [lean(1), lean(-1)];
  if (Math.max(north, south) > SIDEWAYS) return north >= south ? 1 : -1;
  if (Math.min(north, south) < -SIDEWAYS) return north < south ? -1 : 1; // nothing lies that way: away from the one that lies the other way (Balboa Park)
  return side;
}

// The routes the title used to offer, kept so older links and the browser checks still work
// (?route=west-oakland). They all ran north; the end they stopped at is no longer kept.
const OLD_ROUTES = {
  'sf-balboa-embarcadero': { line: 'yellow' },
  'west-oakland': { line: 'yellow' },
  yellow: { line: 'yellow' },
  red: { line: 'red' },
};

const SECONDS_PER_MINUTE = 60;

/** Where a station is in the list, by its full or its short name; -1 when it is not there. */
export function stationIndex(stations, name) {
  if (!name) return -1;
  return stations.findIndex((st) => st.name === name || shortName(st.name) === name);
}

/** The stations in the order the train meets them. */
export const inLineOrder = (stations) => [...stations].sort((a, b) => a.s_center - b.s_center);

/**
 * A trip's first and last station as indices into the direction's stations: the start the
 * trip names, or the first station when the line does not have it, and always the end of
 * the line. The last station cannot be the first.
 * @param {{name: string, s_center: number}[]} stations in line order
 * @param {{from?: string | null}} trip
 * @returns {{from: number, to: number}}
 */
export function tripSpan(stations, { from } = {}) {
  const last = stations.length - 1;
  const i = stationIndex(stations, from);
  return { from: Math.min(i < 0 ? 0 : i, last - 1), to: last };
}

/**
 * What a trip is: its stations, how far it runs and its time in BART's timetable, stops included.
 * @param {{stations: object[], scheduled_run_times_s?: {from: string, to: string, seconds: number}[]}} data a centerline
 * @param {{from: number, to: number}} span
 * @returns {{name: string, stops: number, distanceM: number, scheduledS: number}}
 */
export function tripFacts(data, span) {
  const stations = inLineOrder(data.stations).slice(span.from, span.to + 1);
  // The results' own timetable, so both give one time for a trip, stops included.
  const table = runTimetable({ stations, dwellSeconds, scheduledSeconds: (from, to) => scheduledSeconds(data, from, to) ?? 0 });
  const scheduledS = table.at(-1).arriveS;
  return {
    name: `${shortName(stations[0].name)} to ${shortName(stations.at(-1).name)}`,
    stops: stations.length - 1, // the stations ahead: the one it starts at is not counted
    distanceM: tripDistanceM(stations),
    scheduledS,
  };
}

/**
 * Metres from the first station to the last. At a station where the train turns round (SFO,
 * chained by track.js chainCenterlines) the line folds back on itself at fold_s, so the next
 * leg starts from the station's place mirrored there, not from its arrival platform.
 * @param {{s_center: number, reverse?: {fold_s: number}}[]} stations in line order
 */
export function tripDistanceM(stations) {
  return stations.slice(1).reduce((sum, st, k) => {
    const before = stations[k];
    const leaving = before.reverse ? 2 * before.reverse.fold_s - before.s_center : before.s_center;
    return sum + st.s_center - leaving;
  }, 0);
}

/** The station's code on BART's map ("R10" for Ashby), from its platform's id in the timetable. */
export const stationCode = (station) => station.gtfs_stop_id.split('-')[0];

/**
 * The ways a train can leave a station: none toward the end of the line it stands at.
 * @param {{id: string, data: object}[]} directions each with its centerline
 * @param {string} name the station
 * @returns {{direction: object, stations: object[], span: {from: number, to: number}, facts: ReturnType<typeof tripFacts>}[]}
 */
export function waysFrom(directions, name) {
  return directions.flatMap((direction) => {
    const stations = inLineOrder(direction.data.stations);
    const from = stationIndex(stations, name);
    if (from < 0 || from === stations.length - 1) return [];
    const span = { from, to: stations.length - 1 };
    return [{ direction, stations, span, facts: tripFacts(direction.data, span) }];
  });
}

// The Play screen asks one thing at a time, in this order.
const TRIP_STEPS = ['start', 'way', 'train', 'time'];

/**
 * The Play screen after something the player does. A pick goes on to the next step, and Back keeps what was picked.
 * From an end of the line there is one way, so that step is passed over in both directions, as the train is while there
 * is only one to drive. The last trip still asks its train, the one of last time picked already.
 * @param {{name: string}[]} stops the line from its south end to its north end
 * @param {{id: string, data: object}[]} directions each with its centerline
 * @param {{step: string, from: number | null, way: string | null}} now the step shown, the start as a place in stops, and the direction
 * @param {{start?: number, way?: string, train?: true, back?: true}} act a start picked, a way, or both (the last trip); the train confirmed;
 *   or one step back
 * @param {boolean} [missing] a direction has not come, or failed: its way is still asked, except where it would end
 * @param {boolean} [asksTrain] there is more than one train to choose from
 * @returns {{step: string, from: number | null, way: string | null} | null} null: back from the first one
 */
export function nextStep(stops, directions, now, act, missing = false, asksTrain = false) {
  const afterWay = asksTrain ? 'train' : 'time';
  const onlyWay = (from) => {
    const ways = waysFrom(directions, stops[from].name);
    return ways.length === 1 && (!missing || ways[0].span.from === 0) ? ways[0].direction.id : null;
  };
  if (act.start !== undefined) {
    const only = onlyWay(act.start);
    const kept = act.start === now.from ? now.way : null; // another start asks the way afresh
    return { step: act.way || only ? afterWay : 'way', from: act.start, way: only ?? act.way ?? kept };
  }
  if (act.way) return { ...now, step: now.step === 'time' ? 'time' : afterWay, way: act.way };
  if (act.train) return { ...now, step: 'time' };
  const earlier = TRIP_STEPS.slice(0, TRIP_STEPS.indexOf(now.step)).filter((step) => (step !== 'way' || !onlyWay(now.from)) && (step !== 'train' || asksTrain));
  if (!earlier.length) return null;
  const step = earlier.at(-1); // and the screen as it was before that step was answered
  if (step === 'train') return { ...now, step };
  return step === 'start' ? { step, from: null, way: null } : { ...now, step, way: null };
}

/**
 * What a click on a station of the map does, for nextStep: it picks the start, and after that the way that goes past it, by
 * the side of the start it lies on in the line's order.
 * @param {number} at the station clicked, as a place in stops
 * @returns {{start: number} | {way: string} | null} null where it does nothing: the start itself, and the way already taken
 */
export function clickOnStation(stops, directions, now, at) {
  if (now.step === 'start') return { start: at };
  const ahead = ({ stations }) => Math.sign(stationIndex(stops, stations.at(-1).name) - now.from) === Math.sign(at - now.from);
  const way = waysFrom(directions, stops[now.from].name).find(ahead)?.direction.id;
  return way && !(now.step !== 'way' && way === now.way) ? { way } : null;
}

/**
 * How many people wait for the train at each time of day.
 * The same count fills the platforms (peoplePlacement.js crowdAt).
 * @param {object | undefined} entries the station's hours in ridership.json
 * @param {string} direction 'north' or 'south'
 * @param {string[]} times such as '17:30'
 */
export function crowdAtTimes(entries, direction, times) {
  if (!entries) return times.map(() => 0);
  return times.map((time) => {
    const [hours, minutes] = time.split(':').map(Number);
    return crowdAt(entries, hours + minutes / 60)[direction === 'north' ? 'near' : 'far'];
  });
}

const minutesOf = (facts) => Math.max(1, Math.round(facts.scheduledS / SECONDS_PER_MINUTE));

/** "4 stops": those after the start, as a railway counts them. The line itself has "24 stations", start and end included. */
const stopsWords = ({ stops }) => `${stops} stop${stops === 1 ? '' : 's'}`;
/** The facts in one line: "4 stops · 4.2 mi · 8 min". */
export const tripFactsWords = (facts, units) => `${stopsWords(facts)} · ${distanceIn(units, facts.distanceM)} · ${minutesOf(facts)} min`;

/** What tells the two ways apart when one is picked: "4 stops · 8 min". */
export const wayFactsWords = (facts) => `${stopsWords(facts)} · ${minutesOf(facts)} min`;

/** The centerline with only the trip's stations, so the run, the HUD and the results cover just those. */
export function withTripStations(data, span) {
  return { ...data, stations: inLineOrder(data.stations).slice(span.from, span.to + 1) };
}

/**
 * The trip a URL asks for: ?line=red&direction=south&from=Ashby, or one of the old routes
 * (?route=west-oakland). Null when it asks for none. An old link's ?to= is ignored: every
 * trip now runs to the end of the line.
 * @param {URLSearchParams} params
 * @returns {{line: string, direction: string, from: string | null} | null}
 */
export function tripFromUrl(params) {
  const old = OLD_ROUTES[params.get('route')];
  const line = params.get('line') ?? old?.line;
  if (!line) return null;
  return { line, direction: params.get('direction') ?? DEFAULT_DIRECTION, from: params.get('from') ?? null };
}

/**
 * The URL query that drives a trip straight away, for Restart and Drive again. It asks for the opening move too
 * (opening=1), so a restart, and a reload of the page it leads to, start the ride with the move as Drive does.
 * @param {{line: string, direction: string, from: string, train?: string, cars?: number}} trip
 * @param {string} [search] the page's query now: what is not about the trip is kept (?web=0, or what a shared link adds)
 */
export function tripQuery({ line, direction, from, train, cars }, search = '') {
  const params = new URLSearchParams(search);
  for (const old of ['route', 'to']) params.delete(old);
  for (const [key, value] of Object.entries({ play: '1', opening: '1', line, direction, from })) params.set(key, value);
  if (train) params.set('train', train); // the one driven, whichever the address named before
  if (cars) params.set('cars', cars);
  return params.toString();
}

/** tripQuery with the train that is running, not the one picked since in another tab. */
export const restartQuery = (trip, search) => tripQuery({ ...trip, train: CAR.kind, cars: CAR.count }, search);

/** The trip saved from the last visit, or null. One saved before directions runs north. */
export function loadTrip(storage) {
  try {
    const saved = JSON.parse(storage?.getItem(TRIP_STORAGE_KEY) ?? 'null');
    if (typeof saved?.line !== 'string') return null;
    return { line: saved.line, direction: typeof saved.direction === 'string' ? saved.direction : DEFAULT_DIRECTION, from: typeof saved.from === 'string' ? saved.from : null };
  } catch {
    return null; // storage refused, or a value from an older version
  }
}

/** What the main menu's sign for the last trip says, or null when there is none or its line or direction is no longer offered. */
export function lastTripSign(trip, lines) {
  const line = lines.find((l) => l.id === trip?.line);
  const direction = line?.directions.find((d) => d.id === trip.direction);
  return direction && trip.from ? { from: shortName(trip.from), toward: direction.toward, colour: line.lineColour } : null;
}

export function saveTrip(storage, trip) {
  try {
    storage?.setItem(TRIP_STORAGE_KEY, JSON.stringify(trip));
  } catch {
    // private browsing or a full store: the pick is simply not remembered
  }
}
