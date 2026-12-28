// Where each car of a train stands on the track, and how far its couplers swivel to meet.
//
// A rail car rides on two trucks, so on a curve its body is the chord between the two truck
// centres and its ends overhang the outside of the curve. Placing each car by one chord from
// coupler face to coupler face (as car.js once did) put the trucks off the rails on curves, and
// the lead car, which rode on the track's tangent at its nose, swung its tail off the next car's
// nose. Here every car stands with both trucks on the rails, and each car behind the first is
// slid along the track until its front coupler face is level with the rear face of the car ahead.
// Where the curvature changes, two faces can then still be a few centimetres apart sideways; a
// real coupler swivels about its draft gear to take that up (BART's cars have Dellner couplers,
// Wikipedia, "Bay Area Rapid Transit rolling stock"), so each of the two couplers swings half way.
// test/consist.test.js checks that the faces meet within 2 cm and the trucks sit on the rails.
//
// The car's measurements come from the car models themselves (car.js reads their truck and
// coupler nodes), so a rebuilt model is followed. No three.js here, so node can test it.
//
// A car's frame is the glTF one: +Z toward its own front, +Y up, +X its left, origin where the
// model has it (the D car's nose face, the E car's front coupler face). A "turned" car runs
// backward, as the D car at the tail and some middle cars do (xEndAhead).

const SOLVE_STEPS = 6; // the fixed-point steps below converge to well under a millimetre in 3 or 4,
const SOLVED_M = 1e-6; // and stop once a step moves the car less than this

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const addScaled = (a, b, k) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const length = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => a.map((v) => v / length(a));
// A car's +X (its left) for a +Z of `forward`, as three.js's lookAt builds it: up cross forward.
const leftOf = (forward) => unit([forward[2], 0, -forward[0]]);

/**
 * The car's measurements along its own Z, from its model.
 * @typedef {{frontCouplerZ: number, frontTruckZ: number, rearTruckZ: number, rearCouplerZ: number}} CarSpec
 */

/**
 * Which way a car's nose points (not scaled to 1): the chord over span metres of track with the nose in
 * its middle, so the small corners between the centerline's points, 2 m apart, do not jerk the cab
 * Near buffers the chord stops at the end of the track, where a line that reverses folds back.
 */
export function noseDirection(track, sNose, span) {
  const ahead = Math.min(sNose + span / 2, Math.max(track.endAhead(sNose), sNose));
  return sub(track.at(ahead), track.at(sNose - span / 2));
}

/**
 * The point at s, going straight on before the line's first point. Ten legacy cars leaving Millbrae reach 6 m behind it, onto
 * the tail track. track.at stops there, which pushed the last car 1.5 m into the one ahead.
 */
function railAt(track, s, out = [0, 0, 0]) {
  const point = track.at(s, out);
  const beforeM = track.start - s; // NaN on a track that names no start
  if (!(beforeM > 0)) return point;
  const on = track.at(track.start + 1, [0, 0, 0]);
  for (let k = 0; k < 3; k++) point[k] -= (on[k] - point[k]) * beforeM;
  return point;
}

const tried = [0, 0, 0]; // where standCar tries the other truck, filled again each time: every train near is placed every frame

/** One car with its forward truck (along the train) at arclength `a` and its other truck on the track a truck span away. */
function standCar(track, a, spec, turned) {
  const span = spec.frontTruckZ - spec.rearTruckZ;
  const frontTruck = railAt(track, a);
  let b = a - span; // the chord is never longer than the track between its ends, so start short
  for (let i = 0; i < SOLVE_STEPS; i++) {
    const there = railAt(track, b, tried);
    const dx = frontTruck[0] - there[0], dy = frontTruck[1] - there[1], dz = frontTruck[2] - there[2];
    const shortBy = span - Math.sqrt(dx * dx + dy * dy + dz * dz);
    b -= shortBy;
    if (Math.abs(shortBy) < SOLVED_M) break;
  }
  const rearTruck = railAt(track, b);
  const dir = unit(sub(frontTruck, rearTruck)); // the train's direction along this car
  const forward = turned ? dir.map((v) => -v) : dir; // the model's +Z
  // The overhang from each truck to the coupler face beyond it, toward the train's front and back.
  const frontOverhang = turned ? spec.rearTruckZ - spec.rearCouplerZ : spec.frontCouplerZ - spec.frontTruckZ;
  const backOverhang = turned ? spec.frontCouplerZ - spec.frontTruckZ : spec.rearTruckZ - spec.rearCouplerZ;
  return {
    origin: addScaled(turned ? rearTruck : frontTruck, forward, -spec.frontTruckZ),
    forward,
    dir,
    frontTruck,
    rearTruck,
    frontFace: addScaled(frontTruck, dir, frontOverhang),
    backFace: addScaled(rearTruck, dir, -backOverhang),
    frontOverhang,
    backOverhang,
    sRear: b,
    // How far each of the model's couplers swings sideways at its face, along the car's +X.
    frontCouplerShiftM: 0,
    rearCouplerShiftM: 0,
  };
}

// A middle car has an X end and a Y end and stands in a train either way round. Of nine joints between cars
// on our photos four are X to Y, three Y to Y and two X to X (blender/fotf_fittings.py); this order gives a
// train of ten four, two and three. Which way each real car stands changes from train to train.
const X_END_AHEAD = [false, true, false, false, true, true, false, true];

/** Whether the middle car at place i of a train (1 = right behind the lead car) has its X end ahead. */
export const xEndAhead = (i) => X_END_AHEAD[(i - 1) % X_END_AHEAD.length];

/**
 * Every car of a train whose lead car's origin (the D car's nose face) is at arclength sNose.
 * @param {{at(s: number, out?: number[]): number[]}} track
 * @param {number} sNose
 * @param {{spec: CarSpec, turned?: boolean}[]} cars front to back; the lead car is not turned
 * @returns {object[]} per car: origin (where the model's origin goes), forward (where its +Z points),
 *   frontTruck and rearTruck (truck centres, along the train), frontFace and backFace (its coupler
 *   faces toward the train's front and back, before swivelling), and frontCouplerShiftM and
 *   rearCouplerShiftM (how far the model's front and rear couplers swing along its +X to meet), and frontFree on a car
 *   whose front coupler meets nothing
 */
export function placeConsist(track, sNose, cars) {
  const placed = [standCar(track, sNose + cars[0].spec.frontTruckZ, cars[0].spec, false)];
  for (const { spec, turned = false } of cars.slice(1)) {
    const ahead = placed.at(-1);
    const target = ahead.backFace;
    // First guess: the two overhangs behind the rear truck of the car ahead; then slide this car
    // along the track until its front face is level with the face it couples to.
    const frontOverhang = turned ? spec.rearTruckZ - spec.rearCouplerZ : spec.frontCouplerZ - spec.frontTruckZ;
    let a = ahead.sRear - ahead.backOverhang - frontOverhang;
    let car = standCar(track, a, spec, turned);
    for (let i = 0; i < SOLVE_STEPS; i++) {
      const gap = dot(sub(car.frontFace, target), ahead.dir);
      if (Math.abs(gap) < SOLVED_M) break;
      a -= gap;
      car = standCar(track, a, spec, turned);
    }
    // The two faces meet half way between them: each coupler swings to the middle.
    const middle = addScaled(target, sub(car.frontFace, target), 0.5);
    const shiftAhead = dot(sub(middle, target), leftOf(ahead.forward));
    const shiftHere = dot(sub(middle, car.frontFace), leftOf(car.forward));
    if (cars[placed.length - 1].turned) ahead.frontCouplerShiftM = shiftAhead;
    else ahead.rearCouplerShiftM = shiftAhead;
    if (turned) car.rearCouplerShiftM = shiftHere;
    else car.frontCouplerShiftM = shiftHere;
    placed.push(car);
  }
  // The couplers at the train's two ends meet nothing; the D car draws one there further back (car.js poseCar).
  placed[0].frontFree = true;
  if (cars.at(-1).turned) placed.at(-1).frontFree = true;
  return placed;
}

/**
 * placeConsist for one train that is placed every frame: while it stands where it stood, with the same cars, the last
 * placement is handed back and no new arrays are made. Callers only read the placement.
 * @returns {typeof placeConsist}
 */
export function placeOnce() {
  let last = { track: null, sNose: NaN, cars: null, placed: null };
  return (track, sNose, cars) => {
    if (track !== last.track || sNose !== last.sNose || cars !== last.cars) last = { track, sNose, cars, placed: placeConsist(track, sNose, cars) };
    return last.placed;
  };
}
