// The road vehicles' bodywork keeps clear of their wheels and of the road, and their wheels have an inner side. The sim turns every point of a model
// that is in a wheel's space (wheelPoints), so one point of a wing left in there drags a wedge of the wing over the wheel.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { wheelPoints } from '../src/trafficPlacement.js';

const MODEL = process.env.ROAD_VEHICLES ?? new URL('../../assets/sf/road_vehicles.glb', import.meta.url);
const CARS = /^(sedan|hatch|crossover|suv|pickup|minivan|van|box_truck).*_(close|mid)$/;
const KIND = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
const WIDTH = { SCALAR: 1, VEC3: 3, VEC4: 4 };
const HANGS_M = 0.03; // so far may something hang under the sills
const UNDER_MIRRORS_M = 0.8;
const TURNS = [0, 0.8, 1.6, 2.4, 3.2, 4, 4.8, 5.6];
const COVERED = 0.02; // share of a wheel's face that a wing may hide: it comes down a little over some tyres

/** Each vehicle of a glb file: its name, wheels, and triangles' corners as { points, paint, index }. */
function vehicles(file) {
  const raw = readFileSync(file);
  const length = raw.readUInt32LE(12);
  const doc = JSON.parse(raw.toString('utf8', 20, 20 + length));
  const values = (i) => {
    const a = doc.accessors[i];
    const view = doc.bufferViews[a.bufferView];
    const width = WIDTH[a.type];
    const Kind = KIND[a.componentType];
    const step = view.byteStride ?? width * Kind.BYTES_PER_ELEMENT;
    const from = 28 + length + (view.byteOffset ?? 0) + (a.byteOffset ?? 0);
    const read = { 1: 'readUInt8', 2: 'readUInt16LE', 4: Kind === Float32Array ? 'readFloatLE' : 'readUInt32LE' }[Kind.BYTES_PER_ELEMENT];
    const full = a.normalized ? 2 ** (8 * Kind.BYTES_PER_ELEMENT) - 1 : 1;
    return Array.from({ length: a.count }, (_, n) => Array.from({ length: width }, (__, k) => raw[read](from + n * step + k * Kind.BYTES_PER_ELEMENT) / full));
  };
  return doc.nodes.filter(({ name, mesh }) => mesh !== undefined && CARS.test(name)).map(({ name, mesh, extras }) => {
    const { attributes, indices } = doc.meshes[mesh].primitives[0];
    return { name, wheels: extras.wheels, points: values(attributes.POSITION), paint: values(attributes.COLOR_0).map((c) => c[3] > 0.95), index: values(indices).flat() };
  });
}

const list = (points) => ({ count: points.length, getX: (i) => points[i][0], getY: (i) => points[i][1], getZ: (i) => points[i][2] });
const corners = ({ index }) => Array.from({ length: index.length / 3 }, (_, t) => index.slice(t * 3, t * 3 + 3));

/** The points as the shader has them once the wheels have turned (vehicleMaterial.js turnWheels). */
function turned(points, wheel, turn) {
  const [c, s] = [Math.cos(turn), Math.sin(turn)];
  return points.map(([x, y, z], i) => {
    if (!wheel[i * 4 + 2]) return [x, y, z];
    const [ax, ay] = [wheel[i * 4], wheel[i * 4 + 1]];
    return [ax + (x - ax) * c + (y - ay) * s, ay - (x - ax) * s + (y - ay) * c, z];
  });
}

/** The share of a wheel's face with paint in front of it, seen square on from `side`. */
function hidden(car, points, axle, radius, side) {
  const near = corners(car).map((t) => ({ paint: car.paint[t[0]], p: t.map((i) => points[i]) })).filter(({ p }) =>
    p.some((q) => q[2] * side > 0.3) && Math.min(...p.map((q) => q[0])) < axle + radius && Math.max(...p.map((q) => q[0])) > axle - radius && Math.min(...p.map((q) => q[1])) < 2 * radius);
  let spots = 0;
  let covered = 0;
  for (let u = -0.8; u <= 0.81; u += 0.1) {
    for (let v = -0.8; v <= 0.81; v += 0.1) {
      if (u * u + v * v > 0.7) continue;
      spots += 1;
      const [x, y] = [axle + u * radius, radius + v * radius];
      let first = null;
      let out = 0;
      for (const { paint, p: [a, b, c] } of near) {
        const det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
        if (Math.abs(det) < 1e-9) continue;
        const m = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / det;
        const n = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / det;
        if (m < 0 || n < 0 || m + n > 1) continue;
        const z = (a[2] + (b[2] - a[2]) * m + (c[2] - a[2]) * n) * side;
        if (z > out) [first, out] = [paint, z];
      }
      if (first) covered += 1;
    }
  }
  return covered / spots;
}

const cars = vehicles(MODEL).map((car) => ({ ...car, wheel: wheelPoints(list(car.points), car.wheels, { scale: 1, x: 0, y: 0, z: 0 }) }));

test('the cars are all there', () => assert.equal(cars.length, 24));

test('no bodywork turns with a wheel', () => {
  const torn = cars.map((car) => {
    const turns = (i) => car.wheel[i * 4 + 2] > 0;
    return [car.name, corners(car).filter((t) => t.some(turns) && (!t.every(turns) || car.paint[t[0]])).length];
  }).filter(([, n]) => n);
  assert.deepEqual(torn, [], 'triangles with a corner in a wheel');
});

test('no wing lies across a wheel, however far it has turned', () => {
  const over = [];
  for (const car of cars) {
    for (let w = 0; w < car.wheels.length; w += 3) {
      for (const side of [1, -1]) {
        const share = Math.max(...TURNS.map((turn) => hidden(car, turned(car.points, car.wheel, turn), car.wheels[w], car.wheels[w + 1], side)));
        if (share > COVERED) over.push(`${car.name} ${w ? 'rear' : 'front'} ${side > 0 ? 'right' : 'left'}: ${Math.round(share * 100)}%`);
      }
    }
  }
  assert.deepEqual(over, []);
});

test('no wheel can be seen through from behind it', () => {
  const open = [];
  for (const car of cars) {
    for (let w = 0; w < car.wheels.length; w += 3) {
      const [axle, radius, inner] = car.wheels.slice(w, w + 3);
      for (const side of [1, -1]) {
        const area = corners(car).map((t) => t.map((i) => car.points[i])).filter((t) => t.every(([x, y, z]) => Math.abs(z - side * inner) < 0.01 && Math.hypot(x - axle, y - radius) < radius + 0.01))
          .map(([a, b, c]) => ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2 * -side).reduce((sum, m2) => sum + m2, 0); // more than 0 where it faces the other wheel
        if (area < 0.85 * Math.PI * radius ** 2) open.push(`${car.name} ${w ? 'rear' : 'front'} ${side > 0 ? 'right' : 'left'}`);
      }
    }
  }
  assert.deepEqual(open, []);
});

/** Where the plane at `x` cuts a vehicle: the ends of each cut as [height, distance from the middle]. */
function cut({ points, index }, x) {
  const out = [];
  for (let t = 0; t < index.length; t += 3) {
    for (let k = 0; k < 3; k += 1) {
      const [a, b] = [points[index[t + k]], points[index[t + ((k + 1) % 3)]]];
      if ((a[0] - x) * (b[0] - x) > 0 || a[0] === b[0]) continue;
      const f = (x - a[0]) / (b[0] - a[0]);
      out.push([a[1] + (b[1] - a[1]) * f, Math.abs(a[2] + (b[2] - a[2]) * f)]);
    }
  }
  return out;
}

test('nothing hangs under the sills, nor under the body behind the rear wheels', () => {
  const low = [];
  for (const car of cars.filter(({ name }) => !name.startsWith('box_truck'))) { // whose tank and frame do hang under its cab
    const [front, r, , rear, q] = car.wheels;
    /** At 25 places between two points: the height of the body's lower edge at the side (from `outer` of its half width out), and of the lowest thing there. */
    const heights = (from, to, outer) => Array.from({ length: 25 }, (_, k) => cut(car, from + ((to - from) * k) / 24)).map((ends) => {
      const half = Math.max(...ends.filter((e) => e[0] < UNDER_MIRRORS_M).map((e) => e[1]));
      return { edge: Math.min(...ends.filter((e) => e[1] > outer * half).map((e) => e[0])), lowest: Math.min(...ends.map((e) => e[0])) };
    });
    const sills = heights(rear + 1.4 * q, front - 1.4 * r, 0.8);
    const sill = sills.map(({ edge }) => edge).sort((a, b) => a - b)[12];
    const tail = Math.min(...car.points.map((p) => p[0]));
    const behind = heights(tail + 0.1, rear - 1.15 * q, 0.6).map(({ edge, lowest }) => ({ edge: Math.min(edge, sill), lowest })); // the floor may run on at the sills' height, and the mudflaps are 0.36 m wide
    for (const [part, places] of [['sill', sills], ['body behind the rear wheels', behind]]) {
      const under = Math.max(...places.map(({ edge, lowest }) => edge - lowest));
      if (under > HANGS_M) low.push(`${car.name}: ${Math.round(under * 100)} cm under the ${part}`);
    }
  }
  assert.deepEqual(low, []);
});
