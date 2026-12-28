// Follows the cars of trafficFlow.js step by step and measures what they do, for the tests and for check_flow.mjs.
import { Vector3 } from 'three';
import { pointOnWay } from '../src/trafficFlow.js';
import { SHAPES } from '../src/trafficPlacement.js';

const WIDTH_M = 1.85;
const TRUCK_W_M = 2.5;

/** Where a car stands: its middle and its nose's way in plan, and its half sizes. */
export function bodyOf(car) {
  const [tail, nose] = [new Vector3(), new Vector3()];
  pointOnWay(car, car.d - car.lengthM * 0.3, tail);
  pointOnWay(car, car.d + car.lengthM * 0.3, nose);
  const way = nose.clone().sub(tail).setY(0).normalize();
  const middle = nose.add(tail).multiplyScalar(0.5);
  return { car, x: middle.x, y: middle.y, z: middle.z, ux: way.x, uz: way.z, half: car.lengthM / 2, side: (SHAPES[car.shape].lengthM > 7 ? TRUCK_W_M : WIDTH_M) / 2 };
}

/** How deep two bodies are in each other, in metres: 0 or less when they are apart (separating axes). */
export function overlap(a, b) {
  if (Math.abs(a.y - b.y) > 3) return -1;
  const [dx, dz] = [b.x - a.x, b.z - a.z];
  let least = Infinity;
  for (const [ux, uz] of [[a.ux, a.uz], [-a.uz, a.ux], [b.ux, b.uz], [-b.uz, b.ux]]) {
    const reach = (o) => o.half * Math.abs(o.ux * ux + o.uz * uz) + o.side * Math.abs(-o.uz * ux + o.ux * uz);
    least = Math.min(least, reach(a) + reach(b) - Math.abs(dx * ux + dz * uz));
    if (least <= 0) return least;
  }
  return least;
}

/** Every pair of cars whose bodies touch, deeper than `deepM`. */
export function touching(flow, deepM = 0.02) {
  const cells = new Map();
  const found = [];
  for (const lane of flow.lanes) for (const car of lane.cars) {
    const body = bodyOf(car);
    const [cx, cz] = [Math.floor(body.x / 25), Math.floor(body.z / 25)];
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const other of cells.get(`${cx + i} ${cz + j}`) ?? []) {
      const deep = overlap(body, other);
      if (deep > deepM) found.push({ deep, a: body, b: other });
    }
    const key = `${cx} ${cz}`;
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push(body);
  }
  return found;
}
