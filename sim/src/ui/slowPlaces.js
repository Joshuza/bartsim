// The places that hold a train to a low limit for long, and what they are called. The HUD names them beside the
// limit, with how far it still holds and what comes after, so a low limit does not look stuck.
// `at` is a point in the slow stretch on the forward line's arclength; where the stretch begins and ends comes from the
// centerline's own speed limits, for either direction.
export const SLOW_PLACES = [
  // Two levels of junctions and a curve of 200 m radius. The real limit is 18 mph all through it (BART SCOA report, Arup 2013,
  // PDF p. 20); for play the sim holds it only on the tightest curve, about 230 m, at 36 before and after (pipeline/red_line_speeds.py
  // WYE_GAMEPLAY).
  // A proper name, as BART writes it there and in the Cab Cam's caption; the other two are descriptions.
  { name: 'Oakland Wye', at: 21542 },
  // The curve at the south end of the station, 300 m in radius.
  { name: 'Daly City curve', at: -2848 },
  // The aerial curve between the airport and San Bruno, 340 m in radius.
  { name: 'SFO wye', at: -14738 },
];

/**
 * The slow place the train is in: its name, the metres of it left, and the limit after it in m/s; null elsewhere.
 * @param {object} track from createTrack
 * @param {number} s the front of the train
 */
export function slowPlace(track, s) {
  const span = track.limitSpan(s);
  if (!span) return null;
  const ends = [span.s0, span.s1].map((end) => track.modelS(end));
  const place = SLOW_PLACES.find(({ at }) => at > Math.min(...ends) && at < Math.max(...ends));
  return place ? { name: place.name, leftM: span.s1 - s, next: track.speedCommandAt(span.s1) } : null;
}
