// The player's settings: what they are, their defaults, and how they are kept
// between visits in the browser's localStorage (key "bartsim.settings").
//
// loadSettings and saveSettings take the storage as an argument, so node can test
// them with a plain object (test/ui.test.js). Anything stored that is missing, of
// the wrong type or out of range falls back to its default, so an old or hand-edited
// entry can never break the sim. applySettings pushes the values into the running
// sim (camera, renderer, colour grade, speed limits, model distance, HUD).
import { CAB, CAR_COUNTS, GRADE, HANDLE_TRAVEL, MODELS, OTHER_TRAINS } from '../config.js';
import { settingsOf } from '../qualityLevels.js';
import { PHONE_TEST } from '../phoneTest.js';
import { OPERATIONS } from '../operation.js';
import { WEATHER_KINDS } from '../weather.js';
import { TRAINS } from '../trains.js';

export const STORAGE_KEY = 'bartsim.settings';
const HUD_FIT = { min: 0.92, max: 1.4 }; // how far the HUD follows the window size: at the least its smallest type, 12 px, is drawn at 11
// Phones start lighter: a phone GPU at full pixel density and full model distance runs
// the cab view well under 30 frames a second. A screen whose short side is at most
// this many CSS pixels, with a touch screen as its main pointer, counts as a phone
// (tablets start at about 744).
const PHONE = { shortSideMaxPx: 600, renderScale: 0.6, drawDistanceM: 400 };

/** Every setting with its default and allowed values. */
export const SETTINGS = {
  volume: { default: 0.8, min: 0, max: 1 },
  muted: { default: false },
  captions: { default: false }, // the announcements' words, low on the screen (ui/captions.js)
  grade: { default: true }, // the film's colour grade (grade.js)
  gradeStrength: { default: GRADE.strength, min: 0, max: 1 },
  limits: { default: false }, // speed limits and the penalty brake (run.js); off unless the player wants them
  units: { default: 'imperial', options: ['imperial', 'metric'] }, // mph and feet, or km/h and metres
  fovDeg: { default: CAB.fovDeg, min: 40, max: 110 }, // vertical field of view of the cab camera
  cabMotion: { default: 1, min: 0, max: 1.5 }, // how much the cab view leans, pitches and jolts (ride.js); 0 holds it still
  handleTravel: { default: true }, // the handle takes time to reach each notch (config.js HANDLE_TRAVEL)
  openingMove: { default: true }, // each trip starts with the camera over the station, gliding into the view (views/opening.js)
  uiMotion: { default: true }, // menus and HUD panels fade and glide; off switches them at once (screens.css)
  hudScale: { default: 1, min: 0.75, max: 1.5 },
  // How much of the HUD shows: all of it, just the buttons, or nothing at all. H steps through them.
  // Simple, which looked like Full between stations, is gone; saved, it reads as Full.
  hudLevel: { default: 'full', options: ['full', 'off', 'none'] },
  showLineMap: { default: true }, // the line's map in the corner (ui/minimap.js): B, or Line map under Settings, Look
  // Tags pinned in the scene ("Stop 343 ft", "Front of train"): off by default, as they cover the view
  // ahead; the card and the stop gauge carry the stop distance.
  trackLabels: { default: false },
  operation: { default: 'semi', options: OPERATIONS }, // who drives at the start of a trip, asked on a first visit; T switches under way
  showFps: { default: true }, // frames a second, small in the bottom right corner (ui/fpsMeter.js)
  // The detailed track-ahead view near stations (ui/trackAhead.js). Off by default: the sign has
  // the distance to the stop and the instruments the next lower limit.
  trackAheadPanel: { default: false },
  renderQuality: { default: 'auto', options: ['auto', 'best', 'high', 'balanced', 'performance', ...(PHONE_TEST ? ['phone'] : [])] }, // the levels of qualityLevels.js; Auto is what players had before them. Phone only on the test version for phones: a Phone level saved anywhere else reads as Auto
  frameRate: { default: 'steady', options: ['steady', 'screen'] }, // an even 60 a second, or every refresh of a faster screen (renderQuality.js)
  renderScale: { default: 1, min: 0.5, max: 1 }, // fraction of the screen's pixel density to draw at
  drawDistanceM: { default: MODELS.showAheadM, min: 250, max: 600 }, // how far ahead tunnel and station pieces are shown; scenery scales with it (models.js)
  bloom: { default: true }, // glow round lights and signals (grade.js, config.js POST.bloom)
  vignette: { default: true }, // darker corners, as in the film (POST.vignette)
  dither: { default: true }, // a step of noise against banding in dark gradients (POST.ditherSteps)
  otherTrains: { default: true }, // trains on the other track, on BART's timetable (otherTrains.js)
  people: { default: true }, // passengers on the platforms (people.js)
  serviceTime: { default: OTHER_TRAINS.defaultTime, options: OTHER_TRAINS.times }, // the time of day they run at
  // How many cars the player's train has, picked on Play beside the time. Text, as its radios give it (config.js setCars).
  cars: {
    default: String(CAR_COUNTS.default),
    options: Array.from({ length: CAR_COUNTS.max - CAR_COUNTS.min + 1 }, (_, i) => String(CAR_COUNTS.min + i)),
  },
  legacyCar: { default: 'legacy', options: ['legacy', 'legacy_c'] },
  train: { default: 'fotf', options: Object.keys(TRAINS).filter((id) => !TRAINS[id].of) }, // the train the player drives, picked on Play (trains.js)
  weather: { default: 'clear', options: WEATHER_KINDS }, // the trip's weather, picked on Play (weather.js)
  answeredFirst: { default: false }, // Start was pressed on the first ride's questions (ui/qualityScreen.js)
  seenIntro: { default: false }, // the first drive has begun, with its prompts (ui/firstDrive.js)
  analytics: { default: true }, // visits are counted (src/analytics.js); Settings, Privacy
  touchControls: { default: 'auto', options: ['auto', 'on', 'off'] }, // on screen lever and buttons (ui/touch.js); auto shows them on touch screens
};

/** Defaults for every setting, as a new object. */
export function defaultSettings() {
  return Object.fromEntries(Object.entries(SETTINGS).map(([key, spec]) => [key, spec.default]));
}

/** One stored value, checked against its spec. Returns the default when it does not fit. */
function clean(spec, value) {
  if (typeof value !== typeof spec.default) return spec.default;
  if (spec.options && !spec.options.includes(value)) return spec.default;
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) return spec.default;
    return Math.min(Math.max(value, spec.min), spec.max);
  }
  return value;
}

/**
 * Starting values for this device, used in place of the defaults for anything the
 * player has not saved: a lower render scale and model distance on phones, and a cab that
 * does not shake for a player whose system asks for less motion.
 * @param {{coarsePointer: boolean, width: number, height: number, lessMotion?: boolean, phoneTest?: boolean}} device
 *   coarsePointer: the main pointer is a finger; width, height: the screen in CSS pixels; phoneTest: the player chose
 *   the test version for phones (phoneTest.js), which starts at the Phone level
 */
export function deviceDefaults({ coarsePointer, width, height, lessMotion = false, phoneTest = false }) {
  const still = lessMotion ? { cabMotion: 0 } : {};
  if (!coarsePointer || Math.min(width, height) > PHONE.shortSideMaxPx) return still;
  if (phoneTest) return { ...still, renderQuality: 'phone', ...settingsOf('phone') };
  return { ...still, renderScale: PHONE.renderScale, drawDistanceM: PHONE.drawDistanceM };
}

/** The saved record as it is, or an empty one: storage can be refused, and what is in it (or in the address) can be anything. */
function savedRecord(storage) {
  try {
    const stored = JSON.parse(storage?.getItem(STORAGE_KEY) ?? 'null');
    return stored && typeof stored === 'object' && !Array.isArray(stored) ? stored : {};
  } catch (error) {
    console.warn('Stored settings could not be read; using the defaults', error);
    return {};
  }
}

/**
 * Settings from storage, filled in and checked.
 * @param {{getItem(key: string): string | null} | null} storage window.localStorage, or null
 * @param {object} [startingValues] values to use instead of the defaults when nothing is saved (deviceDefaults)
 */
export function loadSettings(storage, startingValues = {}) {
  let stored = savedRecord(storage);
  // Settings saved before answeredFirst was kept are a returning player's.
  if (Object.keys(stored).length && !('answeredFirst' in stored)) stored = { ...stored, answeredFirst: true };
  return Object.fromEntries(
    Object.entries(SETTINGS).map(([key, spec]) => [key, clean({ ...spec, default: startingValues[key] ?? spec.default }, stored[key])]),
  );
}

/**
 * Keep the settings. Storage can be full or blocked (private windows); the sim
 * then just forgets them at the next visit.
 * @param {{setItem(key: string, value: string): void} | null} storage
 * @param {object} settings
 * @returns {boolean} whether they were kept
 */
export function saveSettings(storage, settings) {
  try {
    storage?.setItem(STORAGE_KEY, JSON.stringify(settings));
    return Boolean(storage);
  } catch (error) {
    console.warn('Settings could not be saved', error);
    return false;
  }
}

const CARRIED = 'settings'; // in the address, for a browser that keeps nothing
const PROBE = 'bartsim.probe'; // saved and removed again to see whether the browser keeps things; the site's other pages share its storage

/** A page's query with the settings in it where they could not be saved, so Restart keeps the train, weather and driver picked. */
export function carryQuery(search, settings, unsaved) {
  const params = new URLSearchParams(search);
  params.delete(CARRIED);
  if (unsaved) params.set(CARRIED, JSON.stringify(settings));
  return params.toString();
}

/** Whether the browser keeps what is saved: a blocked or full storage does not. */
function keeps(storage) {
  try {
    storage.setItem(PROBE, '');
    storage.removeItem(PROBE);
    return true;
  } catch {
    return false;
  }
}

/**
 * The settings an address carries, to read as storage is (loadSettings, firstVisit), or null. Where the browser keeps its
 * own they count for nothing: the address was copied from someone else's, and would have replaced this player's settings.
 */
export const carriedSettings = (params, storage = null) => (params.has(CARRIED) && !keeps(storage) ? { getItem: () => params.get(CARRIED) } : null);

/** Whether this player has yet to answer the first ride's questions (ui/qualityScreen.js). A volume changed before that is no answer. */
export function firstVisit(storage) {
  const stored = savedRecord(storage);
  return !Object.keys(stored).length || stored.answeredFirst === false; // one saved before answers were kept has no such entry
}

/** A copy of the settings with one value changed and checked. Picking a graphics quality brings its own settings with it. */
export function withSetting(settings, key, value) {
  const spec = SETTINGS[key];
  if (!spec) throw new Error(`There is no setting called ${key}`);
  const picked = clean(spec, value);
  return { ...settings, ...(key === 'renderQuality' ? settingsOf(picked) : {}), [key]: picked };
}

// What comes with a graphics level: a trip keeps these as it began while another tab's change waits for the next.
export const GRAPHICS_KEYS = ['renderQuality', ...Object.keys(settingsOf('high'))];

/**
 * One setting changed and kept. The change goes on the record saved last, not on this page's copy of it: with the game
 * open in two tabs, saving a whole older copy put back what the other tab had changed since.
 * @param {boolean} [unsaved] the change before this one could not be kept: the record is then behind this page's copy
 * @returns {{settings: object, saved: boolean}} the settings now, and whether they were kept
 */
export function changeSetting(storage, settings, key, value, unsaved = false) {
  const changed = withSetting(unsaved ? settings : loadSettings(storage, settings), key, value);
  return { settings: changed, saved: saveSettings(storage, changed) };
}

/**
 * The settings an address asks for (ui/addressAsks.js), which hold for this visit over the saved ones until the
 * player picks another value: from then on the address has no say in that one.
 * @param {object} asked
 */
export function addressSettings(asked) {
  let left = asked;
  return {
    over: (settings) => Object.entries(left).reduce((all, [key, value]) => withSetting(all, key, value), settings),
    playerPicked: (picked) => (left = Object.fromEntries(Object.entries(left).filter(([key]) => key !== picked))),
  };
}

/**
 * What Start on the first ride's questions changes, as [key, value] in order. A level left as Settings had it is
 * no change. The first one picked brings its settings, except those the player had changed on their own.
 * @param {object} starting what this device started with (deviceDefaults), which is no choice of the player's
 */
export function firstAnswers(settings, { quality, operation }, starting = {}) {
  const changes = [];
  if (quality !== settings.renderQuality) {
    changes.push(['renderQuality', quality]);
    const own = (key) => settings[key] !== (starting[key] ?? SETTINGS[key].default);
    if (settings.renderQuality === SETTINGS.renderQuality.default) changes.push(...Object.keys(settingsOf(quality)).filter(own).map((key) => [key, settings[key]]));
  }
  return [...changes, ['operation', operation], ['answeredFirst', true]];
}

/**
 * What a ride opened by its address draws with when the player was never asked for a level: Balanced, since Auto stopped
 * many first rides for seconds. For the ride alone and never saved, so the menu still asks (ui/qualityScreen.js).
 */
export function unaskedLevel(settings, starting) {
  if (settings.renderQuality !== SETTINGS.renderQuality.default) return settings;
  return firstAnswers(settings, { quality: 'balanced', operation: settings.operation }, starting).reduce((all, [key, value]) => withSetting(all, key, value), settings);
}

/** The trip's settings after the player changed one: a graphics one shows at once, on its own, whatever another tab saved. */
export const tripAfter = (trip, settings, key) => (GRAPHICS_KEYS.includes(key) ? withSetting(trip, key, settings[key]) : trip);

/** The settings a running trip goes by: these, with the graphics it began with. */
export const drivenWith = (settings, trip) => ({ ...settings, ...Object.fromEntries(GRAPHICS_KEYS.map((key) => [key, trip[key]])) });

/** window.localStorage, or null where the browser blocks it. */
export function browserStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/**
 * Push the settings into the running sim. The volume and mute go to the sound in
 * menus.js (syncSound).
 * @param {object} settings
 * @param {{run: object, cameras: object, renderer: object, grade: object}} sim
 */
export function applySettings(settings, { run, cameras, renderer, grade, quality }) {
  run.limits = settings.limits;
  run.train.leverNotchS = settings.handleTravel ? HANDLE_TRAVEL.notchS : 0;
  if (grade.on !== settings.grade) grade.toggle();
  grade.strength = settings.gradeStrength;
  grade.effects.bloom = settings.bloom;
  grade.effects.vignette = settings.vignette;
  grade.effects.dither = settings.dither;

  cameras.setFov(settings.fovDeg);

  applyQuality(settings, { renderer, quality, grade });

  // models.js reads this every frame. The tunnel and station pieces are cut in
  // about 250 m lengths, so the shortest distance still shows the next piece.
  MODELS.showAheadM = settings.drawDistanceM;
  // The HUD's scale is set by the HUD itself (ui/hudFit.js), from wantedHudScale.
}

/** The pixels drawn and the lighting effects of the chosen graphics quality. */
export function applyQuality(settings, { renderer, quality, grade }) {
  const ratio = quality.configure(settings.renderQuality, window.devicePixelRatio, settings.renderScale, settings.frameRate);
  setCanvasRatio(renderer, quality.canvasRatio);
  grade.pixelRatio = ratio;
  grade.setEffectsLevel(quality.effects); // ambient occlusion and the sun's shadows
}

/** Make the canvas anew when its pixel ratio changes. Auto changes only the picture drawn in it (grade.js pixelRatio). */
function setCanvasRatio(renderer, pixelRatio) {
  if (Math.abs(renderer.getPixelRatio() - pixelRatio) <= 0.01) return;
  renderer.setPixelRatio(pixelRatio);
  // scene.js and grade.js size their buffers on resize, so ask them to.
  window.dispatchEvent(new Event('resize'));
}

/**
 * The HUD scale a window asks for. The HUD was laid out on a 1440 x 810 window; it grows and
 * shrinks with the window so it stays on the cab's pillars, and the HUD size setting multiplies
 * that. The HUD then takes the largest scale up to this at which no panels meet (ui/hudFit.js).
 */
export function wantedHudScale(hudScale, width, height) {
  const fit = Math.min(HUD_FIT.max, Math.max(HUD_FIT.min, Math.min(width / 1440, height / 810)));
  return hudScale * fit;
}

/**
 * Strength from the URL: ?grade=0 is off, ?grade=0.6 is 60%, no parameter is the default.
 * @param {URLSearchParams} params
 */
export function gradeStrengthFromUrl(params) {
  if (!params.has('grade')) return GRADE.strength;
  const value = Number(params.get('grade'));
  return Number.isFinite(value) ? Math.min(Math.max(value, 0), 1) : GRADE.strength;
}
