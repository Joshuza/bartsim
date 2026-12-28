// The light outside by the trip's clock: where the sun stands, how strong and what colour its light
// is, how bright the sky is, and whether the lamps are on.
//
// The sun's place comes from NOAA's formula (https://gml.noaa.gov/grad/solcalc/solareqns.PDF) for the middle
// of the line on Friday 6 March 2026, in standard time. That is the day whose sun at 3 pm stands nearest the
// one the sim has had all along, which matches BART's Cab Cam films (DAYLIGHT in config.js). What is left
// between the two, about 13 degrees, is turned out of the way, so at 15:00 the sun stands exactly there.
//
// The strength and colour of the light follow from the sun's height (LOOKS), the same in the morning as in the
// evening. While the sun is up by HELD_UP or more, they are those of config.js: the afternoon as it was.
import { DAYLIGHT } from './config.js';

const DAY_OF_YEAR = 65;
const LATITUDE = 37.8;
const LONGITUDE = -122.3;
const ZONE_H = -8;
const FILM_HOUR = 15; // the hour of config.js's sunDirection
const STEP_S = 20; // the sun moves in steps this long, a twelfth of a degree, so shadows do not crawl every frame
const DEGREE = Math.PI / 180;

/** From this height up (degrees) the light is config.js's own. */
export const HELD_UP = 26;

/**
 * The light by the sun's height in degrees, from high to low; between two rows it is mixed.
 * sun, sky: the strength of the sun's and the sky's light, 1 as in the afternoon. view: of the sky as seen.
 * warm: the sun's colour. haze: the colour far things fade into. All colours are linear.
 * lamps: how bright the lamps look, which grows as the eye gets used to the dark. By eye, against the photos named in README.md.
 */
export const LOOKS = [
  { up: HELD_UP, sun: 1, sky: 1, view: 1, warm: [1, 0.947, 0.871], haze: [0.552, 0.694, 0.823], lamps: 0 },
  { up: 14, sun: 0.9, sky: 0.95, view: 0.95, warm: [1, 0.84, 0.66], haze: [0.6, 0.65, 0.66], lamps: 0 },
  { up: 6, sun: 0.62, sky: 0.8, view: 0.8, warm: [1, 0.62, 0.34], haze: [0.62, 0.52, 0.38], lamps: 0 },
  { up: 1, sun: 0.22, sky: 0.8, view: 0.78, warm: [1, 0.42, 0.16], haze: [0.44, 0.32, 0.24], lamps: 0.1 },
  { up: -0.8, sun: 0, sky: 0.8, view: 0.75, warm: [1, 0.35, 0.12], haze: [0.3, 0.25, 0.25], lamps: 0.3 },
  { up: -4, sun: 0, sky: 0.34, view: 0.3, warm: [1, 0.35, 0.12], haze: [0.1, 0.09, 0.12], lamps: 0.65 },
  { up: -8, sun: 0, sky: 0.12, view: 0.12, warm: [1, 0.35, 0.12], haze: [0.04, 0.036, 0.05], lamps: 1 },
  { up: -13, sun: 0, sky: 0.05, view: 0.05, warm: [1, 0.35, 0.12], haze: [0.017, 0.0158, 0.0178], lamps: 1 },
];

const mix = (a, b, t) => (Array.isArray(a) ? a.map((v, i) => mix(v, b[i], t)) : a + (b - a) * t);

/** The sun at an hour of that day: the unit vector toward it, x east, y up, z south. */
export function sunAt(hour) {
  const year = ((2 * Math.PI) / 365) * (DAY_OF_YEAR - 1 + (hour - 12) / 24);
  const equationOfTimeMin = 229.18 * (0.000075 + 0.001868 * Math.cos(year) - 0.032077 * Math.sin(year) - 0.014615 * Math.cos(2 * year) - 0.040849 * Math.sin(2 * year));
  const declination = 0.006918 - 0.399912 * Math.cos(year) + 0.070257 * Math.sin(year) - 0.006758 * Math.cos(2 * year)
    + 0.000907 * Math.sin(2 * year) - 0.002697 * Math.cos(3 * year) + 0.00148 * Math.sin(3 * year);
  const solarMin = hour * 60 + equationOfTimeMin + 4 * LONGITUDE - 60 * ZONE_H;
  const turn = (solarMin / 4 - 180) * DEGREE;
  const latitude = LATITUDE * DEGREE;
  const up = Math.sin(latitude) * Math.sin(declination) + Math.cos(latitude) * Math.cos(declination) * Math.cos(turn);
  const north = Math.cos(latitude) * Math.sin(declination) - Math.sin(latitude) * Math.cos(declination) * Math.cos(turn);
  return [-Math.cos(declination) * Math.sin(turn), up, -north];
}

const heightOf = (v) => Math.asin(v[1] / Math.hypot(...v)) / DEGREE;
const bearingOf = (v) => Math.atan2(v[2], v[0]) / DEGREE;
const FILM_SUN = DAYLIGHT.sunDirection;
const OFF_UP = heightOf(FILM_SUN) - heightOf(sunAt(FILM_HOUR));
const OFF_BEARING = bearingOf(FILM_SUN) - bearingOf(sunAt(FILM_HOUR));

/** The sun's height and bearing (from east toward south), in degrees, at a clock time in seconds. */
export function sunPlace(timeS) {
  const hour = (((timeS / 3600) % 24) + 24) % 24;
  const real = sunAt(hour);
  const share = Math.max(0, 1 - Math.abs(hour - FILM_HOUR) / 2.5); // how much of the difference at 15:00 is left
  return { up: heightOf(real) + share * OFF_UP, bearing: bearingOf(real) + share * OFF_BEARING };
}

/** The light for a height of the sun: a row of LOOKS, or a mix of two. */
export function lookAt(up) {
  if (up >= HELD_UP) return LOOKS[0];
  const next = LOOKS.findIndex((row) => row.up <= up);
  if (next < 0) return LOOKS.at(-1);
  const [a, b] = [LOOKS[next - 1], LOOKS[next]];
  const t = (a.up - up) / (a.up - b.up);
  return Object.fromEntries(Object.keys(a).map((key) => [key, mix(a[key], b[key], t)]));
}

let lastStep = NaN;
let lastDay = null;

/**
 * The light outside at a time of day. It is worked out once a STEP_S: within a step every call gets the same answer, so
 * the callers that ask every frame make no new objects. Read it; never change it.
 * @param {number} timeS seconds since midnight
 * @returns {{up: number, direction: number[]} & typeof LOOKS[0]} direction: the unit vector toward the sun
 */
export function dayAt(timeS) {
  const step = Math.round(timeS / STEP_S);
  if (step === lastStep) return lastDay;
  const { up, bearing } = sunPlace(step * STEP_S);
  const level = Math.cos(up * DEGREE);
  lastStep = step;
  lastDay = { ...lookAt(up), up, direction: [level * Math.cos(bearing * DEGREE), Math.sin(up * DEGREE), level * Math.sin(bearing * DEGREE)] };
  return lastDay;
}

/** "17:30" in seconds since midnight. */
export const clockS = (text) => text.split(':').reduce((sum, part, i) => sum + Number(part) * [3600, 60, 1][i], 0);
