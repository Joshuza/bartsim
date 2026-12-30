// The game around the sim: title screen, loading, pause menu,
// settings, controls, credits and the results screen, and which of them is open.
//
// States: title -> loading -> driving <-> paused -> results. The title is the main menu; its Play
// entry opens the trip picker (#play). The first drive of all has prompts in the action
// line's place (ui/firstDrive.js).
// Screens are <section class="screen"> elements in index.html; one shows at a time,
// and Play, Settings, Controls and Credits open on top of the title or pause menu and go
// back to it. Esc (or B and Start on a gamepad) goes back one step, and from the
// pause menu back to driving. Screens fade into each other, and the big changes (the page
// opening, the cab view appearing after loading, quitting) fade through black
// (ui/transitions.js). Restart and quit reload the page: the browser cache
// keeps the models, and a fresh page is the surest way to start a run clean.
//
// The Volume slider and the Mute button change the settings like every other control here,
// and syncSound keeps the sound engine at them.
import { WEATHER_WORDS } from '../weather.js';
import { assetUrl } from '../assetUrl.js';
import { firstClick } from '../audio/firstClick.js';
import { keepFocus, pageLoaded } from './dom.js';
import { lessMotion, onLessMotion } from './lessMotion.js';
import { createMenuMusic } from './menuMusic.js';
import { drawStrip } from './loadingStrip.js';
import { asksForPlay } from './notice.js';
import { createReel, REEL_VERSION } from './reel.js';
import { usablePads } from './input.js';
import { count, countTrip } from '../analytics.js';
import { rideOver, showResults } from './results.js';
import { fadeFromBlack, fadeToBlack, screenArrived, setLayer, showScreen } from './transitions.js';
import { LINES } from './routes.js';
import { CHECK_TRIP, DEFAULT_TRIP, PHONE_TRIP, lastTripSign, loadTrip, restartQuery, saveTrip } from './trip.js';
import { createTripPicker } from './tripPicker.js';
import { installUiSound, playKeyClick } from './uiSound.js';
import { PHONE_TEST } from '../phoneTest.js';
import { addressSettings, applySettings, browserStorage, carryQuery, changeSetting, deviceDefaults, drivenWith, firstAnswers, firstVisit, loadSettings, SETTINGS, STORAGE_KEY, tripAfter, unaskedLevel } from './settings.js';
import { fillControls } from './controlsScreen.js';
import { createQualityScreen, levelsAsked } from './qualityScreen.js';
import { DETAIL, setDetail } from '../qualityLevels.js';
import { TRAINS, TRAINS_READY } from '../trains.js';

const $ = (id) => document.getElementById(id);
const RESULTS_DELAY_S = 4; // after the last stop, let the doors open before the results cover the view
const OVER_REEL = new Set(['title', 'play', 'loading', 'quality']); // the screens with the reel in clear view
const REEL_POSTER = `/ui/reel_poster.jpg?v=${REEL_VERSION}`; // a frame of the game; index.html asks for it early

/** A time to pick in words, on a 24 hour clock with metric units as everywhere else (timetable.js formatTimeOfDay). */
const timeWords = (radio, units) => (units === 'metric' ? radio.dataset.label.replace(/^\S+ [ap]m/, radio.value) : radio.dataset.label);

/** Time of day on the Play screen: the times offered in Settings side by side, each a tick on the strip of sky (ui/play.css). */
function addTimeToPlay() {
  const choices = [...document.querySelectorAll('#settings [data-setting="serviceTime"]')].map((radio) => {
    const copy = radio.cloneNode();
    copy.name = 'playTime';
    const label = document.createElement('label');
    label.append(copy, document.createElement('i'), document.createElement('span'));
    return label;
  });
  $('trip-times').append(...choices);
}

/** The words of the times on the Play screen, short under the strip and in full on their tips. */
function showTimesOnPlay(units) {
  for (const label of $('trip-times').children) {
    const radio = label.querySelector('input');
    const [hour, minute] = radio.value.split(':').map(Number);
    const half = units !== 'metric' && radio.value === '15:00' ? ' pm' : ''; // enough to tell the two halves of the day apart
    label.title = timeWords(radio, units);
    radio.setAttribute('aria-label', label.title);
    label.querySelector('span').textContent = `${units === 'metric' ? hour : hour % 12 || 12}${minute ? `:${radio.value.slice(3)}` : ''}${half}`;
  }
}

/** The Phone level in Settings before Light, on the test version for phones alone: a computer's page has no such choice. */
function addPhoneLevel() {
  const light = document.querySelector('#settings [data-setting="renderQuality"][value="performance"]').closest('label');
  const label = document.createElement('label');
  label.append(Object.assign(light.querySelector('input').cloneNode(), { value: 'phone' }), 'Phone');
  light.before(label);
}

/** A row of direct picks on the Play screen for one setting, each value a column with its word under a swatch (play.css .trip-pick). */
function addPicksToPlay(row, key, words) {
  $(row).append(...SETTINGS[key].options.map((value) => {
    const radio = Object.assign(document.createElement('input'), { type: 'radio', name: `play-${key}`, value });
    radio.dataset.setting = key;
    radio.setAttribute('aria-label', words(value));
    const label = Object.assign(document.createElement('label'), { title: words(value) });
    label.dataset.value = value;
    label.append(radio, document.createElement('i'), Object.assign(document.createElement('span'), { textContent: words(value).replace(/ cars$/, '') }));
    return label;
  }));
}

/** The trains on the Play screen, each a card with its picture, its name and a line of facts. */
function addTrainsToPlay() {
  $('trip-trains').append(...TRAINS_READY.map((id) => {
    const { name, about } = TRAINS[id];
    const radio = Object.assign(document.createElement('input'), { type: 'radio', name: 'play-train', value: id });
    radio.dataset.setting = 'train';
    const words = document.createElement('span');
    words.append(Object.assign(document.createElement('strong'), { textContent: name }), about);
    const label = document.createElement('label');
    label.append(radio, Object.assign(document.createElement('img'), { src: assetUrl(`/ui/trains/${id}.jpg`), alt: '' }), words);
    return label;
  }));
}

/** Fill the cars row from 3 up to the chosen length (play.css .trip-cars). */
function showCars(cars) {
  for (const label of $('trip-cars').children) label.toggleAttribute('data-in', Number(label.dataset.value) <= Number(cars));
}

/**
 * @param {{skipTitle: boolean, urlTrip?: {line: string, from: string | null, to: string | null} | null, overrides?: object, playerPicked?: (key: string) => void, carried?: {getItem(key: string): string | null} | null}} options
 *   skipTitle: debug and check URLs (?s=, ?play=1) go straight to driving
 *   urlTrip: the trip the URL asks for (ui/trip.js tripFromUrl), shown first on the title and
 *     driven when the title is skipped
 *   overrides: settings from the URL (?limits=1), used for this visit on top of the saved ones
 *   playerPicked: told each setting the player changes, so the address stops asking for it (ui/addressAsks.js)
 *   carried: the settings of the page before, where the browser saves none (settings.js carryQuery)
 */
export function createMenus({ skipTitle, playOpening = !skipTitle, urlTrip = null, overrides = {}, playerPicked = () => {}, carried = null }) {
  const storage = browserStorage();
  const device = { coarsePointer: window.matchMedia('(pointer: coarse)').matches, width: window.screen.width, height: window.screen.height, lessMotion: lessMotion(), phoneTest: PHONE_TEST };
  const starting = deviceDefaults(device); // phones start at a lower render scale and model distance, unless the player has chosen
  // Settings from the URL hold for this visit over the saved ones, but not over a change the player makes now.
  const address = addressSettings(overrides);
  let settings = address.over(loadSettings(carried ?? storage, starting));
  let tripSettings = null; // the settings the trip began with: its graphics hold until the next trip
  let unsaved = Boolean(carried);
  const drawnWith = () => (skipTitle && firstVisit(carried ?? storage) ? unaskedLevel(settings, starting) : settings);
  setDetail(drawnWith().renderQuality);
  let state = 'title';
  let drivingSince = 0; // performance.now() when the player last began or went on driving
  const stack = []; // open screens, the visible one last
  let sim = null; // {run, cameras, renderer, grade, sound} once loaded
  let finishedFor = 0;
  let ride = null; // the trip being driven, for the results: its name, length and timetable time
  let counted = null; // the same trip for the visitor counts (analytics.js)
  let pressedDriveMs = performance.now();
  let askForSound = false; // a trip has begun, and whether its sound still waits for a press has not been looked at

  // --- Screens -------------------------------------------------------------
  $('backdrop').style.backgroundImage = `url("${assetUrl(REEL_POSTER)}")`;
  const reel = createReel($('backdrop-film'));
  const music = createMenuMusic(() => settings, firstClick().whenAllowed);
  function show() {
    const top = stack.at(-1) ?? null;
    if (top === 'title') showLastTrip();
    if (top === 'play') picker.refresh(); // it is not kept up to date while it is away (tripPicker.js)
    showScreen(top);
    // The reel plays behind the main menu and the loading screen, and the screens opened from them.
    setLayer($('backdrop'), OVER_REEL.has(stack[0]));
    // Over the screens after the title, such as the first ride's question and the loading screen, only its stations and cab.
    reel.show(OVER_REEL.has(stack[0]), OVER_REEL.has(top) && top !== 'title');
    music.show(stack[0] === 'title');
    // The veil dims whatever is behind the other screens.
    setLayer($('menu-veil'), Boolean(top) && !OVER_REEL.has(top));
    // While a screen is open the HUD behind it cannot take focus, so Tab stays in the menu.
    for (const id of ['hud', 'hud-bar', 'notice']) $(id).inert = Boolean(top);
    // In Settings that is the tab chosen last.
    const focusFirst = top && ($(top).querySelector('input[autofocus]:checked') ?? $(top).querySelector('[autofocus]') ?? $(top).querySelector('button, input, select'));
    focusFirst?.focus({ preventScroll: true });
  }
  /** A player who has driven before finds that trip beside Play. It asks only the train and the time. */
  function showLastTrip() {
    const button = $('last-trip-button');
    const sign = urlTrip ? null : lastTripSign(loadTrip(storage), LINES);
    button.hidden = !sign;
    if (!sign) return;
    $('last-trip-name').textContent = `${sign.from} ${sign.toward}`;
    button.style.setProperty('--line', sign.colour);
  }
  const openers = new Map(); // screen id -> the button that opened it, focused again on the way back
  const open = (id) => {
    openers.set(id, document.activeElement);
    stack.push(id);
    show();
  };
  const replace = (id) => {
    stack.length = 0;
    if (id) stack.push(id);
    show();
  };

  function back() {
    if (stack.length > 1 || state === 'paused') playKeyClick(); // Esc sounds like the Back button; on the results it presses a button itself
    if (stack.at(-1) === 'play' && picker.back()) return; // one step back on Play, until its first
    if (stack.length > 1) {
      const closed = stack.pop();
      show();
      openers.get(closed)?.focus({ preventScroll: true });
    } else if (state === 'paused') resume();
    else if (state === 'results') $('results-title-button').click(); // Esc on the results goes to the title
  }

  // --- Pause ---------------------------------------------------------------
  function pause() {
    if (state !== 'driving') return;
    state = 'paused';
    // The line, and where the run is as the HUD's next stop sign says it.
    $('pause-line').textContent = driven.line;
    $('pause-next').textContent = `${$('next-label').textContent}: ${$('next-name').textContent}`;
    sim?.sound.hold(); // a fade, then the player stops
    replace('pause');
  }

  function resume() {
    state = 'driving';
    drivingSince = performance.now();
    sim?.sound.release(); // paused by us, or on a phone by a call
    replace(null);
  }

  function startDriving() {
    state = 'driving';
    drivingSince = performance.now();
    replace(null);
  }

  // --- Settings ------------------------------------------------------------
  const listeners = [music.update];
  const inUse = () => (sim && tripSettings ? drivenWith(settings, tripSettings) : settings);
  function update(key, value) {
    const changed = changeSetting(storage, settings, key, value, unsaved);
    address.playerPicked(key);
    playerPicked(key);
    settings = address.over(changed.settings);
    unsaved = !changed.saved;
    if (key === 'renderQuality') setDetail(value, Boolean(sim));
    if (tripSettings) tripSettings = tripAfter(tripSettings, settings, key);
    followSettings();
  }
  function followSettings() {
    renderSettings();
    if (sim) applySettings(inUse(), sim);
    for (const listener of listeners) listener(inUse());
  }
  // Another tab saved settings: Settings shows them here too. A trip already running keeps its graphics, which are what
  // Settings shows then, and the next trip, which loads the page afresh, starts with the new ones.
  window.addEventListener('storage', (event) => {
    if (event.key !== STORAGE_KEY && event.key !== null) return;
    settings = address.over(loadSettings(storage, settings));
    if (!sim) setDetail(drawnWith().renderQuality);
    followSettings();
  });

  if (TRAINS_READY.length > 1) addTrainsToPlay();
  addTimeToPlay(); // before the fields are gathered, so it works as the one in Settings does
  showTimesOnPlay(settings.units);
  listeners.push((now) => showTimesOnPlay(now.units));
  addPicksToPlay('trip-cars', 'cars', (cars) => `${cars} cars`); // the train's length, filled up to the chosen count (showCars)
  addPicksToPlay('trip-weather', 'weather', (kind) => WEATHER_WORDS[kind]); // the weather (weather.js)
  showCars(settings.cars);
  listeners.push((now) => showCars(now.cars));
  if (PHONE_TEST) addPhoneLevel();
  const fields = [...document.querySelectorAll('[data-setting]')];
  const formats = {
    percent: (v) => `${Math.round(v * 100)}%`,
    degrees: (v) => `${Math.round(v)}°`,
    times: (v) => `${v.toFixed(2)}×`,
    // Whole feet even past 1000, where distanceIn turns to miles: 25 m a step would hardly move a figure in miles.
    distance: (v) => (settings.units === 'metric' ? `${Math.round(v)} m` : `${Math.round(v / 3.048) * 10} ft`),
  };
  function renderSettings() {
    const shown = inUse();
    $('trip-legacy-car').hidden = shown.train !== 'legacy';
    for (const field of fields) {
      const value = shown[field.dataset.setting];
      if (field.type === 'checkbox') field.checked = value;
      else if (field.type === 'radio') field.checked = field.value === String(value);
      else if (document.activeElement !== field) field.value = String(value);
      const output = field.closest('label')?.querySelector('output');
      if (output) output.textContent = formats[field.dataset.format]?.(value) ?? String(value);
      if (field.type === 'range') field.style.setProperty('--fill', `${((value - field.min) / (field.max - field.min)) * 100}%`); // the slot fills up to the cap (base.css)
    }
    for (const stepper of steppers) showStep(stepper);
    // Everything that moves in the menus and the HUD goes by this one class (screens.css, transitions.js).
    document.documentElement.classList.toggle('still-ui', !settings.uiMotion || lessMotion());
    $('mute-button').classList.toggle('on', settings.muted);
    $('mute-button').textContent = settings.muted ? 'Unmute' : 'Mute';
  }
  onLessMotion(renderSettings); // turned on or off with the game open
  // A stepper (Time of day) is arrows either side of the chosen value, over a hidden radio group.
  const steppers = [...document.querySelectorAll('.stepper')];
  const stepRadios = (stepper) => [...stepper.querySelectorAll('input[type=radio]')];
  function showStep(stepper) {
    const radios = stepRadios(stepper);
    const at = radios.findIndex((radio) => radio.checked);
    stepper.querySelector('output').textContent = radios[at] ? timeWords(radios[at], settings.units) : '';
    const [back, on] = stepper.querySelectorAll('button[data-step]');
    back.disabled = at <= 0;
    on.disabled = at >= radios.length - 1;
    keepFocus(back, on);
  }
  function step(stepper, by) {
    const radios = stepRadios(stepper);
    const next = radios[radios.findIndex((radio) => radio.checked) + by];
    if (!next) return;
    next.checked = true;
    next.dispatchEvent(new Event('change', { bubbles: true }));
  }
  for (const stepper of steppers) {
    for (const button of stepper.querySelectorAll('button[data-step]')) button.addEventListener('click', () => step(stepper, Number(button.dataset.step)));
    stepper.addEventListener('keydown', (event) => {
      const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (!by) return;
      event.preventDefault();
      stepper.querySelector(`button[data-step="${by}"]`).click(); // heard as a press of that arrow; at the last one it is disabled and does nothing
    });
  }
  for (const field of fields) {
    const key = field.dataset.setting;
    field.addEventListener(field.type === 'range' ? 'input' : 'change', () => {
      const value = field.type === 'checkbox' ? field.checked : field.type === 'range' ? Number(field.value) : field.value;
      update(key, value);
    });
  }
  // The volume slider is one of the fields above. syncSound passes both on to the sound.
  $('mute-button').addEventListener('click', () => update('muted', !settings.muted));

  /** Make the sound match the settings, every frame: it loads late and starts at its own defaults. */
  function syncSound() {
    const engine = sim?.sound.engine;
    if (!engine) return;
    if (Math.abs(engine.volume - settings.volume) > 0.001) engine.setVolume(settings.volume);
    if (engine.muted !== settings.muted) sim.sound.toggleMute();
  }

  // --- Title ---------------------------------------------------------------
  // The trip the URL asks for, else the last one picked, else the first trip (DEFAULT_TRIP), or the San Francisco
  // subway for a check that skips the title (CHECK_TRIP). Play itself
  // opens with no station picked and offers the last trip. A
  // skipped title (the checks' URLs) never uses the saved one, so a check runs the same each time.
  const lastTrip = urlTrip || skipTitle ? null : loadTrip(storage);
  const picker = createTripPicker({
    initial: urlTrip ?? lastTrip ?? (skipTitle ? CHECK_TRIP : PHONE_TEST ? PHONE_TRIP : DEFAULT_TRIP),
    last: lastTrip,
    storage,
    units: () => settings.units,
    after: skipTitle ? Promise.resolve() : pageLoaded(), // the menu shows first; its own files are small
    picked: Boolean(urlTrip),
  });
  listeners.push(() => picker.refresh()); // the trip's distance follows the units setting, and the people waiting the time of day
  let driven = null; // the trip being driven, for Restart and Drive again

  // --- Controls ------------------------------------------------------------
  fillControls();
  const noGamepad = $('gamepad-status').textContent;
  for (const type of ['gamepadconnected', 'gamepaddisconnected']) {
    window.addEventListener(type, () => {
      const [pad] = usablePads(); // one the game cannot read is not offered, and one unplugged no longer
      $('gamepad-status').textContent = pad ? `Gamepad connected: ${pad.id.replace(/\s*\(.*\)$/, '')}` : noGamepad;
      document.documentElement.classList.toggle('gamepad', Boolean(pad)); // the main menu's hints name its buttons (screens.css)
      if (!pad && document.documentElement.dataset.input === 'pad') document.documentElement.dataset.input = 'keys';
    });
  }

  // --- Buttons -------------------------------------------------------------
  // A restart of a URL that skipped the title (?s=..., ?play=1) loads it again; otherwise it skips
  // the title with ?play=1 and the trip picked there (ui/trip.js tripQuery).
  // Both fade to black first; the new page fades in from black (index.html starts with the curtain on).
  // The sound fades out with the picture.
  const leaveFor = (url) => {
    sim?.sound.hold();
    return fadeToBlack().then(() => window.location.assign(url));
  };
  window.addEventListener('pagehide', () => counted?.end(sim.run)); // quit, restarted or closed
  // The browser's Back can bring this page back as it was left, which is black: start it afresh.
  window.addEventListener('pageshow', (event) => event.persisted && window.location.reload());
  const restart = () => leaveFor(`?${carryQuery(skipTitle ? window.location.search : restartQuery(driven.trip, window.location.search), settings, unsaved)}`);
  const toTitle = () => {
    const query = carryQuery('', settings, unsaved);
    return leaveFor(window.location.pathname + (query && `?${query}`));
  };
  const clicks = {
    'resume-button': resume,
    'restart-button': restart,
    'again-button': restart,
    'quit-button': toTitle,
    'results-title-button': toTitle,
  };
  for (const [id, action] of Object.entries(clicks)) $(id).addEventListener('click', action);
  for (const button of document.querySelectorAll('[data-open]')) button.addEventListener('click', () => open(button.dataset.open));
  for (const button of document.querySelectorAll('[data-back]')) button.addEventListener('click', back);

  // Pointing at an entry of the main menu or the pause menu selects it, so the mouse and the keys never mark two.
  // Only a pointer that moves counts: one lying still when the map closes over it does not. After a key it has to move
  // on purpose: a nudge of the mouse leaves the entry the keys chose.
  const HOVER_TAKES_FOCUS_PX = 24;
  let movedSinceKey = HOVER_TAKES_FOCUS_PX;
  window.addEventListener('keydown', () => (movedSinceKey = 0), true);
  for (const entry of document.querySelectorAll('.home-menu :is(button, a), .menu-list button, .trip-ways button')) {
    entry.addEventListener('pointermove', (event) => {
      if ((movedSinceKey += Math.abs(event.movementX) + Math.abs(event.movementY)) < HOVER_TAKES_FOCUS_PX) return;
      if ((event.movementX || event.movementY) && document.activeElement !== entry) entry.focus({ preventScroll: true });
    });
  }

  // The HUD's size follows the window (settings.js), so it keeps to the cab's pillars.
  window.addEventListener('resize', () => sim && applySettings(inUse(), sim));

  installUiSound(() => settings); // the buttons' click follows the volume and mute settings
  renderSettings();
  // A first visit asks two questions after Drive, on one screen: the graphics quality and who
  // drives. A click only selects; Start saves both with the settings and goes on, and Back goes one step back, to Play
  // Until then the reel behind the menu goes by the level recommended for this computer.
  let asking = !skipTitle && firstVisit(carried ?? storage);
  let answered = null; // carries on the Drive that opened the questions
  const start = ({ quality: level, operation }) => {
    if (stack.at(-1) !== 'quality') return; // a second press while the screen fades out
    for (const [key, value] of firstAnswers(settings, { quality: level, operation }, starting)) update(key, value);
    asking = false;
    answered?.();
  };
  const quality = asking ? createQualityScreen({ onStart: start, onBack: back, now: () => settings }) : null;
  if (asking) setDetail(levelsAsked(settings, quality.best).picked);
  /** The first visit's questions: opened over Play, resolves once the last is answered. Esc goes one step back. */
  function askFirstQuestions() {
    if (!asking) return Promise.resolve();
    open('quality');
    quality.shown();
    return new Promise((resolve) => (answered = resolve));
  }
  if (!skipTitle) stack.push('title');
  if (!skipTitle && asksForPlay()) stack.push('play'); // Choose another trip, from a load or a launch that failed (notice.js)
  show();
  fadeFromBlack(); // the page opens on black (index.html) and fades in on its first screen

  return {
    get settings() {
      return settings;
    },
    /** The settings the coming ride draws with, which loading makes everything ready for. */
    get drawnWith() {
      return drawnWith();
    },
    get state() {
      return state;
    },
    /** True while the train takes input and the run advances. */
    driving: () => state === 'driving',
    /** When they last began or went on driving (performance.now() ms), null while they are not: the run's clock starts there (runClock.js). */
    get drivingSince() {
      return state === 'driving' ? drivingSince : null;
    },
    /** Whether a trip starts with the opening move, where there is room for it (game.js puts it on the loading bar). */
    playsOpening: () => playOpening && settings.openingMove,
    /** The screen on top, for gamepad navigation. */
    menu: () => (stack.length ? $(stack.at(-1)) : null),
    back,
    pause,
    restart,
    onChange: (listener) => listeners.push(listener),

    /** Update one setting from a key press (M, L). */
    toggle(key) {
      update(key, !settings[key]);
      return settings[key];
    },

    /** Step a setting with options to its next one, round to the first (H for the HUD level). */
    cycle(key) {
      const { options } = SETTINGS[key];
      update(key, options[(options.indexOf(settings[key]) + 1) % options.length]);
    },

    /** The controls at a glance (? key): over the drive, paused, or over the screen it is opened from. */
    legend() {
      if (stack.at(-1) === 'legend') return back();
      if (state === 'driving') {
        pause();
        replace('legend'); // Esc or ? from it goes straight back to driving
      } else open('legend');
    },

    /** Show the main menu (unless skipped) and resolve with the chosen route when the player presses Drive. */
    waitForDrive() {
      const pressed = skipTitle ? picker.choice() : new Promise((resolve) => {
        // If the line did not load, Play says so and offers it again.
        const drive = () => picker.choice().then((route) => askFirstQuestions().then(() => resolve(route)), () => stack.at(-1) === 'title' && open('play'));
        $('drive-button').addEventListener('click', drive);
        $('last-trip-button').addEventListener('click', () => {
          open('play');
          picker.again();
        });
      });
      return pressed.then((route) => {
        driven = route;
        pressedDriveMs = performance.now();
        if (!skipTitle) saveTrip(storage, route.trip);
        $('loading-line').textContent = `${route.lineName} · ${route.facts}`;
        $('loading-route').textContent = route.stops[0];
        $('loading-toward').textContent = route.toward;
        drawStrip(route.stops);
        return route;
      });
    },

    /** Fetch the reel behind the menu, another cut for ?reel=. Resolves when other files may follow. */
    loadReel(cut) {
      return DETAIL.film ? reel.load(cut) : undefined;
    },

    /** Show the loading screen, over the menu's film. Resolves once it has finished arriving. */
    showLoading() {
      reel.giveWay();
      state = 'loading';
      replace('loading');
      return screenArrived();
    },

    /**
     * The sim has loaded: apply the settings and start, with the prompts on a first drive.
     * @param {{run: object, cameras: object, renderer: object, grade: object, sound: object}} loaded
     * @param {{name: string, distanceM: number}} trip the trip, for the results (ui/results.js showResults)
     * @param {(options: {first: boolean}) => void} beginHud the drive has begun (hud.js begin)
     */
    async begin(loaded, trip, beginHud) {
      sim = loaded;
      ride = trip;
      tripSettings = drawnWith();
      renderSettings();
      applySettings(inUse(), sim);
      // The camera starts over the station, and its move begins as the picture comes up. All it will show is
      // made ready first, behind the loading screen with its bar counting, so the move plays smoothly and no black
      // wait follows the bar.
      if (playOpening && settings.openingMove) {
        sim.cameras.open(() => state === 'driving');
        await sim.warmOpening?.();
      }
      // The first view is drawn already, behind the loading screen: a few frames on, the loading screen fades straight
      // off it. Faded to black first and back, the bar stood at Ready for a second and more. The keys work from then.
      await fadeFromBlack(3, startDriving);
      count('load_time', { what: 'trip', seconds: Math.round((performance.now() - pressedDriveMs) / 1000) });
      counted = countTrip(driven.trip, settings);
      askForSound = true;
      const first = !skipTitle && !settings.seenIntro;
      beginHud({ first });
      if (first) update('seenIntro', true);
    },

    /** Open the credits from the K key: pause first so the run waits. */
    credits() {
      pause();
      if (state === 'paused') open('credits');
    },

    /** Call every frame with the frame's duration in seconds. */
    frame(dt) {
      syncSound();
      if (sim) counted?.follow(sim.run);
      if (askForSound && state === 'driving' && sim.cameras.opening === null) { // the opening move hides the HUD, and the words went by unseen
        askForSound = false;
        if (sim.sound.waiting && !settings.muted) sim.run.message = 'Click or press a key for sound.'; // a player with only a gamepad would never hear any
      }
      if (!sim || state !== 'driving' || !rideOver(sim.run)) return;
      finishedFor += dt;
      if (finishedFor < RESULTS_DELAY_S) return;
      state = 'results';
      sim.sound.fadeAfterSpeech(); // the last announcement finishes, then the ride's sound fades
      counted?.end(sim.run);
      showResults(sim.run, settings.units, ride);
      replace('results');
    },
  };
}
