// The ride in the cab view: how the operator's view moves with the train, so the train
// feels heavy. cameras.js applies what this works out; the numbers and their sources are in
// config.js RIDE.
//
//   lean    On a curve the car body rolls outward on its air springs by the unbalanced part of
//           the sideways acceleration: the speed's v²/R less what the track's superelevation
//           (cant) takes up. The curvature is measured from centerline.json; the cant is worked
//           out from it and the speed limit by the transit design rules the line was built to
//           (the track model itself is built flat, so the car stays square to the rails).
//           The lean is held at the most unbalance the line is designed for (RIDE.maxUnbalanceM).
//   pitch   The operator's head rocks back as the train pulls away and forward as it brakes,
//           follows the train's acceleration (which the jerk limit already smooths), and
//           settles with a small overshoot. The car body's own pitch is too small to see.
//   jolts   Each wheel of the lead car that runs over a switch shakes the cab, at the real
//           switches mapped in sections.json (landmarks of type "switch"). wheelsOver() is the
//           one place that decides when a wheel is over a switch, so the sound can click at
//           exactly the same moments.
//   start   The head rocks back a little as the couplers take up their slack when the train
//           starts from a stop (train.startCount, which the sound can follow too).
//
// Every motion is a damped spring, so nothing moves instantly and everything settles.
// No three.js or DOM here, so node can test it (test/ride.test.js). step() runs every frame
// and allocates nothing.
import { G, RIDE } from './config.js';

const MAX_SPRING_STEP_S = 1 / 120; // a long frame is stepped in pieces this short, so the springs stay stable
const TELEPORT_M = 50; // a jump further than this in one frame (a restart, ?s=) shakes nothing
const MAX_JOLT_SCALE = 1.5; // jolts grow with speed up to this many times their size at RIDE.joltRefSpeed
const MAX_FELT = (G * RIDE.maxUnbalanceM) / RIDE.railSpacingM; // m/s², the most unbalance the line is built for

/** A damped spring's state: x its position, v its rate. */
export function createSpring() {
  return { x: 0, v: 0 };
}

/**
 * Move a spring dt seconds toward target, as a mass on a spring with a damper would.
 * @param {{x: number, v: number}} spring changed in place
 * @param {number} hz natural frequency
 * @param {number} damping share of critical damping (1 never overshoots)
 */
export function stepSpring(spring, target, dt, hz, damping) {
  const w = 2 * Math.PI * hz;
  const steps = Math.ceil(dt / MAX_SPRING_STEP_S);
  const h = dt / steps;
  for (let i = 0; i < steps; i++) {
    spring.v += (-w * w * (spring.x - target) - 2 * damping * w * spring.v) * h;
    spring.x += spring.v * h;
  }
}

/** Give a resting spring a knock that swings it out to about `peak` before it settles. */
function kickSpring(spring, peak, hz) {
  spring.v += peak * 2 * Math.PI * hz;
}

/**
 * Signed curvature (1/m) at every centerline point, positive where the track turns left, from
 * the change of heading over spanM (audio/route.js measures the radius the same way).
 * @param {number[][]} points centerline.json points: [s, east, north, up]
 */
export function signedCurvature(points, spanM = RIDE.curveSpanM) {
  const n = points.length;
  const step = points[1][0] - points[0][0];
  const half = Math.max(1, Math.round(spanM / step / 2));
  const heading = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const a = points[Math.max(i - 1, 0)];
    const b = points[Math.min(i + 1, n - 1)];
    heading[i] = Math.atan2(b[2] - a[2], b[1] - a[1]);
    // Unwrap so a heading crossing ±180° does not look like a sharp turn.
    if (i > 0) heading[i] -= 2 * Math.PI * Math.round((heading[i] - heading[i - 1]) / (2 * Math.PI));
  }
  const curvature = new Float64Array(n);
  for (let i = half; i < n - half; i++) {
    curvature[i] = (heading[i + half] - heading[i - half]) / (points[i + half][0] - points[i - half][0]);
  }
  return curvature;
}

/**
 * The superelevation a curve was built with (metres the outer rail stands above the inner):
 * the equilibrium cant for its design speed, none for a slight curve, capped (config.js RIDE, [UMTA]).
 * @param {number} curvature 1/m, either sign
 * @param {number} designSpeed m/s, the speed limit there
 */
export function designCant(curvature, designSpeed) {
  const equilibrium = (RIDE.railSpacingM * designSpeed * designSpeed * Math.abs(curvature)) / G;
  return equilibrium <= RIDE.minCantM ? 0 : Math.min(equilibrium, RIDE.maxCantM);
}

/**
 * The sideways acceleration a rider feels, m/s², positive to the right: the curve's v²/R less
 * the share the cant takes up. Slower than the design speed on a canted curve it is negative
 * (toward the inside).
 */
export function feltSideways(speed, curvature, cantM) {
  return speed * speed * curvature - (Math.sign(curvature) * G * cantM) / RIDE.railSpacingM;
}

/**
 * The switches the train runs over, from sections.json landmarks, with the way each one
 * shoves the wheels: away from the side the other rails join from (assumption).
 * @returns {{s: number, away: number}[]} sorted by s; away is +1 for right, -1 for left
 */
export function switchSpots(sections) {
  return (sections?.landmarks ?? [])
    .filter((l) => l.type === 'switch' && Number.isFinite(l.s))
    .map((l) => ({ s: l.s, away: l.side === 'right' ? -1 : 1 }))
    .sort((a, b) => a.s - b.s);
}

/**
 * Which of the lead car's wheels ran over a switch while its front moved from prevS to s.
 * Writes into out (no allocation): weight, the sum of RIDE.axleWeights of those wheels (0 when
 * none), and sway, the same weighted by each switch's shove. The sound can call this with the
 * same arguments to click when the picture jolts.
 * @param {{s: number, away: number}[]} spots from switchSpots
 * @param {{weight: number, sway: number}} out
 * @param {number[]} [axles] metres behind the nose (default RIDE.axlesBehindNoseM)
 * @param {number[]} [weights] how hard each is felt (default RIDE.axleWeights)
 */
export function wheelsOver(prevS, s, spots, out, axles = RIDE.axlesBehindNoseM, weights = RIDE.axleWeights) {
  out.weight = 0;
  out.sway = 0;
  if (s <= prevS || s - prevS > TELEPORT_M) return out;
  for (let i = 0; i < spots.length; i++) {
    for (let j = 0; j < axles.length; j++) {
      const at = spots[i].s + axles[j]; // the front's arclength when this wheel is on the switch
      if (prevS < at && at <= s) {
        out.weight += weights[j];
        out.sway += weights[j] * spots[i].away;
      }
    }
  }
  return out;
}

/**
 * @param {object} track from createTrack (limitAt gives each curve's design speed)
 * @param {{points: number[][]}} centerline centerline.json
 * @param {object | null} sections sections.json, for the switches
 * @param {{strength?: () => number}} [options] strength: Settings > Cab motion, 0 still to 1.5
 */
export function createRide(track, centerline, sections, { strength = () => 1 } = {}) {
  const { points } = centerline;
  const first = points[0][0];
  const step = points[1][0] - points[0][0];
  const curvature = signedCurvature(points);
  const cant = curvature.map((k, i) => designCant(k, track.limitAt(points[i][0])));
  const spots = switchSpots(sections);
  const frontTruck = (RIDE.axlesBehindNoseM[0] + RIDE.axlesBehindNoseM[1]) / 2;
  const rearTruck = (RIDE.axlesBehindNoseM[2] + RIDE.axlesBehindNoseM[3]) / 2;

  const roll = createSpring();
  const pitch = createSpring();
  const heave = createSpring();
  const sway = createSpring();
  const hit = { weight: 0, sway: 0 };
  let lastS = null;
  let lastStarts = 0;

  function feltAt(s, speed) {
    const i = Math.min(Math.max(Math.round((s - first) / step), 0), curvature.length - 1);
    return feltSideways(speed, curvature[i], cant[i]);
  }

  const ride = {
    // What cameras.js applies, already scaled by the strength setting. Radians and metres.
    roll: 0, // car body roll, positive with its top to the right
    pitch: 0, // head pitch, positive looking up
    surge: 0, // head forward, metres
    heave: 0, // up, metres
    sway: 0, // right, metres
    jolts: 0, // wheels over switches so far (a count, for checks)
    /** The sideways acceleration felt at s at a speed (m/s², right positive), for checks. */
    feltAt,

    /**
     * Advance the ride by dt seconds of the train's motion.
     * @param {{s: number, v: number, a: number, startCount?: number}} train
     */
    step(train, dt) {
      if (lastS === null) lastS = train.s;
      if (dt <= 0) return;
      const jolt = Math.min(train.v / RIDE.joltRefSpeed, MAX_JOLT_SCALE);
      wheelsOver(lastS, train.s, spots, hit);
      lastS = train.s;
      if (hit.weight > 0) {
        ride.jolts += 1;
        kickSpring(heave, -RIDE.joltM * jolt * hit.weight, RIDE.joltHz);
        kickSpring(sway, RIDE.joltM * jolt * hit.sway, RIDE.joltHz);
        kickSpring(pitch, -RIDE.joltNodRad * jolt * hit.weight, RIDE.bodyHz);
      }
      if ((train.startCount ?? 0) !== lastStarts) {
        lastStarts = train.startCount;
        kickSpring(pitch, RIDE.startNudgeRad, RIDE.bodyHz);
      }

      const felt = (feltAt(train.s - frontTruck, train.v) + feltAt(train.s - rearTruck, train.v)) / 2;
      const held = Math.max(-MAX_FELT, Math.min(MAX_FELT, felt));
      stepSpring(roll, (RIDE.flexibility * held) / G, dt, RIDE.bodyHz, RIDE.bodyDamping);
      stepSpring(pitch, RIDE.headPitchPerMs2 * train.a, dt, RIDE.bodyHz, RIDE.bodyDamping);
      stepSpring(heave, 0, dt, RIDE.joltHz, RIDE.joltDamping);
      stepSpring(sway, 0, dt, RIDE.joltHz, RIDE.joltDamping);

      const k = Math.max(0, strength());
      ride.roll = roll.x * k;
      ride.pitch = pitch.x * k;
      ride.surge = -RIDE.headPivotM * ride.pitch;
      ride.heave = heave.x * k;
      ride.sway = sway.x * k;
    },
  };
  return ride;
}
