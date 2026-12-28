// The train as a point mass on a line: position s (front of train) and speed v,
// with the Fleet of the Future's traction and brakes (figures and sources in config.js PERFORMANCE).
// The driver's handle, or the automatic train operation (ato.js), asks for an effort
// from -1 (full service brake) to +1 (full power); the train follows it no faster than
// the jerk limit allows its acceleration to change, as the real propulsion control does.
// The handle itself has travel (config.js HANDLE_TRAVEL): `handle` is the notch the driver is
// moving it to, `lever` where it actually is, and the train answers the notch the lever is in.
// Runs every frame, so it changes the train object in place.
import { G, HANDLE_NOTCHES, TRAIN } from './config.js';

export function createTrain(s) {
  return {
    s, // metres along the centerline, front of the train
    v: 0, // m/s
    a: 0, // m/s², for the HUD
    handle: -HANDLE_NOTCHES, // -N full service brake, 0 coast, +N full power: the notch asked for
    lever: -HANDLE_NOTCHES, // where the handle actually is on its way there, in notches (not whole)
    leverNotchS: 0, // seconds the handle takes per notch; 0 jumps at once (Settings > "The lever takes time to move" sets it)
    startCount: 0, // times the train has started moving from a stop: the sound and ride.js follow it
    // What the automatic train operation asks for, -1..1, or null when the handle drives.
    autoDemand: null,
    effort: -1, // what the train is actually applying, -1..1, follows the demand at the jerk limit
    // How the braking is shared, each 0..1 of full service: the electric (regenerative)
    // brake does it at speed, the friction brakes take over below TRAIN.electricBrakeFadeSpeed.
    brakeElectric: 0,
    brakeFriction: 1,
    emergency: false,
    penalty: false,
  };
}

/** Full-power acceleration at speed v, before resistance: constant, then constant power, then falling off. */
export function tractionAccel(v) {
  if (v >= TRAIN.maxSpeed) return 0;
  const speed = Math.max(v, 0.1);
  return TRAIN.accelMax * Math.min(1, TRAIN.baseSpeed / speed) * Math.min(1, TRAIN.naturalSpeed / speed);
}

export function resistanceAccel(v) {
  return TRAIN.resistC0 + TRAIN.resistC2 * v * v;
}

/** The notch the handle is in now: the nearest one to where it is on its travel. */
export function leverNotch(train) {
  return Math.round(train.lever);
}

/** Move the handle toward the notch asked for, one notch per leverNotchS seconds. */
export function stepLever(train, dt) {
  const travel = train.leverNotchS > 0 ? dt / train.leverNotchS : Infinity;
  train.lever += Math.max(-travel, Math.min(travel, train.handle - train.lever));
}

/** The effort the train is asked for: the handle, or the automatic train operation. */
function demandOf(train) {
  return train.autoDemand ?? leverNotch(train) / HANDLE_NOTCHES;
}

/** Share the braking between the electric and friction brakes. */
function blendBrakes(train, braking) {
  const electricShare = Math.min(1, train.v / TRAIN.electricBrakeFadeSpeed);
  train.brakeElectric = train.v > 0 ? braking * electricShare : 0;
  train.brakeFriction = train.emergency ? 1 : braking - train.brakeElectric;
}

/**
 * Advance the train by dt seconds.
 * @param {ReturnType<typeof createTrain>} train
 * @param {number} grade rise over run under the train, positive uphill
 * @param {number} dt seconds
 * @param {boolean} tractionLocked true while the doors are open or closing
 */
export function stepTrain(train, grade, dt, tractionLocked = false) {
  stepLever(train, dt);
  let target = Math.max(-1, Math.min(1, demandOf(train)));
  if (tractionLocked) target = Math.min(target, 0);
  if (train.penalty || train.emergency) target = -1;

  // Standing, the brake holds the train without decelerating it, so releasing it is felt
  // as no jerk at all: power can start building at once instead of after the brake has
  // wound down from full service (1.5 s at the jerk limit).
  if (train.v <= 0 && target >= 0 && train.effort < 0) train.effort = 0;
  // The jerk limit is on acceleration, so the effort changes as fast as that allows: at
  // speed, where full power gives less acceleration (tractionAccel), it can change faster.
  const accelPerEffort = train.effort > 0 || (train.effort === 0 && target > 0) ? tractionAccel(train.v) : TRAIN.brakeService;
  const maxChange = (TRAIN.jerk / Math.max(accelPerEffort, 0.1)) * dt;
  train.effort += Math.max(-maxChange, Math.min(maxChange, target - train.effort));

  let drive = train.effort > 0 ? train.effort * tractionAccel(train.v) : train.effort * TRAIN.brakeService;
  if (train.emergency) drive = -TRAIN.brakeEmergency; // emergency brake skips the jerk limit
  blendBrakes(train, train.emergency ? 1 : Math.max(0, -train.effort));

  // Simplification: a stopped train holds itself until power overcomes the grade.
  // It never rolls back.
  if (train.v <= 0) {
    const start = drive - G * grade - TRAIN.resistC0;
    if (drive <= 0 || start <= 0) {
      train.v = 0;
      train.a = 0;
      return;
    }
  }

  const a = drive - resistanceAccel(train.v) - G * grade;
  const v = Math.max(0, train.v + a * dt);
  if (train.v <= 0 && v > 0) train.startCount += 1;
  train.s += ((train.v + v) / 2) * dt;
  train.a = v > 0 ? a : 0;
  train.v = v;
}
