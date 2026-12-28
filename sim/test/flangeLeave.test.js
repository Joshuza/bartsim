// A curve's flange noise lasts as long as the train is in the curve. Recorded at one speed, it ran out while a
// slower train was still in the curve (the noise dropped 16 dB at once), and kept on after a faster one had left.
// It now carries on into its middle again while the train is in the curve and moving, and dies away as it leaves.
// src/audio/squeal.js runs on the stand-in for Web Audio. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { createPlacedBursts } from '../src/audio/squeal.js';
import { FakeContext, recording } from './fakeAudio.js';

const FRAME_S = 1 / 30;
const MPH = 0.44704;
const PLACE = { from: 'Downtown Berkeley', toward: 'North Berkeley', m: [1125, 1525] };
const GAIN = 0.5;
const at = (m) => ({ from: 'Downtown Berkeley', toward: 'North Berkeley', m, gapM: 1678 });

/** The level heard each frame, driving from fromM to toM at mph through a 22 s recording of the curve. */
function levels(fromM, toM, mph) {
  const context = new FakeContext();
  const bursts = createPlacedBursts(context, [{ buffer: recording(22), gain: GAIN, place: PLACE }], context.destination);
  const heard = [];
  for (let m = fromM; m < toM; m += mph * MPH * FRAME_S) {
    context.advance(FRAME_S);
    bursts.update(at(m), mph);
    heard.push({ m, level: context.heard });
  }
  return heard;
}

test('a train slower than the one recorded hears the curve to its end, with no drop', () => {
  const heard = levels(1100, 1525, 30); // 400 m at 30 mph: 30 s, the recording 22 s
  const inside = heard.filter(({ m }) => m > 1135 && m < 1520).map(({ level }) => level);
  assert.ok(Math.min(...inside) > 0.6 * GAIN, `at least ${Math.min(...inside)}`);
});

test('a train leaving the curve hears it die away over about a second, not cut off and not run on', () => {
  const heard = levels(1100, 1800, 60); // 60 mph: out of the curve in 15 s, the recording 22 s
  const after = (s) => heard.find(({ m }) => m >= 1525 + s * 60 * MPH).level;
  assert.ok(after(0.25) > 0.3 * GAIN, `0.25 s out: ${after(0.25)}`);
  assert.ok(after(3) < 0.02 * GAIN, `3 s out: ${after(3)}`);
});

test('a train that stops in the curve does not hear it on and on', () => {
  const context = new FakeContext();
  const bursts = createPlacedBursts(context, [{ buffer: recording(22), gain: GAIN, place: PLACE }], context.destination);
  for (let t = 0; t < 2; t += FRAME_S) (context.advance(FRAME_S), bursts.update(at(1200), 30));
  for (let t = 0; t < 40; t += FRAME_S) (context.advance(FRAME_S), bursts.update(at(1200), AUDIO.squeal.minMph / 2));
  assert.ok(context.heard < 0.02 * GAIN, `${context.heard}`);
});
