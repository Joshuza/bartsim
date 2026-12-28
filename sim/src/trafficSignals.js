// When a crossing's lights are green, yellow and red. Worked out from the clock alone, so the lamps
// (streetSignals.js) and the cars (trafficFlow.js) always agree without telling each other.
//
// A crossing has turns: one street's traffic, both ways together, then the other's, and a third where more
// than two ways meet. Few turns on a fixed 60 to 90 s round is what NACTO advises for city streets
// (https://nacto.org/publication/urban-street-design-guide/intersection-design-elements/traffic-signals/signal-cycle-lengths/).

// Yellow by the speed posted, in miles an hour: California MUTCD table 4D-101(CA)
// (https://roundabout-tech.github.io/mutcd-docs/ca/part-4d-design-features-of-traffic-control-signals/).
const YELLOW_S = [[25, 3.6], [30, 3.7], [35, 4.1], [40, 4.4], [Infinity, 4.8]];
export const ALL_RED_S = 1.5; // everyone waits while the crossing clears (ASSUMED; 1 to 2 s is usual)
export const ROUND_S = 75;
const MAIN_WEIGHT = 1.4; // the busier street's green is this much longer than the others' (ASSUMED)

/** The seconds of yellow on a street with this speed limit. */
export const yellowS = (mph) => YELLOW_S.find(([limit]) => mph <= limit)[1];

/**
 * The moments in a crossing's round, in seconds, when a turn's green, yellow and red begin.
 * @param {{ offsetS: number, mph?: number, turns?: number }} crossing @param {number} turn from 0, the busier street
 */
export function timesOf({ offsetS, mph = 30, turns = 2 }, turn) {
  const yellow = yellowS(mph);
  const each = (ROUND_S - turns * (yellow + ALL_RED_S)) / (MAIN_WEIGHT + turns - 1);
  const start = offsetS + (turn === 0 ? 0 : (MAIN_WEIGHT + turn - 1) * each + turn * (yellow + ALL_RED_S));
  const lasts = turn === 0 ? MAIN_WEIGHT * each : each;
  return { green: start % ROUND_S, yellow: (start + lasts) % ROUND_S, red: (start + lasts + yellow) % ROUND_S };
}

const since = (timeS, moment) => (((timeS - moment) % ROUND_S) + ROUND_S) % ROUND_S;

/** 'green', 'yellow' or 'red', from what timesOf gives for a turn. */
export function lampAt(times, timeS) {
  const into = since(timeS, times.green);
  if (into < since(times.yellow, times.green)) return 'green';
  return into < since(times.red, times.green) ? 'yellow' : 'red';
}
