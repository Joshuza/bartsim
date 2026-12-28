import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { Matrix4, Vector3 } from 'three';
import { standOnWay } from '../src/trafficFlow.js';
import { levelAndShare } from '../src/crossFade.js';
import { GRADES, SHAPES, dressed, inLane, laneOf, parkedByCell, partsOf, pick, pointOn, speedAt, wheelPoints } from '../src/trafficPlacement.js';

const places = JSON.parse(readFileSync(new URL('../../assets/sf/road_traffic.json', import.meta.url)));

test('pick follows the weights and never falls off the end', () => {
  const list = [{ w: 1 }, { w: 3 }, { w: 0 }];
  assert.equal(pick(list, (e) => e.w, 0.2), list[0]);
  assert.equal(pick(list, (e) => e.w, 0.3), list[1]);
  assert.equal(pick(list, (e) => e.w, 1), list[1]);
});

const MPS = 0.44704;

test('a lane north runs toward -z, and a point part way is part way', () => {
  const lane = laneOf({ trucks: false, points: [0, 0, 5, 60, 0, 100, 5, 60, 0, 400, 20, 60] });
  const at = pointOn(lane, 50, new Vector3());
  assert.ok(at.x === 0 && Math.abs(at.y - 5) < 0.6 && Math.abs(at.z + 50) < 0.5);
});

/** Every place along a lane a car passes, STEP_S apart, at the speed the lane has there. */
const STEP_S = 0.25;
function* drivenAlong(lane) {
  for (let d = 2; d < lane.lengthM - 2; d += speedAt(lane, d) * STEP_S) yield d;
}

test('a car is never shoved sideways or jolted up and down on the freeways beside the line', () => {
  const [tail, nose] = [new Vector3(), new Vector3()];
  for (const [i, source] of places.lanes.entries()) {
    const lane = laneOf(source);
    let last = null;
    for (const d of drivenAlong(lane)) {
      pointOn(lane, Math.max(d - 1.45, 0), tail);
      const way = pointOn(lane, Math.min(d + 1.45, lane.lengthM), nose).sub(tail).normalize().clone();
      // How fast it turns, times its speed, is how hard it is pushed. The most
      // left is 6 to 9 m/s2, on humps in freeway decks over 500 m from the track.
      if (last) assert.ok((way.angleTo(last) / STEP_S) * speedAt(lane, d) < 9, `lane ${i}, ${d.toFixed(0)} m along`);
      last = way;
    }
  }
});

test('a lane\'s speed eases from one road to the next', () => {
  const lane = laneOf({ points: [0, 0, 0, 38, 200, 0, 0, 38, 400, 0, 0, 62, 1000, 0, 0, 62] });
  assert.ok(Math.abs(speedAt(lane, 100) - 38 * MPS) < 0.01 && Math.abs(speedAt(lane, 700) - 62 * MPS) < 0.01);
  for (let d = 0; d < 999; d += 1) assert.ok(speedAt(lane, d + 1) - speedAt(lane, d) < 0.1);
});

test('every lane, crossing and pole in road_traffic.json refers to one that is there', () => {
  const { lanes, crossings, signals } = places;
  for (const { into, from, stops = [] } of lanes) {
    for (const join of [into, from]) if (join) assert.ok(join[0] < lanes.length && join[1] <= laneOf(lanes[join[0]]).lengthM + 1);
    for (const stop of stops) assert.ok(stop.at < stop.to && stop.turn < crossings[stop.crossing].turns);
  }
  for (const [, , , , kind, crossing, turn] of signals) {
    // A stop or yield sign OpenStreetMap maps away from the crossings the cars use has none (signal_places.mapped).
    if (crossing === -1) assert.ok((kind === 4 || kind === 5) && turn === 0);
    else assert.ok(kind < 6 && turn < crossings[crossing].turns);
  }
});

test('trucks only drive in lanes that take them, and buses park only in their yards', () => {
  for (const shape of SHAPES.filter(({ trucks }) => trucks)) assert.equal(inLane({ trucks: false })(shape), 0);
  const parked = [...parkedByCell(places).values()].flat();
  assert.equal(parked.length, places.parked.length / places.stride + places.yards.length);
  assert.equal(parked.filter((car) => SHAPES[car.shape].trucks).length, places.yards.length);
  const buses = places.yards.filter(([name]) => name === 'bus_actransit');
  // The yard before Richmond: the buses within 300 m (3000 dm) of its first. El Cerrito del Norte's bus plaza has its own.
  const row = buses.filter(([, x, y]) => Math.hypot(x - buses[0][1], y - buses[0][2]) < 3000);
  assert.equal(row.length, 11);
  for (let i = 1; i < row.length; i++) assert.ok(Math.hypot(row[i][1] - row[i - 1][1], row[i][2] - row[i - 1][2]) > 30, 'buses stand clear of one another');
});

const lots = new URL('../../data/open_air/station_grounds/', import.meta.url);
test('the station car parks have the cars and buses planned for them', { skip: !existsSync(lots) && 'no plan data here' }, () => {
  // If pipeline/road_traffic.py writes the file without them, a rebuild empties El Cerrito del Norte's car park.
  const near = (rows) => ([x, y]) => rows.some((row) => Math.hypot(row[0] - x * 10, row[1] - y * 10) < 5);
  const cars = Array.from({ length: places.parked.length / places.stride }, (_, i) => places.parked.slice(i * places.stride, i * places.stride + 2));
  for (const file of readdirSync(lots)) {
    const plan = JSON.parse(readFileSync(new URL(file, lots)));
    const there = plan.cars.filter(near(cars)).length;
    assert.ok(there > plan.cars.length * 0.8, `${file}: ${there} of ${plan.cars.length} cars`);
    assert.ok(plan.buses.every(near(places.yards.map((yard) => yard.slice(1)))), `${file}: a bus is missing`);
  }
});

test('a semi bends at its hitch: both halves stand on the road and meet at the kingpin', () => {
  const [tractor, trailer] = partsOf(SHAPES.find(({ name }) => name === 'semi'));
  const radius = 15;
  const points = Array.from({ length: 19 }, (_, i) => [radius * Math.sin((i * Math.PI) / 18), radius * (1 - Math.cos((i * Math.PI) / 18)), 0, 10]).flat();
  const car = { lane: laneOf({ points }), exit: null, cameAt: 0 };
  const [a, b] = [tractor, trailer].map((part) => standOnWay(new Matrix4(), car, 22, part).clone());
  const kingpin = (matrix) => new Vector3(tractor.hold, 0, 0).applyMatrix4(matrix);
  assert.ok(kingpin(a).distanceTo(kingpin(b)) < 1e-6);
  const way = (matrix) => new Vector3().setFromMatrixColumn(matrix, 0);
  assert.ok(way(a).angleTo(way(b)) > 0.4, 'and they point different ways');
});

test('a car goes up, down and to the side with the street under its lane', () => {
  // A lane to the east; its street lies 0.5 m over it, and rises 1 in 20 to the left, the north.
  const lane = laneOf({ points: [0, 0, 5, 30, 100, 0, 5, 30], ground: [0, 50, 50, 100, 50, 50] });
  const [part] = partsOf(SHAPES[0]);
  const wheel = (left) => new Vector3(1.4, 0, -left).applyMatrix4(standOnWay(new Matrix4(), { lane, exit: null, cameAt: 0 }, 50, part));
  const [left, right] = [wheel(0.78), wheel(-0.78)];
  assert.ok(Math.abs((left.y + right.y) / 2 - 5.5) < 1e-6, 'on the street');
  assert.ok(left.z < right.z && Math.abs((left.y - right.y) / (right.z - left.z) - 0.05) < 1e-6, 'and level with it');
});

test('every parked car and every lane has its street under it, no steeper than a street is', () => {
  const degrees = (perMille) => (Math.atan(Math.abs(perMille) / 1000) * 180) / Math.PI;
  for (let i = 0; i < places.parked.length; i += places.stride) {
    const [along, left] = places.parked.slice(i + 4, i + 6);
    assert.ok(degrees(along) < 9.2 && degrees(left) < 4.1, `parked car ${i / places.stride} leans ${degrees(along).toFixed(1)} and ${degrees(left).toFixed(1)} degrees`);
  }
  for (const [n, { points, ground }] of places.lanes.entries()) {
    assert.ok(ground?.length >= 6 && ground.length % 3 === 0, `lane ${n} has not been put on its street: pipeline/car_ground.py`);
    assert.ok(Math.abs(ground.at(-3) - laneOf({ points }).lengthM) <= 1, `lane ${n}'s street is as long as the lane`);
    for (let i = 2; i < ground.length; i += 3) assert.ok(degrees(ground[i]) < 5.2, `lane ${n} leans ${degrees(ground[i]).toFixed(1)} degrees`);
  }
});

test('cars go down with a street that dips under a bridge', () => {
  // Places in such dips, [east, north, the drawn street's height]: cars floated a metre over them.
  for (const [x, y, streetM] of [[7284, 22073, 6.32], [7074, 22357, 5.52], [-3145, -4167, 64.96], [-3145, -4177, 64.65]]) {
    const heights = places.lanes.map(laneOf).flatMap((lane) => {
      const at = new Vector3();
      for (let d = 0; d < lane.lengthM; d += 1) if (Math.hypot(pointOn(lane, d, at).x - x, at.z + y) < 1) return [at.y];
      return [];
    });
    assert.ok(heights.length && heights.every((height) => Math.abs(height - streetM) < 0.15), `cars at ${x}, ${y} are at ${heights}, the street at ${streetM}`);
  }
});

test('a lane only has the buses of its own region', () => {
  let roll = 0;
  const all = (lane) => new Set(Array.from({ length: 5000 }, () => dressed(() => ((roll += 0.61803) % 1), inLane(lane)).shape).map((shape) => SHAPES[shape].bus).filter(Boolean));
  assert.deepEqual([...all({ trucks: true, bus: 'muni' })], ['muni']);
  assert.equal(all({ trucks: false, bus: 'muni' }).size, 0);
  assert.ok(places.lanes.every((lane) => SHAPES.some((shape) => shape.bus === lane.bus)));
});

test('the wheels are told from the body, in a compressed model too', () => {
  const metres = [[1.4, 0, 0.9], [1.4, 0.3, 0.9], [1.4, 0.72, 0.9], [1.4, 0.3, 0.4], [0, 0.3, 0.9]]; // tread, hub, arch, floor, door
  const own = { scale: 2, x: 0.5, y: 0.1, z: 0 };
  const points = { count: 5, getX: (i) => (metres[i][0] - 0.5) / 2, getY: (i) => (metres[i][1] - 0.1) / 2, getZ: (i) => -metres[i][2] / 2 };
  const of = wheelPoints(points, [1.4, 0.33, 0.67], own);
  assert.deepEqual([0, 1, 2, 3, 4].map((i) => of[4 * i + 2] > 0), [true, true, false, false, false]);
  assert.ok(Math.abs(of[0] - 0.45) < 1e-6 && Math.abs(of[1] - 0.115) < 1e-6 && Math.abs(of[2] - 1 / 0.33) < 1e-5);
});

test('a vehicle is drawn plainer further off', () => {
  const edges = GRADES.slice(0, -1).map(({ toM }) => toM);
  assert.deepEqual([5, 50, 400].map((m) => GRADES[levelAndShare(m, edges)[0]].name), ['close', 'mid', 'far']);
});

test('a lane drawn at a standstill is still driven, so its cars come to its end', () => {
  assert.ok(speedAt(laneOf({ points: [0, 0, 5, 0, 0, 100, 5, 0, 0, 200, 5, 60] }), 50) >= 1);
});
