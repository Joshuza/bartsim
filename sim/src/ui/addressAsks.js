// What the page's address asks for (?train=legacy, ?cars=6, ?weather=rain, ?time=17:30, ?mode=auto, ?limits=1, ?people=0,
// ?grade=0.6). These are starting values: Play and Settings show them, and one the player then changes by hand is gone from
// the address too, so neither this trip nor Restart, Reload or Try again brings it back. A value the game does not know
// counts as not there, as with a number that is none (urlNumber.js).
import { OTHER_TRAINS } from '../config.js';
import { OPERATIONS } from '../operation.js';
import { parseTimeOfDay } from '../otherTrainsSchedule.js';
import { familyOf, TRAINS } from '../trains.js';
import { WEATHER_KINDS } from '../weather.js';
import { gradeStrengthFromUrl, SETTINGS } from './settings.js';

/** The listed time nearest one in the address, for Play to show; the trip still leaves at the address's own (game.js). */
function nearestTime(text) {
  const awayS = (time) => Math.abs(parseTimeOfDay(time) - parseTimeOfDay(text));
  return OTHER_TRAINS.times.reduce((best, time) => (awayS(time) < awayS(best) ? time : best));
}

const isTrain = (id) => Object.hasOwn(TRAINS, id);
const isTime = (text) => parseTimeOfDay(text) !== null;
const isOn = (text) => text !== '0';
// Each part of the address: the settings it starts, and which values it can have.
const ASKS = {
  train: { known: isTrain, settings: (id) => ({ train: familyOf(id) }) },
  cars: { known: (cars) => SETTINGS.cars.options.includes(cars), settings: (cars) => ({ cars }) },
  weather: { known: (kind) => WEATHER_KINDS.includes(kind), settings: (weather) => ({ weather }) },
  time: { known: isTime, settings: (time) => ({ serviceTime: nearestTime(time) }) },
  mode: { known: (mode) => OPERATIONS.includes(mode), settings: (operation) => ({ operation }) },
  limits: { known: () => true, settings: (text) => ({ limits: isOn(text) }) },
  people: { known: () => true, settings: (text) => ({ people: isOn(text) }) },
  grade: {
    known: () => true,
    settings: (text) => {
      const gradeStrength = gradeStrengthFromUrl(new URLSearchParams({ grade: text }));
      return { gradeStrength, grade: gradeStrength > 0 };
    },
  },
};
const PART_OF = { serviceTime: 'time', operation: 'mode', gradeStrength: 'grade' }; // where the address has another name for a setting

/**
 * The settings the address starts this visit with. Takes the values it does not know out of params.
 * @param {URLSearchParams} params
 */
export function addressAsks(params) {
  const asked = {};
  for (const [part, { known, settings }] of Object.entries(ASKS)) {
    if (!params.has(part)) continue;
    if (known(params.get(part))) Object.assign(asked, settings(params.get(part)));
    else params.delete(part);
  }
  return asked;
}

/**
 * Take out of params what the address asked for a setting the player has now chosen by hand.
 * @returns {boolean} whether there was anything
 */
export function dropAsked(params, setting) {
  const part = PART_OF[setting] ?? setting;
  if (!Object.hasOwn(ASKS, part) || !params.has(part)) return false;
  params.delete(part);
  return true;
}
