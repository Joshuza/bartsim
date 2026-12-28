// How loud a train on the other track is heard: its station recordings follow its distance with their own swell
// taken out (opposite.js stationTrainLevel), and its wheels and rush cross from shared to walled gradually
// (rollingBy.js wayBetween). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { recordedSwell, stationTrainLevel } from '../src/audio/opposite.js';
import { THROUGH_WALL, wayBetween, wheelsOf } from '../src/audio/rollingBy.js';

const RATE = 8000;
const dB = (ratio) => 20 * Math.log10(ratio);

/** A recording that swells from `fromDb` to full over its first half and holds there, as an arrival heard from a platform. */
function swelling(seconds, fromDb) {
  const samples = new Float32Array(seconds * RATE);
  for (let i = 0; i < samples.length; i++) {
    const along = Math.min(i / (samples.length / 2), 1);
    samples[i] = 10 ** ((fromDb * (1 - along)) / 20) * Math.sin(i * 0.3);
  }
  return samples;
}

test('a recording is heard as loud as its train is near, its own swell taken out', () => {
  const swell = recordedSwell(swelling(20, -20), RATE);
  // Early on the recording is 20 dB under its loudest, and the train 100 m off is heard at a tenth: the two agree.
  const early = stationTrainLevel(swell, 0.5, 0.1) * swell.levels[0];
  const late = stationTrainLevel(swell, 15, 0.1) * swell.levels.at(-1);
  assert.ok(Math.abs(dB(late / early)) < 1.5, `as heard ${dB(late / early).toFixed(1)} dB apart at one distance`);
  assert.ok(Math.abs(stationTrainLevel(swell, 15, 0.1) - 0.1) < 0.01, 'at its loudest it is played at the distance level');
});

test('a recording is never played louder than it was recorded, and a near train is heard as recorded', () => {
  const swell = recordedSwell(swelling(20, -20), RATE);
  for (let at = 0; at < 20; at += 0.1) assert.ok(stationTrainLevel(swell, at, 1) <= 1);
  assert.equal(stationTrainLevel(swell, 15, 1), 1);
  assert.equal(stationTrainLevel(swell, 0.2, 1), 1, 'its quiet start is not lifted for a train beside the listener');
});

test("a recording's level moves smoothly from one moment to the next", () => {
  const swell = recordedSwell(swelling(20, -30), RATE);
  let last = stationTrainLevel(swell, 0, 0.05);
  for (let at = 0.05; at < 20; at += 0.05) {
    const now = stationTrainLevel(swell, at, 0.05);
    assert.ok(Math.abs(dB(now / last)) < 0.5, `${dB(now / last).toFixed(2)} dB in 50 ms at ${at.toFixed(2)} s`);
    last = now;
  }
});

test('before its start or past its end a recording keeps its nearest level', () => {
  const swell = recordedSwell(swelling(4, -10), RATE);
  assert.equal(stationTrainLevel(swell, -3, 0.5), stationTrainLevel(swell, 0, 0.5));
  assert.equal(stationTrainLevel(swell, 99, 0.5), stationTrainLevel(swell, 4, 0.5));
});

test('between a shared space and a wall the wheels and rush change by degrees', () => {
  const direct = { gain: 1.6, hz: 18000 };
  assert.deepEqual(wayBetween(THROUGH_WALL, direct, 0), THROUGH_WALL);
  assert.deepEqual(wayBetween(THROUGH_WALL, direct, 1), direct);
  assert.deepEqual(wayBetween(THROUGH_WALL, direct, true), direct);
  assert.deepEqual(wayBetween(THROUGH_WALL, direct, false), THROUGH_WALL);
  const half = wayBetween(THROUGH_WALL, direct, 0.5);
  assert.ok(half.gain > THROUGH_WALL.gain && half.gain < direct.gain);
  assert.ok(half.hz > THROUGH_WALL.hz && half.hz < direct.hz);
  let last = THROUGH_WALL.gain;
  for (let k = 0.05; k <= 1; k += 0.05) {
    const now = wayBetween(THROUGH_WALL, direct, k).gain;
    assert.ok(dB(now / last) < 1.5, `${dB(now / last).toFixed(2)} dB at a share of ${k.toFixed(2)}`);
    last = now;
  }
  const train = { level: 1, closingMps: 0, toStation: 0 };
  const [walled, between, shared] = [false, 0.5, true].map((way) => wheelsOf(train, way).level);
  assert.ok(walled < between && between < shared);
});
