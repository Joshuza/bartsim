// The street traffic's first 25 s driven a few steps a call behind the loading screen (src/trafficFlow.js advance mostSteps).
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { createFlow } from '../src/trafficFlow.js';

const EYE = new Vector3();
const NOON = 43200.001;

function road() {
  const points = [];
  for (let x = -900; x <= 900; x += 12) points.push(x, 0, 0, 40);
  return createFlow([{ trucks: false, gapS: 5, points }], []);
}
const where = (flow) => flow.lanes[0].cars.map((car) => [car.d, car.v]);

test('settled a few steps a call, the cars end where settling in one call puts them', () => {
  // Arrange
  const whole = road();
  const sliced = road();

  // Act
  whole.advance(NOON, EYE);
  sliced.advance(NOON, EYE, undefined, 25);
  const firstCall = where(sliced);
  for (let i = 0; i < 20; i++) sliced.advance(NOON, EYE, undefined, 25);

  // Assert
  assert.ok(where(whole).length > 0, 'cars on the road');
  assert.notDeepEqual(firstCall, where(whole), 'one call of 25 steps has not settled them');
  assert.deepEqual(where(sliced), where(whole));
});

test('settling behind its clock does not start the cars afresh, and they go on with the clock after', () => {
  // Arrange
  const whole = road();
  const sliced = road();

  // Act: the clock runs on a frame at a time while the cars settle, as behind the loading screen
  for (let frame = 0; frame < 30; frame++) {
    whole.advance(NOON + frame / 60, EYE);
    sliced.advance(NOON + frame / 60, EYE, undefined, frame < 20 ? 25 : Infinity);
  }

  // Assert
  assert.deepEqual(where(sliced), where(whole));
});

test('five steps a frame settle the cars within a second and then keep up with the slowest frames', () => {
  // Arrange: a frame takes at most 0.25 s of the run's clock (game.js MAX_FRAME_S)
  const flow = road();
  const PLAY_STEPS = 5;

  // Act and assert: settling, at 60 frames a second
  let frames = 0;
  do flow.advance(NOON + frames++ / 60, EYE, undefined, PLAY_STEPS);
  while (flow.settling && frames < 200);
  assert.ok(frames > 1 && frames <= 60, `${frames} frames`);

  // then never settling afresh and never behind, at 4 frames a second
  const whole = road();
  whole.advance(NOON, EYE);
  for (let t = frames / 60; t < 20; t += 0.25) {
    flow.advance(NOON + t, EYE, undefined, PLAY_STEPS);
    whole.advance(NOON + t, EYE);
    assert.equal(flow.settling, false);
  }
  assert.deepEqual(where(flow), where(whole));
});

test('game.js never lets the cars catch up in one frame, behind the loading screen or in play', () => {
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.match(game, /traffic\?\.update\(run\.timeOfDayS, cameras\.camera, models\.roadsThere \? streetsInView : 0, loadingDone \? TRAFFIC_STEPS_DRIVING : TRAFFIC_STEPS_LOADING\)/);
});
