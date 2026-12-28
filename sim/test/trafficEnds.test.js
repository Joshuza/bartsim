// A car waiting where a road just stops. While the camera can see the end of such a road its cars queue there
// (trafficFlow.js markOpenEnds), and a car fades out over the last second before the end (shownOf). The first car
// halted 1 m short of the end, inside that last second, so it stood there drawn in part: a speckled ghost at Ashby.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { STEP_S, createFlow, shownOf } from '../src/trafficFlow.js';

const EYE = new Vector3();
const road = (length) => {
  const points = [];
  for (let x = -length / 2; x <= length / 2; x += 10) points.push(x, 0, 0, 30);
  return { trucks: false, gapS: 3, points };
};

test('a car waiting at the end of a road in view is drawn whole, not as a ghost', () => {
  const flow = createFlow([road(400)], []);
  const [lane] = flow.lanes;
  let seen = false;
  let t = 43200;
  const run = (seconds) => {
    for (const until = t + seconds; t < until; t += STEP_S) flow.advance(t + 0.001, EYE, () => seen);
  };
  run(40);
  seen = true;
  run(60);
  const waiting = lane.cars.filter((car) => car.v < 0.1);
  assert.ok(waiting.length > 3, 'they wait in a queue');
  for (const car of waiting) assert.equal(shownOf(car), 1, `a ${car.lengthM} m car ${(lane.lengthM - car.d).toFixed(2)} m from the end is drawn in part`);
});
