// The cars spread over the lanes of a road with two or more lanes one way: they change lanes by the links
// road_traffic.py lays (lane_network.py lane_changes), each taken only into a gap, so that not every car
// is in one lane with the others empty.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { STEP_S, createFlow } from '../src/trafficFlow.js';
import { unpackLanes } from '../src/packedPoints.js';
import { touching } from '../test/flowWatch.js';

const EYE = new Vector3();
const NOON = 43200;
const MOST_IN_ONE = 0.6; // of the cars a lane may carry where none of its lanes ends or leaves

/** A straight lane `side` metres north of the x axis, points every 10 m, with what else it has. */
function straight(side, more = {}) {
  const points = [];
  for (let x = 0; x <= 1500; x += 10) points.push(x, side, 0, 60);
  return { trucks: true, gapS: 3, ...more, points };
}

/** A lane change from y = a to y = b starting at x, 80 m long, eased across as the builder does, taken by `share` of the cars passing. */
function change(x, a, b, from, into, share) {
  const points = [];
  for (let m = 0; m <= 80; m += 4) {
    const t = m / 80;
    points.push(x + m, a + (b - a) * t * t * (3 - 2 * t), 0, 60);
  }
  return { trucks: true, gapS: 3, points, from: [from, x, share], into: [into, x + 80], change: true };
}

const share = (counts) => Math.max(...counts) / counts.reduce((a, b) => a + b, 0);

test('cars that all come on in one lane spread into the lane beside it by its lane changes, never into one another', () => {
  // Arrange: lane 1 has almost no cars of its own; two lane changes from lane 0, 400 m apart, each taken by 30%
  const flow = createFlow([straight(0), straight(3.66, { gapS: 1e6 }), ...[100, 500].map((x) => change(x, 0, 3.66, 0, 1, 0.3))], []);
  const counts = [0, 0];

  // Act
  for (let t = NOON - 240; t < NOON + 300; t += STEP_S) {
    flow.advance(t + 0.001, EYE);
    const [hit] = touching(flow);
    assert.ok(!hit, hit && `at ${(t - NOON).toFixed(1)} s two cars overlap by ${hit.deep.toFixed(2)} m`);
    if (t >= NOON) for (const k of [0, 1]) counts[k] += flow.lanes[k].cars.filter((car) => car.d > 1100).length;
  }

  // Assert
  assert.ok(counts[0] > 0, 'cars on the road');
  assert.ok(share(counts) <= MOST_IN_ONE, `the busier lane carries ${(100 * share(counts)).toFixed(0)}% of the cars (${counts.join(" and ")})`);
});

test('beside MacArthur the freeway lane nearest the track carries no more than its share', () => {
  // Arrange: the southbound carriageway of the freeway beside MacArthur, 20 to 32 m from the track at s 25352 (a ramp runs at 34 m)
  const traffic = unpackLanes(JSON.parse(readFileSync(new URL('../../assets/sf/road_traffic.json', import.meta.url))));
  const line = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url))).points;
  const k = line.findIndex((p) => p[0] >= 25352);
  const [[, x0, y0, z0], [, x1, y1]] = [line[k], line[k + 5]];
  const [tx, ty] = [(x1 - x0) / Math.hypot(x1 - x0, y1 - y0), (y1 - y0) / Math.hypot(x1 - x0, y1 - y0)];
  const crossing = [];
  traffic.lanes.forEach((lane, i) => {
    const P = lane.points;
    for (let j = 0, d = 0; j + 4 < P.length; d += Math.hypot(P[j + 4] - P[j], P[j + 5] - P[j + 1]), j += 4) {
      const [dx, dy] = [P[j] - x0, P[j + 1] - y0];
      const side = tx * dy - ty * dx;
      const along = (P[j + 4] - P[j]) * tx + (P[j + 5] - P[j + 1]) * ty;
      if (Math.abs(dx * tx + dy * ty) < 5 && side < -20 && side > -32 && along > 0 && !lane.change) { crossing.push({ i, d, side }); break; }
    }
  });
  const flow = createFlow(traffic.lanes, traffic.crossings, () => 0.95);
  const eye = new Vector3(x0, z0 + 10, -y0);
  const counts = crossing.map(() => 0);

  // Act
  for (let t = NOON - 240; t <= NOON + 240; t += 1) {
    flow.advance(t, eye);
    if (t >= NOON) crossing.forEach(({ i, d }, n) => { counts[n] += flow.lanes[i].cars.filter((car) => Math.abs(car.d - d) < 150).length; });
  }

  // Assert
  assert.equal(crossing.length, 2, `two lanes one way there: ${crossing.map((c) => c.i + ' at ' + c.side.toFixed(1)).join(', ')}`);
  assert.ok(share(counts) <= MOST_IN_ONE, `one lane carries ${(100 * share(counts)).toFixed(0)}% of the cars (${counts.join(' and ')})`);
});
