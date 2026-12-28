// Visitor counts with Google Analytics 4. With no measurement id nothing is loaded and nothing is counted.
//
// Also off on a development computer, for automated browsers, for anyone whose browser asks not to be tracked, and with
// the switch under Settings, Privacy. Never any advertising: Google signals and ad personalization are always off, and in Europe
// nothing is stored on the visitor's computer. The privacy page (../privacy/index.html) says all of this to players, so
// change it when anything here changes.
//
// This file imports nothing: the game bundles it, and the phone page and the pages about the game load it as it is.
// Google's own pages: https://developers.google.com/tag-platform/security/guides/consent and .../guides/privacy

/** From Google Analytics, Admin, Data streams: G- and ten characters. Empty here, so nothing is counted; the live site sets its own. */
export const MEASUREMENT_ID = '';

const SETTINGS_KEY = 'bartsim.settings'; // ui/settings.js STORAGE_KEY
// The European Economic Area, the United Kingdom and Switzerland, where storing anything needs a yes first.
const ASK_FIRST = 'AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IS IT LI LV LT LU MT NL NO PL PT RO SK SI ES SE GB CH'.split(' ');
const NO_ADS = { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' };
const LOCAL = /^(localhost|127\.|10\.|192\.168\.|\[|$)|\.local$/;
const LONGEST_MESSAGE = 100; // Google cuts a value there
const MOST_ERRORS = 5; // a fault in every frame is told once, not sixty times a second

let send = null; // Google's own function, while visits are counted
let started = null; // the id, once Google's file has been asked for

/** Whether this browser may be counted at all, whatever the player chose. */
export function mayCount({ location, navigator, doNotTrack }) {
  const asksNotToBe = navigator.doNotTrack === '1' || doNotTrack === '1' || navigator.globalPrivacyControl === true;
  return !LOCAL.test(location.hostname) && !navigator.webdriver && !asksNotToBe;
}

/** The switch in Settings, read from where the game keeps it, for the pages that do not load the game. */
export function switchedOn(page = globalThis) {
  try {
    return JSON.parse(page.localStorage.getItem(SETTINGS_KEY))?.analytics !== false;
  } catch {
    return true; // nothing kept, or no storage: as Settings starts
  }
}

/** The same switch, on the privacy page. */
export function keepChoice(on, where = {}) {
  const { page = globalThis } = where;
  try {
    // A record without answeredFirst is an old player's (ui/settings.js loadSettings), and this may be somebody's first visit.
    const kept = JSON.parse(page.localStorage.getItem(SETTINGS_KEY)) ?? { answeredFirst: false };
    page.localStorage.setItem(SETTINGS_KEY, JSON.stringify({ ...kept, analytics: on }));
  } catch (error) {
    console.warn('The choice could not be saved, so it holds for this page only', error);
  }
  setCounting(on, where);
}

function load(id, page) {
  page.dataLayer = page.dataLayer ?? [];
  const gtag = function () {
    page.dataLayer.push(arguments); // Google's file reads the arguments object itself, not an array of it
  };
  gtag('consent', 'default', { ...NO_ADS, analytics_storage: 'granted' });
  gtag('consent', 'default', { ...NO_ADS, analytics_storage: 'denied', region: ASK_FIRST });
  gtag('js', new Date());
  gtag('config', id, {
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
    page_location: page.location.origin + page.location.pathname, // the trip and the settings in an address stay here
    page_referrer: page.document.referrer.match(/^[a-z-]+:\/\/[^/]+/)?.[0] ?? '', // and in the page before's: its site is enough
  });
  page.document.head.append(Object.assign(page.document.createElement('script'), { async: true, src: `https://www.googletagmanager.com/gtag/js?id=${id}` }));
  return gtag;
}

/** Take away what Google kept in this browser. */
function forget(id, { document, location }) {
  const parts = location.hostname.split('.');
  for (const name of ['_ga', `_ga_${id.replace(/^G-/, '')}`]) {
    for (let at = 0; at < parts.length - 1; at++) document.cookie = `${name}=; Max-Age=0; path=/; domain=${parts.slice(at).join('.')}`;
  }
}

/** Start or stop counting, as the switch in Settings says. */
export function setCounting(on, { id = MEASUREMENT_ID, page = globalThis } = {}) {
  if (!id || !mayCount(page) || on === Boolean(send)) return;
  page[`ga-disable-${id}`] = !on; // Google's own switch
  if (on) {
    started ??= { id, gtag: load(id, page) };
    send = started.gtag;
  } else {
    send = null;
    forget(id, page);
  }
}

/** Count something that happened. The details are numbers and names of the game's own, nothing about the player. */
export const count = (event, details) => send?.('event', event, details);

/** An error's words, without the addresses in it. */
export const errorWords = (error) => String(error?.message ?? error).replace(/\b(?:https?|blob|file):\S+/g, '(address)').slice(0, LONGEST_MESSAGE);

/** Count errors nobody caught. */
export function countErrors(page = globalThis) {
  let told = 0;
  const tell = (error) => {
    if (error && told++ < MOST_ERRORS) count('game_error', { message: errorWords(error) }); // "error" is a name Google keeps for itself
  };
  page.addEventListener('error', (event) => tell(event.error));
  page.addEventListener('unhandledrejection', (event) => tell(event.reason));
}

/**
 * Count one trip: its start now, each station it stops at, and its end once, at the last stop or when the player leaves.
 * @param {{direction: string, from: string}} trip
 * @param {{train: string, operation: string, renderQuality: string}} settings
 */
export function countTrip(trip, settings) {
  count('trip_start', {
    start_station: trip.from, direction: trip.direction, train: settings.train, driving_mode: settings.operation, quality: settings.renderQuality,
  });
  let stops = 0;
  let over = false;
  const follow = ({ results }) => {
    const made = results.filter(({ status }) => status === 'ok').length;
    if (made > stops) count('station_reached', { number: (stops = made) });
  };
  return {
    follow,
    end(run) {
      if (over) return;
      over = true;
      follow(run);
      count('trip_end', { stops, minutes: Math.round((run.endedS ?? run.clock) / 60) });
    },
  };
}

/** Show what is said about the counts, and the switch, where visits are counted at all. */
export function showChoice({ id = MEASUREMENT_ID, page = globalThis } = {}) {
  if (id) for (const part of page.document.querySelectorAll('[data-analytics]')) part.hidden = false;
}

/** For a page without the game: count the visit. */
export function countVisit(where = {}) {
  showChoice(where);
  setCounting(switchedOn(where.page), where);
}
