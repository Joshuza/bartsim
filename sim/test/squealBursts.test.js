// Wheel squeal comes now and then in a tight curve, as a burst of the real squeal recorded on the Oakland Wye, not as a
// steady loop for as long as the curve lasts. src/audio/squeal.js runs on the stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { burstChance, createSquealBursts } from '../src/audio/squeal.js';
import { FakeContext, recording } from './fakeAudio.js';

const FRAME_S = 1 / 30;
const MPH = 0.44704;
const BURST_S = 10;

/** The same draws every run (mulberry32). */
function seeded(seed) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Drive the squeal through `metres` of track at `mph` with the cue's squeal `level`: how many bursts start, and the most at once. */
function drive(context, squeal, metres, mph, level) {
  let started = 0;
  let most = 0;
  const seen = new Set(context.sources);
  for (let m = 0; m < metres; m += mph * MPH * FRAME_S) {
    context.advance(FRAME_S);
    squeal.update(mph, level);
    for (const source of context.sources) {
      if (!seen.has(source)) {
        seen.add(source);
        started++;
      }
    }
    most = Math.max(most, context.sources.size);
  }
  return { started, most };
}

test('the chance of a squeal grows with the curve and the distance, one burst in AUDIO.squeal.everyM at full squeal', () => {
  assert.equal(burstChance(0, 5000), 0, 'no squeal on straight track');
  assert.ok(Math.abs(burstChance(1, AUDIO.squeal.everyM) - (1 - Math.exp(-1))) < 1e-9);
  assert.ok(burstChance(0.5, 100) < burstChance(1, 100), 'a gentler curve squeals less often');
});

test('wheel squeal comes as bursts of the recording, one at a time, never on straight track', () => {
  const context = new FakeContext();
  const squeal = createSquealBursts(context, [{ buffer: recording(BURST_S, 8000), gain: 1 }], context.destination, seeded(7));
  assert.equal(drive(context, squeal, 10000, 40, 0).started, 0, 'ten km of straight track: not a squeal');

  // The Oakland Wye as the game has it: 316 m at full squeal, taken at 25 mph.
  const passages = 400;
  let squealed = 0;
  for (let i = 0; i < passages; i++) {
    const { started, most } = drive(context, squeal, 316, 25, 1);
    assert.ok(most <= 1, 'one burst at a time');
    if (started) squealed++;
    drive(context, squeal, 2000, 40, 0); // on to the next passage, the last burst over
  }
  const expected = 1 - Math.exp(-316 / AUDIO.squeal.everyM);
  assert.ok(Math.abs(squealed / passages - expected) < 0.06, `${squealed} of ${passages} passages squeal (expected about ${(expected * 100).toFixed(0)} %)`);
});

test('a burst is heard at the level the curve and speed give, and falls silent when the train stops', () => {
  const context = new FakeContext();
  const squeal = createSquealBursts(context, [{ buffer: recording(BURST_S, 8000), gain: 0.5 }], context.destination, () => 0);
  context.advance(FRAME_S);
  squeal.update(25, 1); // the first draw starts a burst
  for (let i = 0; i < 30; i++) {
    context.advance(FRAME_S);
    squeal.update(25, 1);
  }
  assert.ok(Math.abs(context.heard - 0.5) < 0.05, `at full squeal the burst plays at its clip level (${context.heard.toFixed(2)})`);
  for (let i = 0; i < 30; i++) {
    context.advance(FRAME_S);
    squeal.update(0, 0);
  }
  assert.ok(context.heard < 0.01, 'stopped, it is silent');
});
