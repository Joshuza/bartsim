// Picking a trip on the Play screen in three steps: the station to start from, then which way, then the
// time of day with Drive. BART's map fills the screen and a panel beside it asks one thing at a time, with
// the station or trip it is about. Back goes one step back and leaves the screen as it was before that step.
// What leads where is in ui/trip.js (nextStep); this file keeps index.html's #trip in step.
//
// The start and the way are picked on the map (ui/playMap.js) or in the panel. With the keys or a gamepad, left and
// right go along the line, and the ways are buttons. No station is picked when the screen opens. In the first
// step the station under the pointer or reached with the arrows fills the panel: its picture, street, lines and the
// ends of the line from it. A finger has no pointer to rest, so its first tap shows a station and a second, or
// "Start here", takes it. "Drive again" on the main menu opens this screen with the last trip picked, at its train (again).
// Both directions' centerlines are fetched once, the wanted one's first (ui/lineDirections.js). The stations show as soon
// as one is in; the other's way says that it is loading, or offers to try again.
import { assetUrl } from '../assetUrl.js';
import { OTHER_TRAINS } from '../config.js';
import { TRAINS_READY } from '../trains.js';
import { createDirections, fetchJson } from './lineDirections.js';
import { shortName as feedName } from './mapGeometry.js';
import { LIVE_LATE, LIVE_WAIT_MS, liveHint, liveNow, liveStationFor } from '../weather.js';
import { createPlayMap } from './playMap.js';
import { REEL_VERSION } from './reel.js';
import { LINES } from './routes.js';
import { PLATFORM_KINDS, STATION_FACTS } from './stationFacts.js';
import { createStationPicture } from './stationPicture.js';
import { STATION_STREETS } from './stationStreets.js';
import { formatTimeOfDay } from './timetable.js';
import { startTimes } from './tripTimes.js';
import { playMoveClick } from './uiSound.js';
import { arrowStep, clickOnStation, crowdAtTimes, DEFAULT_DIRECTION, inLineOrder, nextStep, saveTrip, stationCode, stationIndex, tripFacts, tripFactsWords, tripSpan, wayFactsWords, waysFrom } from './trip.js';

const $ = (id) => document.getElementById(id);
const REST_MS = 120; // a pointer that only crosses a station does not bring up its picture
const RIDERSHIP_URL = '/people/ridership.json'; // how many people wait at each station, hour by hour (people.js)
const LINE_PICTURE = `/ui/reel_poster.jpg?v=${REEL_VERSION}`; // before a station is shown: the film's frame (menus.js REEL_POSTER)
const LINE_ORDER = ['red', 'yellow', 'orange', 'green', 'blue']; // as BART's own map lists them
const QUESTIONS = { start: 'Start station', way: 'Direction', train: 'Train', time: 'Departure time' };
const ASKS_TRAIN = TRAINS_READY.length > 1;

/** A definition list's rows, from [term, description] pairs. */
function fillRows(list, rows) {
  list.replaceChildren(...rows.flatMap(([term, description]) => [
    Object.assign(document.createElement('dt'), { textContent: term }),
    Object.assign(document.createElement('dd'), { textContent: description }),
  ]));
}

/**
 * @param {{initial: {line: string, direction?: string, from: string | null}, last?: {direction: string, from: string | null} | null, storage: Storage | null, units: () => string, after?: Promise<void>, picked?: boolean}} options
 *   initial: the trip to drive if none is picked (from the URL, the last visit, or the default)
 *   last: the trip of the last visit, offered as "Last trip"
 *   after: nothing is fetched before this, so the menu's own files come first
 *   picked: the trip is picked already, as from a URL that names one
 */
export function createTripPicker({ initial, last = null, storage, units, after = Promise.resolve(), picked = false }) {
  const line = LINES.find((l) => l.id === initial.line) ?? LINES[0];
  const wantedDirection = initial.direction ?? DEFAULT_DIRECTION;
  const lines = createDirections(line.directions, wantedDirection);
  let toPick = picked; // the URL's trip, once its direction is in
  let directions = []; // those that loaded, each with its centerline
  let stops = []; // the line's stations from its south end to its north end: {name, code}
  // One form of each name on this screen: the map's, which is BART's ("16th St Mission"), in the panel too.
  const shortName = (name) => map.nameOf(stops.find((stop) => stop.name === name)?.code) ?? feedName(name);
  let trip = null; // the last trip picked in full: {direction, stations, span}
  let now = { step: 'start', from: null, way: null }; // the step shown, the start as a place in stops, and the direction (ui/trip.js nextStep)
  let shown = null; // the station the first step names: the start, the one the arrows have reached, or the one tapped
  let lastStart = null; // the start before Back took it away: the arrows go on from there
  let pointed = null; // the one under the pointer on the map, if any: once the pointer rests there it is the one shown
  let restTimer = 0;
  let pointedWay = null; // the direction in focus, if any
  let waitingWay = null; // a way chosen while it still loads: taken once it comes, unless another press comes first
  let ridership = null;
  const timetables = {}; // BART's timetable each way, once it is in: when the line's trains leave the start
  let ready = Promise.resolve();

  const picture = createStationPicture($('trip-picture'));
  $('trip-picture').style.setProperty('--rest', `url("${assetUrl(LINE_PICTURE)}")`);
  const map = createPlayMap($('play-map'), { panel: $('trip'), key: $('trip-lines'), note: $('play-note') }, {
    line: line.id,
    onPoint: (code) => {
      pointed = code === null ? null : placeOf(code);
      meanWay(pointed === null ? null : clickOnStation(stops, directions, now, pointed)?.way);
      if (now.step !== 'start') return render(); // it only lights up on the map
      clearTimeout(restTimer);
      restTimer = setTimeout(() => {
        if (pointed !== null) shown = pointed; // what the panel names is what Enter takes and a screen reader says
        render();
      }, REST_MS);
      render();
    },
    onPick: (code, pointer) => {
      const at = placeOf(code);
      // A finger's first tap on a station shows it, as a resting pointer does; the second takes it.
      if (now.step === 'start' && pointer !== 'mouse' && at !== shown) return stepTo(at);
      act(clickOnStation(stops, directions, now, at));
    },
  });
  $('trip').style.setProperty('--line', line.lineColour);

  const placeOf = (code) => stops.findIndex((st) => st.code === code);
  const placeOfName = (name) => stationIndex(stops, name);

  /** Do one of nextStep's acts and show where it leads, with the focus on the answer there. False where it leads nowhere. */
  function act(what) {
    waitingWay = null; // the last press wins
    const next = what && stops.length ? nextStep(stops, directions, now, what, directions.length < line.directions.length, ASKS_TRAIN) : null;
    if (!next) return false;
    toPick = false;
    if (now.from !== null) lastStart = now.from;
    now = next;
    shown = now.from;
    clearTimeout(restTimer);
    pointed = pointedWay = null;
    if (now.step === 'time') keepTrip();
    render();
    answerControl().focus({ preventScroll: true }); // for Enter or a gamepad's A
    return true;
  }
  // With a mouse or a finger the focus is not drawn (play.css): one of the ways would look chosen. A finger is told to
  // tap, and gets "Start here".
  for (const type of ['pointerdown', 'keydown']) {
    window.addEventListener(type, (event) => {
      $('trip').classList.toggle('by-pointer', type === 'pointerdown');
      if (type === 'pointerdown') $('trip').classList.toggle('by-touch', event.pointerType !== 'mouse');
      if (!$('play').hidden) render(); // while driving nobody sees it, and each key would draw the map
    }, true);
  }
  /**
   * On Direction the mouse moves the focus, as the keys do (menus.js for the buttons, here for the map): the way drawn as
   * meant is always the one Enter takes, and never two at once. With none under the mouse the question has it.
   */
  function meanWay(id) {
    if (now.step !== 'way') return; // a way just clicked is put away under the mouse: the focus is on Continue by then
    if (id) $('trip-ways').querySelector(`[value="${id}"]`).focus({ preventScroll: true });
    else if (byPointer()) $('trip-question').focus({ preventScroll: true });
  }
  const byPointer = () => $('trip').classList.contains('by-pointer') && document.documentElement.dataset.input !== 'pad';

  function render() {
    if (!stops.length) return;
    const ways = now.from === null ? [] : waysFrom(directions, stops[now.from].name);
    const wayOf = (id) => ways.find(({ direction }) => direction.id === id);
    const taken = wayOf(now.way);
    if ($('trip').dataset.asks !== now.step) ask(now.step);

    const choosing = now.step !== 'start';
    const turned = choosing && pointed !== null && wayOf(clickOnStation(stops, directions, now, pointed)?.way); // the way a click would take
    const meant = now.step === 'way' && (wayOf(pointedWay) || turned);
    renderStation(choosing ? now.from : shown);
    renderWays(ways, taken, meant);
    openOnAnswer();
    const lit = choosing && (meant || taken);
    map.show({
      here: choosing ? now.from : null,
      near: choosing ? (meant ? endOf(meant) : null) : (pointed ?? shown), // on Direction, the end of the way meant
      clickable: pointed !== null && (!choosing || Boolean(turned)),
      lit: lit ? { from: now.from, to: endOf(lit) } : null,
      ends: now.step === 'way' ? ways.map(endOf) : [],
      focus: choosing ? now.from : (shown ?? lastStart ?? lastPlace()),
    });
    if (taken) renderTrip(taken);
    if (now.step === 'time') renderLive(liveStationFor(stops[now.from].name));
  }

  let liveAt = null; // the weather station the line under the weather speaks for
  let liveAsk = 0; // counts the stations asked for, so a wait for an earlier one does not speak for this one
  let liveIn = false; // whether its report is in
  /**
   * Under the weather, whatever is picked: what Live is right now at the airport nearer the start.
   * A slow report says Clear for now after LIVE_WAIT_MS and is shown when it comes.
   */
  function renderLive(station) {
    const show = (live) => ($('trip-weather-hint').textContent = liveHint(live, units()));
    if (station !== liveAt) {
      show(undefined);
      liveAt = station;
      liveIn = false;
      const ask = ++liveAsk;
      setTimeout(() => ask === liveAsk && !liveIn && show(LIVE_LATE), LIVE_WAIT_MS);
    }
    liveNow(station).then((live) => {
      if (station !== liveAt) return;
      liveIn = true;
      show(live);
    });
  }

  /** Where a way ends, as a place in stops. */
  const endOf = ({ stations, span }) => placeOfName(stations[span.to].name);
  /** The last trip's start, where the map on a phone first looks. */
  const lastPlace = () => (last?.from ? Math.max(0, placeOfName(last.from)) : null);

  /** The station the panel is about, with its picture; with none, the line. Once chosen it stays while ways are pointed at. */
  function renderStation(station) {
    const name = (place) => (place === null ? 'No station yet' : shortName(stops[place].name));
    $('trip').dataset.station = station === null ? 'none' : 'some';
    $('trip-from').textContent = station === null ? `${line.directions[0].service.line} Line` : shortName(stops[station].name);
    $('trip-from').setAttribute('aria-valuemax', String(stops.length));
    $('trip-from').setAttribute('aria-valuenow', String(shown === null ? 0 : shown + 1));
    $('trip-from').setAttribute('aria-valuetext', name(shown));
    $('trip-card').inert = now.step !== 'start';
    if (station === null) {
      $('trip-street').textContent = `${stops.length} stations from ${shortName(stops.at(-1).name)} to ${shortName(stops[0].name)}`;
    } else {
      $('trip-street').textContent = STATION_STREETS[stops[station].code] ?? '';
      picture.show(stops[station].code, [station - 1, station + 1].map((k) => stops[k]?.code).filter(Boolean));
    }
    renderAbout(now.step === 'start' ? station : null);
    // A finger, or a mouse with no map to click, takes the station named with this.
    $('trip-take').hidden = !(now.step === 'start' && station !== null && ($('trip').classList.contains('by-touch') || $('trip').dataset.map === 'failed'));
    if (station !== null) $('trip-take').textContent = `Start at ${shortName(stops[station].name)}`;
    for (const button of $('play-map-list').children) button.firstChild.setAttribute('aria-pressed', String(Number(button.firstChild.value) === station));
  }

  /** What the first step tells of a station: its lines, platform and year, and how far each end of the line is. */
  function renderAbout(at) {
    $('trip-about').hidden = at === null;
    $('trip-ends').hidden = at === null;
    if (at === null) return;
    const { code, name } = stops[at];
    const lines = map.linesAt(code).sort((a, b) => LINE_ORDER.indexOf(a) - LINE_ORDER.indexOf(b));
    $('trip-about-lines').replaceChildren(...lines.map((id) => {
      const chip = Object.assign(document.createElement('span'), { textContent: id[0].toUpperCase() + id.slice(1) });
      const swatch = document.createElement('i');
      swatch.style.background = `var(--line-${id})`;
      chip.prepend(swatch);
      return chip;
    }));
    const facts = STATION_FACTS[code];
    for (const element of document.querySelectorAll('#trip-about .trip-platform')) element.hidden = !facts?.platform;
    $('trip-about-platform').textContent = facts?.platform ? PLATFORM_KINDS[facts.platform] : '';
    $('trip-about-opened').textContent = facts ? String(facts.opened) : '';
    const ways = waysFrom(directions, name);
    $('trip-ends').hidden = !ways.length;
    fillRows($('trip-ends-list'), ways.map((way) => [shortName(way.stations[way.span.to].name), wayFactsWords(way.facts)]));
  }

  /** The last trip, if it can still be driven. */
  const lastWay = () => last && waysFrom(directions, last.from).find(({ direction }) => direction.id === last.direction);

  /** Show a step, and put the others away. */
  function ask(step) {
    $('trip').dataset.asks = step;
    $('trip-question').textContent = QUESTIONS[step];
    for (const element of document.querySelectorAll('.trip-step')) element.inert = element.dataset.step !== step;
  }

  /** The control that answers the step shown. At the end that is Drive, so Enter or a gamepad's A goes all the way through; up from it are the times. */
  function answerControl() {
    if ($('trip').dataset.state === 'failed') return $('trip-retry');
    // With no way chosen yet, a click leads to the question: Enter would take a way that nobody can see is in focus.
    const firstWay = () => (byPointer() ? $('trip-question') : $('trip-ways').querySelector('button:not([hidden], :disabled, [aria-disabled="true"])') ?? $('trip-question'));
    const way = () => $('trip-ways').querySelector('[aria-pressed="true"]:not([hidden])') ?? firstWay();
    return { start: () => $('trip-from'), way, train: () => $('trip-train-next'), time: () => $('drive-button') }[now.step]();
  }

  /** The screen opens on that control (menus.js). */
  function openOnAnswer() {
    for (const element of $('trip').querySelectorAll('[autofocus]')) element.autofocus = false;
    answerControl().autofocus = true;
  }

  /** Say plainly what did not come, with Try again in place of the step, which loads the line and its map anew. */
  function failed(what, error) {
    console.error(`${what} did not load`, error);
    $('trip-failed-text').textContent = `${what} did not load. Check the connection.`;
    $('trip').dataset.state = 'failed';
    openOnAnswer();
    focusIfOpen();
  }

  /** The stations came in, or did not, with the screen open already: its focus had nowhere to go until now. */
  function focusIfOpen() {
    if (!$('play').hidden && document.activeElement === document.body) answerControl().focus({ preventScroll: true });
  }

  /** The ways from here, the north end of the line first. */
  function renderWays(ways, taken, meant) {
    for (const button of $('trip-ways').children) {
      const here = ways.find(({ direction }) => direction.id === button.value);
      // One that is not in yet, except from the station where it would end.
      const missing = !here && ways[0]?.span.from > 0 && !directions.some(({ id }) => id === button.value);
      button.hidden = !here && !missing;
      // Still loading, it can be chosen all the same: disabled, the keys passed it by and Enter took the other way
      const loading = missing && !lines.failed(button.value);
      button.setAttribute('aria-disabled', String(loading));
      button.setAttribute('aria-pressed', String((Boolean(here) && here === taken) || (loading && waitingWay === button.value)));
      button.classList.toggle('near', Boolean(here) && here === meant);
      if (missing) {
        button.querySelector('span').textContent = loading ? 'Loading' : 'Did not load. Try again';
        button.removeAttribute('aria-label');
      }
      if (!here) continue;
      const facts = wayFactsWords(here.facts);
      button.querySelector('span').textContent = facts;
      button.setAttribute('aria-label', `Toward ${here.direction.service.destination}, ${facts}`);
    }
  }

  /** The trip in words, and the time of day with the people it puts on the platform. */
  function renderTrip({ direction, facts, stations, span }) {
    $('trip').dataset.trip = facts.name; // for the checks: the name the results give it
    $('trip-time-way').textContent = shortName(stations[span.to].name);
    $('trip-facts').textContent = wayFactsWords(facts);
    const times = [...document.querySelectorAll('#trip-times input')];
    const { departures } = startTimes(timetables[direction.id], direction.data, stations.slice(span.from), direction.service.line, times.map((radio) => radio.value));
    const chosen = times.findIndex((radio) => radio.checked);
    const clock = (seconds) => formatTimeOfDay(seconds, units());
    $('trip-departure').textContent = clock(departures[chosen]);
    // Every time can be picked: outside the line's hours the trip runs as an extra, and nothing here says so.
    $('trip-times').style.setProperty('--at', String(chosen)); // where the mark stands on the sky (play.css)
    const [waiting] = crowdAtTimes(ridership?.stations[stops[now.from].name], direction.id, chosen < 0 ? [] : [times[chosen].value]);
    $('trip-waiting').textContent = ridership && chosen >= 0 ? waitingWords(waiting) : '';
  }

  function waitingWords(people) {
    const count = Math.round(people);
    // An estimate from BART's counts, not word of a real platform.
    if (count === 0) return 'Few or no passengers expected';
    return count === 1 ? 'Estimated crowd at the start: about 1 person' : `Estimated crowd at the start: about ${count} people`;
  }

  /** Keep the trip once it is picked in full: Drive drives it, and the next visit offers it. */
  function keepTrip() {
    trip = waysFrom(directions, stops[now.from].name).find(({ direction }) => direction.id === now.way);
    saveTrip(storage, tripOf(trip));
  }

  const tripOf = ({ direction, stations, span }) => ({ line: line.id, direction: direction.id, from: stations[span.from].name });

  /** One station along the line, from the one shown or the start Back took away. With neither, the first step is onto the end it comes from. */
  const step = (by) => {
    const from = shown ?? lastStart;
    stepTo(from === null ? (by > 0 ? 0 : stops.length - 1) : from + by);
  };

  /** Show the station at a place in the line, or the nearest end of it. */
  function stepTo(at) {
    clearTimeout(restTimer);
    pointed = null; // a pointer left lying on the map gives way to the keys
    shown = Math.max(0, Math.min(stops.length - 1, at));
    render();
  }

  /** Fetch the line and set up its first trip. That one is not saved, so a check's URL never replaces the player's own pick. */
  function load() {
    if (!directions.length) $('trip').dataset.state = 'loading';
    ready = after.then(() => lines.load(offer));
    ready.catch((error) => directions.length || failed('The stations', error)); // the other direction may still come (offer)
    if (directions.length) after.then(render); // the way tried again says that it loads
  }

  /** A direction came in, or failed: offer what there is. */
  function offer() {
    const before = stops;
    directions = lines.loaded();
    if (!directions.length) return;
    // The trip asked for, never the other way in its place: Restart and Last trip start it without another question.
    const wanted = directions.find((d) => d.id === wantedDirection) ?? (line.directions.some((d) => d.id === wantedDirection) ? null : directions[0]);
    if (!trip && wanted) {
      const stations = inLineOrder(wanted.data.stations);
      trip = { direction: wanted, stations, span: tripSpan(stations, initial) };
    }
    const north = directions.find((d) => d.id === DEFAULT_DIRECTION);
    const stations = inLineOrder((north ?? directions[0]).data.stations)
      .filter((st) => waysFrom(directions, st.name).length) // with one direction missing, its last stop has no way to go
      .map((st) => ({ name: st.name, code: stationCode(st) }));
    stops = north ? stations : stations.reverse();
    const moved = (at) => (at === null ? null : placeOf(before[at]?.code)); // the second direction can add a stop at the line's south end
    [shown, lastStart, pointed] = [shown, lastStart, pointed].map(moved);
    now = { ...now, from: moved(now.from) };
    if (toPick && trip) {
      toPick = false;
      shown = Math.max(0, placeOfName(trip.stations[trip.span.from].name));
      now = { step: 'time', from: shown, way: trip.direction.id };
    }
    const again = lastWay();
    $('trip-again-box').hidden = !again;
    if (again) {
      $('trip-again-name').textContent = shortName(last.from);
      $('trip-again-way').textContent = again.direction.toward;
      $('trip-again').dataset.trip = again.facts.name; // for the checks: the name the results give it
    }
    $('trip').dataset.state = 'ready';
    render();
    focusIfOpen();
    if (waitingWay && now.step === 'way' && directions.some(({ id }) => id === waitingWay)) act({ way: waitingWay });
    if (stops.length !== before.length) loadMap();
    loadTimes();
  }

  let timesAsked = false;
  /** BART's timetable and the numbers waiting, once a page: the time step fills in as they come. */
  async function loadTimes() {
    if (timesAsked) return;
    timesAsked = true;
    for (const { id } of line.directions) { // the player's own way's timetable is the one for the trains the other way's player meets
      const { timetableUrl } = OTHER_TRAINS[id === 'south' ? 'north' : 'south'];
      timetables[id] ??= await fetchJson(timetableUrl).catch((error) => console.error('The timetable did not load', error)); // every time is offered
    }
    ridership ??= await fetchJson(RIDERSHIP_URL).catch((error) => console.error('The numbers waiting did not load', error)); // they are left out
    render();
  }

  /**
   * The lines at each station come with the map. A map that did not come says so where it would be, with the line's
   * stations listed there and Reload map. The keys step along the line too, and Last trip drives.
   */
  function loadMap() {
    const say = (failed) => {
      if (failed) listStations();
      $('play-map-failed').hidden = !failed;
      $('trip').dataset.map = failed ? 'failed' : 'shown'; // the hint leaves the map out (play.css)
    };
    say(false);
    map.load(stops.map(({ code }) => code)).then(render, (error) => {
      console.error('The map did not load', error);
      say(true);
    }).finally(focusIfOpen); // Try again hides itself, and its focus with it
  }

  // The stations step along the line with the arrow keys, wherever the focus is (startTakesArrows below).
  // With none named yet, Enter names the station the map is centred on: the start Back took away, the last trip's,
  // or the line's north end. Only a station the panel names is taken.
  const take = () => {
    if (shown === null) return stepTo(lastStart ?? lastPlace() ?? stops.length - 1);
    act({ start: shown });
  };

  /** In place of the map, the line's stations from its north end: a click names one, a second click on it takes it. */
  function listStations() {
    $('play-map-list').replaceChildren(...stops.map((stop, at) => {
      const button = Object.assign(document.createElement('button'), { type: 'button', value: String(at), textContent: shortName(stop.name) });
      button.addEventListener('click', () => (at === shown ? take() : stepTo(at)));
      const item = document.createElement('li');
      item.append(button);
      return item;
    }).reverse());
  }
  // On the first step every arrow, and the d-pad (input.js), steps along the line wherever the focus is on the Play screen,
  // after a click anywhere too: up toward Richmond, down toward Millbrae, left and right the way the map draws the
  // line (trip.js arrowStep). Heard before the menus move the focus with them (input.js); Tab, Esc and Enter keep their work.
  let lastArrow = null; // the arrow pressed before, the way it went and where to: pressed again there, left and right walk on (trip.js arrowStep)
  const startTakesArrows = (event) => !$('play').hidden && now.step === 'start' && stops.length > 0 && $('trip').dataset.state !== 'failed'
    && !(event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) && (event.target === document.body || $('play').contains(event.target))
    && $('network-map')?.hidden !== false; // open over this screen, the BART map pans with them (networkMap.js)
  window.addEventListener('keydown', (event) => {
    if (!startTakesArrows(event)) return;
    const at = shown ?? lastStart;
    const by = arrowStep(event.key, at, (k) => map.placeAt(stops[k]?.code), lastArrow?.at === at ? lastArrow : null);
    if (!by && !event.key.startsWith('Arrow')) return;
    event.preventDefault();
    event.stopPropagation();
    if (by) {
      step(by);
      lastArrow = { key: event.key, by, at: shown };
      playMoveClick();
    }
    $('trip-from').focus({ preventScroll: true }); // where Enter, or a gamepad's A, takes the station shown
  }, true);
  const pressed = () => $('trip-from').click(); // heard as a press (uiSound.js)
  $('trip-from').addEventListener('keydown', (event) => {
    const move = {
      ArrowLeft: () => step(-1),
      ArrowRight: () => step(1),
      Home: () => stepTo(0),
      End: () => stepTo(stops.length - 1),
      Enter: pressed,
      ' ': pressed,
    }[event.key];
    if (!move) return;
    move();
    if (move !== pressed) playMoveClick();
    event.preventDefault();
  });
  $('trip-from').addEventListener('click', take); // a gamepad's A presses what is in focus
  $('trip-take').addEventListener('click', take);
  const pickLast = () => act({ start: placeOfName(last.from), way: last.direction });
  $('trip-again').addEventListener('click', pickLast);
  $('trip-train-next').addEventListener('click', () => act({ train: true }));
  // Enter on a choice, or a gamepad's A: a train goes on, as Continue says beside it. A time, the cars or the weather lead
  // to Drive, whose own press starts.
  $('trip').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || event.target.type !== 'radio') return;
    event.preventDefault();
    if (now.step === 'train') answerControl().click();
    else answerControl().focus({ preventScroll: true });
  });
  $('trip-step-train').hidden = !ASKS_TRAIN;
  $('trip-retry').addEventListener('click', load);
  $('play-map-retry').addEventListener('click', loadMap);

  $('trip-ways').append(
    ...line.directions.map((direction) => {
      const button = Object.assign(document.createElement('button'), { type: 'button', value: direction.id, className: 'trip-way' });
      button.append(Object.assign(document.createElement('strong'), { textContent: direction.service.destination }), document.createElement('span'));
      button.addEventListener('click', () => {
        if (lines.failed(direction.id)) return load();
        const loading = button.getAttribute('aria-disabled') === 'true';
        if (loading) {
          waitingWay = direction.id; // taken once it comes (offer)
          return render();
        }
        return act({ way: direction.id });
      });
      const point = (id) => () => {
        if (pointedWay === id) return;
        pointedWay = id;
        render();
      };
      button.addEventListener('focus', point(direction.id));
      button.addEventListener('blur', point(null));
      button.addEventListener('pointerleave', () => meanWay(null));
      return button;
    }),
  );
  load();

  /** The trip as picked: the line in its direction (its HUD title, its centerline and the stretch) and the trip itself. */
  async function choice() {
    if (!trip) await ready;
    return routeOf(trip);
  }

  /** A trip as the game takes it: a waysFrom entry, or the one picked in full. */
  function routeOf({ direction, stations, span }) {
    const facts = tripFacts(direction.data, span);
    return {
      ...line,
      direction: direction.id,
      service: direction.service, // the line and destination the announcements and the cab display name
      line: `${line.name} ${direction.toward}`,
      centerlineUrl: direction.centerlineUrl,
      lineName: line.name,
      toward: direction.toward,
      stops: stations.slice(span.from, span.to + 1).map((st) => shortName(st.name)), // the start and every station after it
      name: facts.name,
      facts: tripFactsWords(facts, units()),
      data: direction.data,
      span,
      trip: tripOf({ direction, stations, span }),
    };
  }

  return {
    choice,
    /** Pick the last trip, once its line is in, if it can still be driven. */
    again: () => ready.then(() => lastWay() && pickLast(), () => {}), // the screen says itself what did not load
    /** One step back, or false from the first one. */
    back: () => act({ back: true }),
    /** Write the facts again after a change in the settings: the units, or the time of day. */
    refresh: render,
  };
}
