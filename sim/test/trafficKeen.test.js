import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { STEP_S, createFlow } from '../src/trafficFlow.js';
import { touching } from './flowWatch.js';

// Drivers on one road do not all wish for the same speed (NHTSA, National Traffic Speeds Survey III, 2015,
// DOT HS 812 489), so the faster catch up with the slower and the cars go in loose groups, not as a convoy at one speed.
const EYE = new Vector3();

test('drivers on an open road keep speeds of their own, so the cars gather in loose groups and none touch', () => {
  const points = [];
  for (let x = -900; x <= 900; x += 12) points.push(x, 0, 0, 40);
  const flow = createFlow([{ trucks: false, gapS: 5, points }], []);
  const limit = 40 * 0.44704;
  const free = [];
  for (let t = 43200; t < 43200 + 600; t += STEP_S) {
    flow.advance(t + 0.001, EYE);
    const [hit] = touching(flow);
    assert.ok(!hit, 'no two cars touch');
    const cars = [...flow.lanes[0].cars].sort((a, b) => a.d - b.d);
    cars.forEach((car, i) => {
      const next = cars[i + 1];
      if (car.d > 200 && car.d < 1500 && (!next || next.d - car.d > 120)) free.push(car.v / limit); // nobody close ahead
    });
  }
  const mean = free.reduce((a, b) => a + b, 0) / free.length;
  const spread = Math.sqrt(free.reduce((a, b) => a + (b - mean) ** 2, 0) / free.length);
  assert.ok(free.length > 500, `${free.length} free samples`);
  assert.ok(spread > 0.05, `free drivers' speeds spread by ${(spread * 100).toFixed(1)}% of the limit`);
  assert.ok(Math.min(...free) > 0.75 && Math.max(...free) < 1.25, 'and none far off the limit');
});
