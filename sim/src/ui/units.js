// Numbers as the player reads them: speed, distance and time in the units chosen in
// the settings ("imperial": mph and feet, "metric": km/h and metres). The sim works
// in metres and metres per second throughout; only the screen converts.
// No DOM here, so node can test it (test/ui.test.js).
import { KMH, MPH } from '../config.js';

const FOOT_M = 0.3048;

/** Speed as a whole number in the player's unit, with the unit's label. */
export function speedIn(units, metresPerSecond) {
  return units === 'metric'
    ? { value: Math.round(metresPerSecond / KMH), unit: 'km/h' }
    : { value: Math.round(metresPerSecond / MPH), unit: 'mph' };
}

/** A distance such as "350 ft", "0.4 mi", "120 m" or "1.2 km". */
export function distanceIn(units, metres) {
  const m = Math.abs(metres);
  if (units === 'metric') return m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`;
  const feet = m / FOOT_M;
  return feet >= 1000 ? `${(m / 1609.344).toFixed(1)} mi` : `${Math.round(feet)} ft`;
}

/** A distance rounded to 50 ft or 10 m, for a figure read while it runs down: "900 ft", "0.3 mi". */
export function roundDistanceIn(units, metres) {
  const step = units === 'metric' ? 10 : 50 * FOOT_M;
  return distanceIn(units, Math.max(step, Math.round(metres / step) * step));
}

/** A short distance with one decimal, for stop accuracy: "1.4 m" or "4.6 ft". */
export function preciseDistanceIn(units, metres) {
  const m = Math.abs(metres);
  return units === 'metric' ? `${m.toFixed(1)} m` : `${(m / FOOT_M).toFixed(1)} ft`;
}

/** A distance from a stopping mark, for the sign, the gauge and the strip alike: tenths only in the last 10 m, where they matter. */
export function stopDistanceIn(units, metres) {
  return Math.abs(metres) < 10 ? preciseDistanceIn(units, metres) : distanceIn(units, metres);
}

/** The time to the next stop. Never m:ss, which reads as a time of day. */
export function timeToGo(seconds) {
  return seconds < 60 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

/** Seconds as m:ss. */
export function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
