// Automatic train operation (ATO): the train drives itself, the way BART trains
// normally run with the operator supervising. Each step it picks an effort from -1
// (full service brake) to +1 (full power), which the train follows at its jerk limit.
//
//   - It holds a little under the cab speed command (ATC.regulateBelow), coasting when
//     it drifts over and braking only when well over, as BART's on-board ATC does
//     ("brake if train is above commanded speed, allow coasting").
//   - It brakes at ATC.brakeRate to meet a lower command where that command starts.
//   - The programmed station stop brakes at the same rate to the stopping mark, closing the
//     loop on the distance left, so it stops within a few centimetres of the mark. The brake
//     builds no faster than the jerk limit, so the distance that takes is counted in: without
//     it, a short creep onto the mark (a train placed a metre short) ran up to 6 m past it.
// The margin and the rate are BART's published figures (config.js PERFORMANCE). Pure, so node tests it.
import { ATC, G, TRAIN } from './config.js';
import { resistanceAccel } from './train.js';

const LOOK_AHEAD_M = 1500; // farther than a stop from 80 mph at ATC.brakeRate
const BRAKE_ONSET = 0.95; // starts braking when the rate needed reaches this share of ATC.brakeRate
const KEEP_BRAKING = 0.7; // once slowing for a lower command, keeps at it while the rate needed is above this share
const OVER_BEFORE_BRAKING = 0.5; // m/s over the target before it brakes rather than coasts...
const OVER_SHARE = 0.6; // ...but never more than this share of how far under the command it aims, so a downgrade cannot push it over
const HOLD_BELOW = 0.05; // m/s; slower than this with the mark under STOP_WITHIN away, it holds the brake
const STOP_WITHIN = 0.05; // m; this close to the mark it does not creep on
// Once braking for the stop, it keeps at it while the rate needed is above this share of
// ATC.brakeRate. Lower, braking for a lower command near a station became one long, slow stop.
const KEEP_STOPPING = 0.8;
// A stop in progress ends when the rate needed falls under this share: a driver braked early and
// left the train slow and well short. It then moves up to the mark instead of crawling there.
// An undisturbed stop needs no less than 0.37 of it, in its last centimetres.
const STOPPED_EARLY = 0.25;
// Holding speed close to a station, it coasts rather than power up for a few seconds only to
// brake for the stop: when the stop's braking would begin within this many seconds,
// it aims NEAR_TARGET under its usual speed. BART's ATC: "brake if train is above commanded speed, allow coasting".
const COAST_BEFORE_STOP_S = 20;
const NEAR_TARGET = 2 * 0.44704; // m/s (2 mph)
const HOLD = Object.freeze({ demand: -1, state: 'Holding', target: 0 });

/**
 * Metres to a stop from speed v (m/s) and acceleration a (m/s², negative when braking), when
 * the braking builds at the jerk limit (TRAIN.jerk) up to `rate` (m/s²) and then holds there.
 */
export function stoppingDistance(v, a, rate) {
  const jerk = TRAIN.jerk;
  const swing = Math.max(0, (a + rate) / jerk); // seconds for the acceleration to swing round to -rate
  const stopsAt = (a + Math.sqrt(a * a + 2 * jerk * v)) / jerk; // when v + a t - jerk t² / 2 reaches 0
  const t = Math.min(swing, stopsAt);
  const travelled = v * t + (a * t * t) / 2 - (jerk * t ** 3) / 6;
  if (stopsAt <= swing) return travelled;
  const left = v + a * swing - (jerk * swing * swing) / 2;
  return travelled + (left * left) / (2 * rate);
}

/**
 * The highest speed (m/s) from which a train still stops within `distance` metres, its brake
 * building at the jerk limit from its acceleration now, `a` (m/s², negative when braking), up to
 * `rate`: stoppingDistance(v, a, rate) = distance solved for v. A train under power counts as
 * coasting. With t the seconds the brake still needs to build up and u the speed left then, that
 * distance is u² / 2rate + u t - a t² / 2 + jerk t³ / 3, a quadratic in u.
 */
export function stoppingSpeed(distance, rate, a = 0) {
  const { jerk } = TRAIN;
  const from = Math.min(0, Math.max(a, -rate));
  const t = (from + rate) / jerk;
  const afterBuildUp = Math.max(0, distance) + (from * t * t) / 2 - (jerk * t ** 3) / 3;
  const u = Math.sqrt(Math.max(0, (rate * t) ** 2 + 2 * rate * afterBuildUp)) - rate * t;
  return Math.max(0, u - from * t + (jerk * t * t) / 2);
}

/** The braking rate (m/s²) that, built up at the jerk limit, stops the train in `distance` metres. */
function stopRate(v, a, distance) {
  let low = 0.01;
  let high = TRAIN.brakeService;
  if (stoppingDistance(v, a, high) >= distance) return high;
  for (let i = 0; i < 24; i++) {
    const mid = (low + high) / 2;
    if (stoppingDistance(v, a, mid) > distance) low = mid;
    else high = mid;
  }
  return high;
}

// Gravity's share of a slowing down on this grade (m/s²): an upgrade helps, a downgrade holds it back.
const slopeHelp = (track, s) => G * track.grade(s, TRAIN.lengthM);

// The rate a slowing down is planned at. On a steep downgrade full service brake cannot reach
// ATC.brakeRate (Daly City southbound, -2.8%), so it is the rate the brake can still reach there.
const plannedRate = (slope) => Math.min(ATC.brakeRate, (TRAIN.brakeService + slope) * BRAKE_ONSET);

/**
 * The braking rate (m/s²) that brings the train down to `speed` within `distance` metres; 0 when it
 * needs no brake. While the power winds down and the brake builds at the jerk limit the train still
 * runs on, so that is counted first: pulling away at full power toward a lower command, the train
 * used to pass into it up to 0.7 mph too fast. `rate` is the one the brake builds up to.
 */
function slowingRate(v, a, speed, distance, rate) {
  const steady = v > speed ? (v ** 2 - speed ** 2) / (2 * distance) : 0;
  const swing = Math.max(0, (a + rate) / TRAIN.jerk); // seconds until the brake has built up
  const then = v + a * swing - (TRAIN.jerk * swing * swing) / 2;
  if (then <= speed) return steady;
  const left = distance - (v * swing + (a * swing * swing) / 2 - (TRAIN.jerk * swing ** 3) / 6);
  return left > 0 ? Math.max(steady, (then ** 2 - speed ** 2) / (2 * left)) : TRAIN.brakeService;
}

/**
 * The brake a programmed stop toStop metres ahead needs now, as a demand from -1 to 0, or null
 * while it is too early to brake for it. It begins once a stop at ATC.brakeRate, after the brake
 * has built up, would only just reach the mark, then brakes at whatever rate stops the train on it.
 * @param {{s: number, v: number, a?: number, effort: number}} train
 * @param {object} track from createTrack
 * @param {number} toStop
 * @param {boolean} stopping it had already begun last step: a stop once begun runs to the mark,
 *   unless the driver has slowed the train far more than the stop needs (STOPPED_EARLY)
 * @param {number} [needed] a harder rate something else needs (m/s²)
 */
export function programmedStop(train, track, toStop, stopping, needed = 0) {
  const { s, v } = train;
  if (!(v > 0)) return null;
  const a = train.a ?? 0;
  const rate = stopRate(v, a, toStop);
  // Gravity on the grade is part of the braking: a downgrade (Daly City southbound, -2.8%) needs more
  // brake for the same rate and an upgrade (Daly City northbound, +2.3%) less. Without it the
  // train stopped up to 5 m past the mark downhill, or short uphill and crept on for half a
  // minute.
  const slope = slopeHelp(track, s);
  const planRate = plannedRate(slope);
  const begun = stopping && rate >= planRate * STOPPED_EARLY;
  if (!begun && stoppingDistance(v, a, planRate) < toStop && !(train.effort < 0 && rate >= planRate * KEEP_STOPPING)) return null;
  return -Math.min(1, Math.max(0, Math.max(rate, needed) - slope) / TRAIN.brakeService);
}

/**
 * What lies ahead before the stop: the speed to aim for now, which the stop and every lower command
 * ahead cap, and the lower command that needs the hardest braking, { needed, speed } (needed 0 for none).
 */
function commandsToMeet({ s, v, a = 0 }, track, toStop, below, rate) {
  const reach = (speed, distance) => Math.sqrt(speed ** 2 + 2 * rate * distance);
  let target = Math.min(Math.max(0, track.speedCommandAt(s) - below), ATC.runsAtMost, reach(0, toStop));
  let worst = { needed: 0, speed: 0 };
  for (const { s0, command } of track.commandsAhead(s, Math.min(LOOK_AHEAD_M, toStop))) {
    const distance = Math.max(s0 - s, 0.01);
    const speed = Math.max(0, command - below);
    target = Math.min(target, reach(speed, distance));
    const needed = slowingRate(v, a, speed, distance, rate);
    if (needed > worst.needed) worst = { needed, speed };
  }
  return { target, worst };
}

/**
 * The effort automatic train operation asks for now.
 * @param {{s: number, v: number, effort: number}} train
 * @param {object} track from createTrack
 * @param {number | null} stopAt where the front of the train should stop next, or null to hold
 * @param {number} [below] how far under the speed command it holds (m/s)
 * @param {boolean} [stopping] it was already making the programmed stop last step. A stop once
 *   begun runs to the mark: near the end the rate needed falls below the brake's threshold, and
 *   without this it let go, coasted a moment and braked again, so the cab flickered between
 *   "Station stop" and "Coasting"
 * @returns {{demand: number, state: string, target: number}} target is the speed it is aiming for (m/s)
 */
export function atoDemand(train, track, stopAt, below = ATC.regulateBelow, stopping = false) {
  if (stopAt == null) return HOLD;
  const { s, v } = train;
  const toStop = stopAt - s;
  if (toStop < STOP_WITHIN && v < HOLD_BELOW) return HOLD;
  const braking = train.effort < 0;

  if (toStop <= 0) return { demand: -1, state: 'Station stop', target: 0 };

  const a = train.a ?? 0;
  const slope = slopeHelp(track, s);
  const rate = plannedRate(slope);
  const { target, worst } = commandsToMeet(train, track, toStop, below, rate);

  // The station stop, or harder if a lower command before the mark needs it.
  const brake = programmedStop(train, track, toStop, stopping, worst.needed);
  if (brake !== null) return { demand: brake, state: 'Station stop', target: 0 };
  // Releasing the brake takes time at the jerk limit, and the train keeps slowing meanwhile by
  // a² / (2 jerk). It lets go that much early so it settles on the lower command instead of
  // dipping under it and powering back up.
  const slowsWhileReleasing = braking && a < 0 ? (a * a) / (2 * TRAIN.jerk) : 0;
  if (worst.needed > 0 && braking && v - worst.speed <= slowsWhileReleasing) {
    return { demand: 0, state: 'Coasting', target: worst.speed };
  }
  // A light brake that only holds the speed on a downgrade is not yet slowing for the command ahead.
  const slowing = braking && a < -rate / 2;
  if (worst.needed >= rate * (slowing ? KEEP_BRAKING : BRAKE_ONSET)) {
    // Gravity and the running resistance do their part. Leaving them out, it braked a little too hard, found
    // it needed less, let go and braked again, many times a second.
    const demand = -Math.min(1, Math.max(0, worst.needed - slope - resistanceAccel(v)) / TRAIN.brakeService);
    return { demand, state: 'Braking', target: worst.speed };
  }
  const tooFast = target + Math.min(OVER_BEFORE_BRAKING, below * OVER_SHARE);
  if (v > tooFast && v - target > slowsWhileReleasing) {
    const demand = -Math.min(0.5, (v - tooFast) / ATC.fullPowerBelow);
    return { demand, state: demand < 0 ? 'Braking' : 'Coasting', target };
  }
  if (v > target) return { demand: 0, state: 'Coasting', target };
  // Close to the stop it aims NEAR_TARGET lower, so it coasts down to there rather than power up
  // only to brake; the power still grows smoothly from nothing below that.
  const untilStopBraking = toStop - stoppingDistance(v, a, ATC.brakeRate);
  const aim = untilStopBraking < v * COAST_BEFORE_STOP_S ? target - NEAR_TARGET : target;
  if (v >= aim) return { demand: 0, state: 'Coasting', target };
  const demand = Math.min(1, (aim - v) / ATC.fullPowerBelow);
  return { demand, state: demand > 0.95 ? 'Accelerating' : 'Cruising', target };
}
