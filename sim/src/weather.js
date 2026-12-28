// The weather of a trip, chosen on Play: Clear, Cloudy, Fog, Rain, Storm, or Live, today's from the
// National Weather Service. What each looks like out of doors: how much sun and sky light there is, how grey and how
// thick the haze is and how hard it rains. Tunnels and the stations underground keep their
// own light. No three.js or DOM here, so node tests it (test/weather.test.js); environment.js applies it.
//
// Sources:
//   fog is visibility under 1 km, mist 1 km or more (WMO, https://cloudatlas.wmo.int/en/fog-compared-with-mist.html);
//   dense fog a quarter mile, about 400 m (NWS, https://www.weather.gov/safety/fog-ww);
//   in summer the coast west of the line gets over 14 hours of fog and low cloud a day, inland places 2 or less (USGS,
//   https://www.usgs.gov/news/state-news-release/new-california-fog-maps-reveal-pictures-planning);
//   the Mission is San Francisco's least foggy part (https://climates.com/USA/PDF/CA022USA.pdf);
//   KOAK reported mist at 8047 m on 20 December 2026 (api.weather.gov).
import { CAR } from './config.js';

export const WEATHER_KINDS = ['clear', 'cloudy', 'fog', 'rain', 'storm', 'live'];

// The two stations of the National Weather Service with full reports near the line: San Francisco airport for San
// Francisco and the Peninsula, Oakland airport for the East Bay. Richmond and Berkeley have none (weather_research.md).
export const LIVE_STATIONS = { west: 'KSFO', east: 'KOAK' };
const LIVE_PLACES = { KSFO: 'SFO', KOAK: 'Oakland airport' };
/** The line under the weather on Play until the report is in. */
export const LIVE_HINT = "Live: today's real weather at SFO and Oakland.";
/**
 * The line under the weather on Play: what Live is right now.
 * @param {Awaited<ReturnType<typeof fetchLive>> | undefined | typeof LIVE_LATE} live undefined while the report is on its way, LIVE_LATE once it is slow
 * @param {string} units 'imperial' or 'metric'
 */
export function liveHint(live, units) {
  if (live === undefined) return LIVE_HINT;
  // Both short enough for one line at the panel's narrowest, so the controls above do not jump when they come.
  if (live === LIVE_LATE) return 'No answer yet. Clear for now.';
  if (!live) return 'No live weather. Clear for now.';
  const degrees = live.tempC == null ? '' : `, ${units === 'metric' ? `${Math.round(live.tempC)}°C` : `${Math.round(live.tempC * 1.8 + 32)}°F`}`;
  return `Live now: ${live.text}${degrees}`;
}
/** The note at the start of a trip on Live: what it found, that it found nothing, or that it was too late. */
export const liveNotice = (live) => {
  if (live?.text) return `Live: ${live.text}`;
  return live === LIVE_LATE ? 'Live weather came too late. Clear instead.' : 'Live weather could not be reached. Clear instead.';
};
/** Each kind as the Play screen and the live note name it. */
export const WEATHER_WORDS = { clear: 'Clear', cloudy: 'Cloudy', fog: 'Fog', rain: 'Rain', storm: 'Storm', live: 'Live' };
const LIVE_URL = (station) => `https://api.weather.gov/stations/${station}/observations?limit=8`;
// weather.gov sometimes takes longer than a trip waits (once over 6 s for KOAK). The request is kept
// that long, so an answer that comes while the player is still choosing is shown on Play and used by the trip.
export const LIVE_GIVE_UP_MS = 30000;
/** How long Play waits before it says Live is Clear for now, and how long a trip waits for the report: its loading's length. */
export const LIVE_WAIT_MS = 6000;
/** Play's word for a report still on its way after LIVE_WAIT_MS. */
export const LIVE_LATE = 'late';
/** The report if it is in within ms, else LIVE_LATE: the trip goes Clear and says why, while the request itself goes on. */
export const liveWithin = (report, ms = LIVE_WAIT_MS) => Promise.race([report, new Promise((done) => setTimeout(() => done(LIVE_LATE), ms))]);

// How much of the fog each station gets, 1 by the ocean to 0 inland. ESTIMATES from the sources above: the line west of
// the Bay (the Peninsula, Colma and Daly City, under the San Bruno Gap) is in the thick of it, the Mission less, the
// East Bay least, thinning north from Oakland.
const FOG_SHARE = {
  Millbrae: 0.9,
  'San Francisco International Airport': 0.9,
  'San Bruno': 1,
  'South San Francisco': 1,
  Colma: 1,
  'Daly City': 1,
  'Balboa Park': 0.95,
  'Glen Park': 0.9,
  '24th Street / Mission': 0.75,
  '16th Street / Mission': 0.75,
  'Civic Center / UN Plaza': 0.8,
  'Powell Street': 0.8,
  'Montgomery Street': 0.8,
  Embarcadero: 0.8,
  'West Oakland': 0.55,
  '12th Street / Oakland City Center': 0.4,
  '19th Street Oakland': 0.35,
  MacArthur: 0.3,
  Ashby: 0.25,
  'Downtown Berkeley': 0.2,
  'North Berkeley': 0.2,
  'El Cerrito Plaza': 0.15,
  'El Cerrito Del Norte': 0.15,
  Richmond: 0.2,
};
const UNKNOWN_SHARE = 0.5;
const FOG_VISIBILITY_M = { thick: 250, thin: 8000 }; // under dense fog's 400 m by the ocean; mist as KOAK saw it inland

// Each look: sun and sky are shares of the day's (dayTime.js); grey how far the haze turns to a grey of its own
// brightness, times lift; hazeNearM and hazeFarM where the haze starts and where it hides everything; overcast 1 for a
// sky of cloud; rain how hard it rains, 0 to 1; wet how far the open air's surfaces are soaked, 0 to 1 (placeLight.js); wind how far the rain slants, 0 to 1; dropMps how fast its drops fall.
// Drops fall at about 4 m/s at 1 mm across, 6.5 at 2 mm, 8 at 3 mm and 8.8 at 4 mm, and heavier rain has bigger drops (Gunn
// and Kinzer, "The terminal velocity of fall for water droplets in stagnant air", Journal of Meteorology 6, 1949,
// https://doi.org/10.1175/1520-0469(1949)006%3C0243:TTVOFF%3E2.0.CO;2). Rain is drawn with drops of about 2 mm, a storm's of 4.
// lampGlow: how far the city's lamps light the fog at night, 0 to 1. halo: how wide and bright the glow round each lamp and
// headlight is, 0 to 1 (grade.js halo): the droplets scatter their light, broad in thick fog (Daly City in fog, 2022-09-25,
// reddit.com/r/bayarea/comments/xnsu7x: the signs and red lamps glow a good way round), less through rain.
// Chosen by eye against photos of the Bay Area in each weather, except where a figure is given.
const CLEAR = { sun: 1, sky: 1, grey: 0, lift: 1, hazeNearM: 80, hazeFarM: 9000, overcast: 0, rain: 0, wet: 0, wind: 0, dropMps: 0, halo: 0 }; // config.js DAYLIGHT
const LOOKS = {
  clear: CLEAR,
  // The marine layer: a low grey deck with no sun, the hills under it still seen.
  cloudy: { ...CLEAR, sun: 0.04, sky: 1.35, grey: 0.85, lift: 0.95, hazeNearM: 60, hazeFarM: 7000, overcast: 1 },
  fog: { ...CLEAR, sun: 0.03, sky: 1.4, grey: 0.95, lift: 1.1, hazeNearM: 0, overcast: 1, lampGlow: 1, halo: 1 }, // its far end and glow by place, lookOf
  // Rain hides the far hills; a storm's heavy rain closes in to about 1.5 km.
  rain: { ...CLEAR, sun: 0.02, sky: 1.0, grey: 0.9, lift: 0.75, hazeNearM: 20, hazeFarM: 3500, overcast: 1, rain: 0.5, wet: 0.7, wind: 0.2, dropMps: 6.5, halo: 0.35 },
  storm: { ...CLEAR, sun: 0, sky: 0.65, grey: 0.95, lift: 0.55, hazeNearM: 0, hazeFarM: 1500, overcast: 1, rain: 1, wet: 1, wind: 0.7, dropMps: 8.8, halo: 0.6 },
};

/**
 * What a kind of weather looks like at a place with this share of the fog (fogShareAt).
 * @param {string} kind one of WEATHER_KINDS but 'live' (fetchLive gives what Live is today)
 * @param {number} fogShare 0 to 1
 */
export function lookOf(kind, fogShare) {
  const look = LOOKS[kind] ?? CLEAR;
  if (kind !== 'fog') return look;
  const { thick, thin } = FOG_VISIBILITY_M;
  const visibilityM = thin * (thick / thin) ** Math.min(1, Math.max(0, fogShare));
  // the haze hides all but a little at the visibility, and thick fog holds more of the lamps' light than mist
  const thickness = Math.min(1, Math.max(0, fogShare));
  return { ...look, visibilityM, hazeFarM: visibilityM * 1.05, lampGlow: look.lampGlow * thickness, halo: look.halo * thickness };
}

// At night fog is lit by the city's lamps: a warm grey, not the black of a clear night (Daly City in fog, 2022-09-25,
// reddit.com/r/bayarea/comments/xnsu7x). Linear, by eye.
const FOG_GLOW = [0.085, 0.075, 0.062];

/**
 * The day (dayTime.js dayAt) under the weather: less sun, other sky light, the haze greyer. A new object; Clear gives an equal one.
 * @param {{sun: number, sky: number, haze: number[]}} now
 */
export function weathered(now, look) {
  const [r, g, b] = now.haze;
  const grey = (0.2126 * r + 0.7152 * g + 0.0722 * b) * look.lift;
  const glow = (look.lampGlow ?? 0) * (now.lamps ?? 0);
  const haze = now.haze.map((c, i) => c + (grey - c) * look.grey + glow * FOG_GLOW[i]);
  return { ...now, sun: now.sun * look.sun, sky: now.sky * look.sky, haze };
}

/**
 * How much of the fog there is at s along the line: each station's share, and between two stations a blend of theirs.
 * @param {{name: string, s_center: number}[]} stations in the order of s_center
 * @param {number} s
 */
export function fogShareAt(stations, s) {
  const share = (station) => FOG_SHARE[station.name] ?? UNKNOWN_SHARE;
  const next = stations.findIndex((st) => st.s_center > s);
  if (next === 0) return share(stations[0]);
  if (next < 0) return share(stations.at(-1));
  const [a, b] = [stations[next - 1], stations[next]];
  const t = (s - a.s_center) / (b.s_center - a.s_center);
  return share(a) + (share(b) - share(a)) * t;
}

const FOG_STEPS = 100; // the fog's share is taken in hundredths: the look changes no more often than that

/**
 * The look at s along the line, for one kind of weather: one object for each hundredth of the fog's share, made once.
 * @param {string} kind
 * @param {{name: string, s_center: number}[]} stations
 * @returns {(s: number) => object}
 */
export function weatherAlong(kind, stations) {
  if (kind !== 'fog') {
    const look = lookOf(kind, 0);
    return () => look;
  }
  const looks = new Map();
  return (s) => {
    const step = Math.round(fogShareAt(stations, s) * FOG_STEPS);
    if (!looks.has(step)) looks.set(step, lookOf('fog', step / FOG_STEPS));
    return looks.get(step);
  };
}

// The East Bay's stations, which Oakland airport's reports speak for.
const EAST_BAY = new Set(['West Oakland', '12th Street / Oakland City Center', '19th Street Oakland', 'MacArthur', 'Ashby', 'Downtown Berkeley', 'North Berkeley', 'El Cerrito Plaza', 'El Cerrito Del Norte', 'Richmond']);

/** The station of the National Weather Service whose report Live takes for a trip from this station. */
export const liveStationFor = (stationName) => (EAST_BAY.has(stationName) ? LIVE_STATIONS.east : LIVE_STATIONS.west);

const RAIN = /rain|drizzle|showers/;
const STORM_GUST_KMH = 60; // a gale's gusts; SFO's mean wind is 17 km/h (weather_research.md)
const FOG_UNDER_M = 1000; // WMO
const LOW_CLOUD = new Set(['BKN', 'OVC']); // broken or overcast: more than half the sky

/**
 * The choice an observation of the National Weather Service makes (api.weather.gov, one feature of /observations), or
 * null when it says nothing usable.
 */
export function kindFromObservation(observation) {
  const p = observation?.properties;
  if (!p) return null;
  const weather = (p.presentWeather ?? []).map((w) => `${w.intensity ?? ''} ${w.weather ?? ''}`);
  const raining = weather.some((w) => RAIN.test(w));
  const heavy = weather.some((w) => w.startsWith('heavy') && RAIN.test(w));
  if (weather.some((w) => w.includes('thunderstorm')) || (raining && (heavy || (p.windGust?.value ?? 0) >= STORM_GUST_KMH))) return 'storm';
  if (raining) return 'rain';
  if ((p.visibility?.value ?? Infinity) < FOG_UNDER_M || weather.some((w) => / fog$/.test(w))) return 'fog';
  if ((p.cloudLayers ?? []).some((layer) => LOW_CLOUD.has(layer.amount)) || weather.some((w) => w.includes('fog_mist'))) return 'cloudy';
  return 'clear';
}

/**
 * Today's weather at one of LIVE_STATIONS: the newest hourly report (the five-minute ones leave out the rain and the
 * wind, weather_research.md), else the newest of any. Null when the service cannot be reached or says nothing usable.
 * @param {string} station
 * @param {typeof fetch} [get]
 * @returns {Promise<{kind: string, text: string, tempC: number | null} | null>}
 */
export async function fetchLive(station, get = fetch) {
  try {
    const response = await get(LIVE_URL(station), { headers: { Accept: 'application/geo+json' }, signal: AbortSignal.timeout(LIVE_GIVE_UP_MS) });
    if (!response.ok) throw new Error(`${station} answered ${response.status}`);
    const { features = [] } = await response.json();
    const report = features.find((f) => f.properties?.rawMessage) ?? features[0];
    const kind = kindFromObservation(report);
    return kind && { kind, text: `${WEATHER_WORDS[kind].toLowerCase()} at ${LIVE_PLACES[station] ?? station}`, tempC: report.properties.temperature?.value ?? null };
  } catch (error) {
    console.warn(`Live weather from ${station} could not be had`, error);
    return null;
  }
}

const LIVE_KEPT_MS = 10 * 60e3; // the stations report every five minutes to an hour
const LIVE_RETRY_MS = 30e3;
const lastLive = new Map(); // station -> { at, keepMs, report }

/** fetchLive, asked once for Play and the ride after it, so the trip has the weather Play named. */
export function liveNow(station, get = fetch, now = Date.now()) {
  const last = lastLive.get(station);
  if (last && now - last.at < last.keepMs) return last.report;
  const entry = { at: now, keepMs: LIVE_KEPT_MS, report: fetchLive(station, get) };
  entry.report.then((live) => live || (entry.keepMs = LIVE_RETRY_MS));
  lastLive.set(station, entry);
  return entry.report;
}

// The operator's wiper (the car's cab_wiper, blender/fotf_d_nose.py WIPER: its pivot at the top of the pane, 0.87 m right
// of the middle and 2.88 m over the rail). Photos show one wiper, on the operator's pane only (weather_research.md).
// Drivers run a train's wipers only when it rains hard enough, since they judder and squeak on a pane that is barely wet
// (railforums.co.uk/threads/are-windscreen-wipers-on-trains-any-good.258809), and rail wipers have slow and fast settings
// (Knorr-Bremse, US 10351104). So in rain it makes one slow wipe now and then, and only in a storm wipes without a break,
// still slowly. A wipe is about 23 a minute, inside the 10 to 55 of a road vehicle's low setting (EU 1008/2010
// Annex III); no railway figure was found. How far it sweeps and how long it rests are GUESSES: about 70 degrees, and 9 s.
// Where it turns and how far is each train's own (trains.js car.wiper).
//
// A motor turns the arm through a crank, so the blade is not driven at one speed: it starts gently, is fastest near
// the middle, slows into the end of the stroke, stands a moment while the rubber tips over, and comes back a little slower
// with its fastest point later. Each stroke is half a cosine wave, bent a little by `skew`; a skew of 1 is an even crank.
export const WIPER = {
  out: { startS: 0, lastsS: 1.12, skew: 0.92 },
  back: { startS: 1.25, lastsS: 1.32, skew: 1.1 }, // 0.13 s after the first stroke ends
  wipeS: 2.57, // both strokes and the moment between them
  restS: { rain: 9, storm: 0.12 },
  uneven: 1.4, // in rain a wipe sets off up to this many seconds late, so they do not tick like a clock
  judderRad: 0.004, // the rubber catches a little on a pane that is not very wet
};

/** How far across the pane a stroke has gone, 0 to 1, when this share of its time has passed. */
const strokeAt = (share, skew) => (1 - Math.cos(Math.PI * Math.min(1, Math.max(0, share)) ** skew)) / 2;
/** The share of a stroke's time after which it has gone this far: strokeAt the other way round. */
const strokeWhen = (gone, skew) => (Math.acos(1 - 2 * Math.min(1, Math.max(0, gone))) / Math.PI) ** (1 / skew);

/** When, in seconds after a wipe sets off, the blade passes a place this far across its sweep (0 to 1), going out and coming back. */
export const wiperPasses = (across) => [
  WIPER.out.startS + WIPER.out.lastsS * strokeWhen(across, WIPER.out.skew),
  WIPER.back.startS + WIPER.back.lastsS * strokeWhen(1 - across, WIPER.back.skew),
];

/** Each stroke's start, fastest moment and end, in seconds after the wipe sets off: what its sound follows. */
export const WIPER_STROKES = [WIPER.out, WIPER.back].map(({ startS, lastsS, skew }) => ({ startS, peakS: startS + lastsS * 0.5 ** (1 / skew), endS: startS + lastsS }));

/** How long one wipe and the rest after it take, in seconds, or 0 when the wiper rests. */
export const wiperCycleS = (look) => (look.rain ? WIPER.wipeS + (look.rain >= 1 ? WIPER.restS.storm : WIPER.restS.rain) : 0);

/**
 * Which wipe it is at t seconds into the trip: how long ago the last one set off, and how long ago the one before it did.
 * Worked out from the time alone, so the blade, the cleared glass and the sound agree.
 * @returns {{sinceS: number, beforeS: number, cycleS: number} | null} null when the wiper rests
 */
export function wiperAt(t, look) {
  const cycleS = wiperCycleS(look);
  if (!cycleS) return null;
  const late = (n) => (look.rain >= 1 ? 0 : WIPER.uneven * ((((n * 0.618034) % 1) + 1) % 1));
  const starts = (n) => n * cycleS + late(n);
  let n = Math.floor(t / cycleS);
  if (starts(n) > t) n--;
  return { sinceS: t - starts(n), beforeS: t - starts(n - 1), cycleS };
}

/** How far across its sweep the blade is, 0 to 1, this long after a wipe set off. */
export function wiperAcross(sinceS) {
  const { out, back } = WIPER;
  if (sinceS < back.startS) return strokeAt((sinceS - out.startS) / out.lastsS, out.skew);
  return 1 - strokeAt((sinceS - back.startS) / back.lastsS, back.skew);
}

/** The blade's angle from where it rests, in radians: wiperAcross with the rubber's judder where it is fast, none in a storm. */
export function wiperTurn(sinceS, sweepRad, rain) {
  const across = wiperAcross(sinceS);
  const judder = rain >= 1 ? 0 : WIPER.judderRad * 4 * across * (1 - across) * Math.sin(sinceS * 75);
  return sweepRad * across + judder;
}

/** How far the wiper has turned from where it rests, in radians, at t seconds into the trip. */
export function wiperAngle(t, look) {
  const wipe = wiperAt(t, look);
  return wipe ? wiperTurn(wipe.sinceS, CAR.wiper.sweepRad, look.rain) : 0;
}
