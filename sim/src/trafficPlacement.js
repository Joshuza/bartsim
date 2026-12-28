// Where the cars beside the line are: which vehicle and paint each one gets, the road each lane
// follows, and the parked cars by the square they stand in. trafficFlow.js drives the cars, traffic.js draws them. Everything is
// in the sim's frame (x east, y up, z south); the places come from pipeline/road_traffic.py in metres
// east, north and up.
import { Box3, Color, Matrix4, Vector3 } from 'three';
import { seededRandom } from './peoplePlacement.js';

export const CELL_M = 100; // parked cars are looked up by square
const MPS = 0.44704; // a mile an hour

const WHEEL_SLACK_M = 0.006; // a compressed model's points are this far off at most
// Shapes by how common they are, with the lengths blender/road_vehicle_shapes.py gives them. The shares are
// ASSUMED, between what sold in California in 2025 (58% sport utilities, 26% cars, 13% pickups, 2% minivans:
// https://www.cncda.org/wp-content/uploads/Cal-Covering-4Q-25.pdf) and the older cars still about, of which
// more are sedans. Trucks and buses keep to the two right-hand lanes, as California requires of trucks
// (Vehicle Code 21655); `trucks` is their share there, also ASSUMED. A lane's buses are of its own region.
// A vehicle that bends has `parts`: the model of each, the places on it that follow the road (`back` and
// `front`, metres ahead of the vehicle's middle), the one it is held by (the semi's kingpin, over the tractor's
// rear axles), and its own middle and length.
export const SHAPES = [
  { name: 'sedan_compact', share: 0.14, lengthM: 4.69 },
  { name: 'sedan_mid', share: 0.15, lengthM: 4.92 },
  { name: 'sedan_electric', share: 0.05, lengthM: 4.69 },
  { name: 'hatch', share: 0.06, lengthM: 4.29 },
  { name: 'hatch_electric', share: 0.03, lengthM: 4.15 },
  { name: 'crossover_electric', share: 0.05, lengthM: 4.8 },
  { name: 'crossover', share: 0.27, lengthM: 4.6 },
  { name: 'suv_large', share: 0.07, lengthM: 5.35 },
  { name: 'pickup', share: 0.11, lengthM: 5.89 },
  { name: 'minivan', share: 0.04, lengthM: 5.17 },
  { name: 'van', share: 0.03, lengthM: 5.98, white: true },
  { name: 'box_truck', share: 0, trucks: 0.04, lengthM: 7.2, white: true },
  { name: 'semi', share: 0, trucks: 0.05, lengthM: 21.9, parts: [
    { model: 'semi', back: 3.885, front: 9.7, hold: 3.885, middle: 6.75, lengthM: 8.4 },
    { model: 'trailer', back: -7.2, front: 3.885, hold: 3.885, middle: -2.875, lengthM: 16.15 }] },
  { name: 'bus_actransit', share: 0, trucks: 0.01, lengthM: 12.2, bus: 'actransit' },
  { name: 'bus_muni', share: 0, trucks: 0.01, lengthM: 12.2, bus: 'muni' },
  { name: 'bus_samtrans', share: 0, trucks: 0.01, lengthM: 12.2, bus: 'samtrans' },
];
// The grades of each model, finest first, and how far from the camera each is used.
export const GRADES = [
  { name: 'close', toM: 28 },
  { name: 'mid', toM: 75 },
  { name: 'far', toM: Infinity },
];
// Paint, as linear colour, by the share of cars on US roads (iSeeCars' 2022 count of 6.1 million cars:
// https://www.motor1.com/news/614400/most-popular-car-colors-2022/).
const PAINTS = [
  [0.258, 0.62, 0.62, 0.6], [0.223, 0.012, 0.012, 0.013], [0.184, 0.1, 0.105, 0.11], [0.121, 0.36, 0.37, 0.38],
  [0.095, 0.025, 0.06, 0.18], [0.086, 0.28, 0.018, 0.016], [0.02, 0.12, 0.09, 0.06], [0.013, 0.03, 0.08, 0.045],
];

/** The parts of a vehicle, which is one unless it bends. A car follows the road with the middles of its axles, near enough. */
export const partsOf = ({ name, lengthM, parts }) => parts ?? [{ model: name, back: -0.3 * lengthM, front: 0.3 * lengthM, hold: 0, middle: 0, lengthM }];

/** The entry of `list` that `roll` (0 to 1) falls on, each as likely as weight(entry) says. */
export function pick(list, weight, roll) {
  let left = roll * list.reduce((sum, entry) => sum + weight(entry), 0);
  for (const entry of list) if ((left -= weight(entry)) < 0) return entry;
  return list.findLast((entry) => weight(entry) > 0);
}

/** A vehicle's shape (an index into SHAPES), drawn by the weight of each, and its paint. */
export function dressed(random, weight) {
  const shape = SHAPES.indexOf(pick(SHAPES, weight, random()));
  const [, r, g, b] = SHAPES[shape].white && random() < 0.85 ? PAINTS[0] : pick(PAINTS, (p) => p[0], random());
  const shade = 0.8 + 0.4 * random(); // no two makers' whites or greys are the same
  return { shape, colour: new Color(r, g, b).multiplyScalar(shade) };
}

/** How common each shape is in a lane: trucks only where the lane takes them, and the buses of its own region. */
export const inLane = ({ trucks, bus }) => (s) => s.share + (trucks && (!s.bus || s.bus === bus) ? (s.trucks ?? 0) : 0);

/** A lane's road: its points, the way it heads at each, the speed there in metres a second and the metres
 * along to it. Its numbers are x, y, z and the miles an hour at each point (pipeline/road_traffic.py), and in `ground` how the
 * street as drawn lies under it (pipeline/car_ground.py). */
export function laneOf({ points: flat, ground = [] }) {
  const points = [];
  for (let i = 0; i < flat.length; i += 4) points.push(new Vector3(flat[i], flat[i + 2], -flat[i + 1]));
  const mps = Float64Array.from(points, (_, i) => Math.max(flat[4 * i + 3] * MPS, 1)); // a lane at a standstill would never end
  const along = new Float64Array(points.length);
  for (let i = 1; i < points.length; i++) along[i] = along[i - 1] + points[i].distanceTo(points[i - 1]);
  // The way the lane heads at each point: the headings of the stretches either side, the nearer one counting
  // more. pointOn() draws its curve with them.
  const way = points.slice(1).map((p, i) => p.clone().sub(points[i]).divideScalar(Math.max(along[i + 1] - along[i], 1e-6)));
  const ways = points.map((_, i) => {
    if (i === 0 || i === points.length - 1) return way[Math.min(i, way.length - 1)];
    const [back, ahead] = [along[i] - along[i - 1], along[i + 1] - along[i]];
    return way[i - 1].clone().multiplyScalar(ahead).addScaledVector(way[i], back).divideScalar(back + ahead);
  });
  const under = { along: ground.filter((_, i) => i % 3 === 0), lift: ground.filter((_, i) => i % 3 === 1).map((cm) => cm / 100), lean: ground.filter((_, i) => i % 3 === 2).map((v) => v / 1000) };
  return { points, ways, mps, along, under, lengthM: along.at(-1), box: new Box3().setFromPoints(points).expandByScalar(4) }; // the road's own width and a truck's height
}

/** The last entry of a rising list that is no more than `value`, leaving one after it. */
function before(list, value) {
  let lo = 0;
  let hi = list.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (list[mid] <= value) lo = mid;
    else hi = mid;
  }
  return lo;
}

/** The speed a lane is driven at, `d` metres along it, in metres a second: it changes evenly with time between two points. */
export function speedAt({ along, mps }, d) {
  const k = before(along, d);
  const share = Math.max(0, Math.min(1, (d - along[k]) / Math.max(along[k + 1] - along[k], 1e-6)));
  return Math.sqrt(mps[k] ** 2 + (mps[k + 1] ** 2 - mps[k] ** 2) * share);
}

/** The value `d` metres along, evenly between two of the places in `along`; 0 for a lane without any. */
function evenly(along, values, d) {
  if (along.length < 2) return 0;
  const k = before(along, d);
  const share = Math.max(0, Math.min(1, (d - along[k]) / Math.max(along[k + 1] - along[k], 1e-6)));
  return values[k] + (values[k + 1] - values[k]) * share;
}

/** How much the street rises to the left of a lane, in a metre, `d` metres along it. */
export const leanOn = ({ under }, d) => evenly(under.along, under.lean, d);

/** The point `d` metres along a lane, in the sim's frame (x east, y up, z south). Between the lane's points it
 * follows a curve (a cubic Hermite), so a car swings round a bend instead of turning a little at each point. Its height is the
 * street's as drawn. */
export function pointOn({ along, points, ways, under }, d, target) {
  const k = before(along, d);
  const stepM = Math.max(along[k + 1] - along[k], 1e-6);
  const t = (d - along[k]) / stepM;
  const rest = 1 - t;
  target.copy(points[k]).multiplyScalar((1 + 2 * t) * rest * rest)
    .addScaledVector(ways[k], stepM * t * rest * rest)
    .addScaledVector(points[k + 1], t * t * (3 - 2 * t))
    .addScaledVector(ways[k + 1], -stepM * t * t * rest);
  target.y += evenly(under.along, under.lift, d);
  return target;
}

/**
 * Which points of a vehicle's model belong to its wheels, for the shader to turn (vehicleMaterial.js): for
 * each point the middle of its axle, along and up in the model's own units, and 1 over the wheel's radius in
 * metres and in those units; zeros for the rest of the vehicle.
 * @param {{ count: number, getX(i: number): number, getY(i: number): number, getZ(i: number): number }} points
 * @param {number[]} wheels the axle's place, the radius and the inner face of each pair, in metres (blender/road_vehicle_kit.py)
 * @param {number} scale metres to one of the model's units, and `x`, `y`, `z` where its origin is in metres
 */
export function wheelPoints(points, wheels, { scale, x, y, z }) {
  const of = new Float32Array(points.count * 4);
  for (let i = 0; i < points.count; i++) {
    const along = points.getX(i) * scale + x;
    const up = points.getY(i) * scale + y;
    const out = Math.abs(points.getZ(i) * scale + z);
    for (let w = 0; w < wheels.length; w += 3) {
      const [axle, radius, inner] = wheels.slice(w, w + 3);
      if (out < inner - WHEEL_SLACK_M || Math.hypot(along - axle, up - radius) > radius + WHEEL_SLACK_M) continue;
      of.set([(axle - x) / scale, (radius - y) / scale, 1 / radius, scale / radius], i * 4);
    }
  }
  return of;
}

const forward = new Vector3();
const up = new Vector3();
const right = new Vector3();
const UP = new Vector3(0, 1, 0);

/** Put a vehicle (its nose along +X, its left along -Z) at a place, pointing along `nose`, its roof as near to `roof` as that allows. */
export function stand(matrix, position, nose, roof = UP) {
  forward.copy(nose).normalize();
  right.crossVectors(forward, roof).normalize();
  up.crossVectors(right, forward);
  return matrix.makeBasis(forward, up, right).setPosition(position);
}

/** One number for the square a place is in (the map is well within 4096 squares of the origin). */
export const cellKey = (x, z) => (Math.floor(x / CELL_M) + 4096) * 8192 + Math.floor(z / CELL_M) + 4096;

/** The parked cars, and the vehicles that stand in yards, by the square they stand in, from road_traffic.json, whose numbers for each
 * pipeline/road_traffic.py and parked_yards.py explain. */
export function parkedByCell({ parked, stride, yards = [] }) {
  const random = seededRandom(7);
  const cells = new Map();
  const add = (look, x, y, z, degrees, along = 0, left = 0) => {
    const position = new Vector3(x / 10, z / 100, -y / 10);
    const heading = (degrees * Math.PI) / 180;
    const nose = new Vector3(Math.cos(heading), along / 1000, -Math.sin(heading));
    const toLeft = new Vector3(-Math.sin(heading), left / 1000, -Math.cos(heading));
    const matrix = stand(new Matrix4(), position, nose, new Vector3().crossVectors(nose, toLeft));
    const key = cellKey(position.x, position.z);
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push({ ...look, position, matrix });
  };
  for (let i = 0; i < parked.length; i += stride) {
    const [x, y, z, degrees, along, left, room] = parked.slice(i, i + stride);
    const roomM = room / 10;
    add({ ...dressed(random, (s) => (s.lengthM <= roomM ? s.share : 0)), roomM }, x, y, z, degrees, along, left);
  }
  for (const [name, ...place] of yards) add({ shape: SHAPES.findIndex((s) => s.name === name), colour: new Color(1, 1, 1) }, ...place);
  return cells;
}

/** Send only the first `count` entries to the graphics card. */
export function sendFirst(attribute, count) {
  attribute.clearUpdateRanges();
  attribute.addUpdateRange(0, count * attribute.itemSize);
  attribute.needsUpdate = true;
}
