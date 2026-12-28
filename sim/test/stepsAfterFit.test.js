// The steps of a lowered platform: people on them stay on them.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { stepsAfterFit } from '../src/peopleFlow.js';

const fitted = { top: 0.991, down: 0.079 };
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} is not ${b}`);

test('a platform the tool left alone changes nothing', () => {
  for (const u of [-6, -1, 0, 0.5, 2, 5]) near(stepsAfterFit(u, { top: 1.07 }), u);
});

test('on the floor and up to 2.2 m over the rail the steps went down with it', () => {
  near(stepsAfterFit(0, fitted), 0);
  near(stepsAfterFit(2.2 - 1.07, fitted), 2.2 - 1.07);
});

test('above 3.2 m over the rail and below the rail the steps stayed where they were', () => {
  near(stepsAfterFit(4, fitted), 4 + 0.079);
  near(stepsAfterFit(-3, fitted), -3 + 0.079);
});

test('in between, the take-up is even and has no step', () => {
  near(stepsAfterFit(2.7 - 1.07, fitted), 2.7 - 1.07 + 0.079 / 2);
  near(stepsAfterFit(-1.07 / 2, fitted), -1.07 / 2 + 0.079 / 2);
  for (let u = -2; u < 4; u += 0.01) assert.ok(Math.abs(stepsAfterFit(u + 0.01, fitted) - stepsAfterFit(u, fitted) - 0.01) < 0.01);
});
