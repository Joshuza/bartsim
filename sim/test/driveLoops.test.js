// The subway's 46 mph wheel loops were cut from a real ride coasting (a) and under power (b, c), and they
// differ by up to 8 dB at 125 Hz. The rolling bank plays the loops that match what the train is doing, and a loop
// with no drive recorded plays either way. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createClipBank } from '../src/audio/layers.js';
import { FakeContext, recording } from './fakeAudio.js';

const COAST = recording(5, 8000);
const POWER_B = recording(5, 8000);
const POWER_C = recording(5, 8000);
const LOOPS = [
  { buffer: COAST, speedMph: 46, gain: 1, drive: 'coast' },
  { buffer: POWER_B, speedMph: 46, gain: 1, drive: 'power' },
  { buffer: POWER_C, speedMph: 46, gain: 1, drive: 'power' },
];

/** The buffer heard loudest after running the bank for `seconds` with the train doing `drive`. */
function loudest(context, bank, seconds, drive) {
  for (let t = 0; t < seconds; t += 0.05) {
    bank.update(46, 1, 1, drive);
    context.advance(0.05);
  }
  const heard = [...context.sources].map((source) => [source.buffer, context.gainFrom(source)]);
  return heard.sort((a, b) => b[1] - a[1])[0][0];
}

test('a coasting train plays the coasting loop, one under power a power loop, through many variant changes', () => {
  const context = new FakeContext();
  const bank = createClipBank(context, LOOPS, context.destination);
  for (let i = 0; i < 6; i++) {
    assert.equal(loudest(context, bank, 15, 'coast'), COAST);
    assert.notEqual(loudest(context, bank, 15, 'power'), COAST);
  }
});

test('the loop follows a change of drive within a few seconds, not at the next variant change', () => {
  const context = new FakeContext();
  const bank = createClipBank(context, LOOPS, context.destination);
  loudest(context, bank, 1, 'power');
  assert.equal(loudest(context, bank, 5, 'coast'), COAST);
});

test('a flicker of power shorter than the settling time starts no other loop', () => {
  const context = new FakeContext();
  const bank = createClipBank(context, LOOPS, context.destination);
  loudest(context, bank, 3, 'coast');
  const playing = new Set(context.sources);
  loudest(context, bank, 0.3, 'power');
  loudest(context, bank, 0.5, 'coast');
  assert.deepEqual(new Set(context.sources), playing);
});

test('loops with no drive recorded play whatever the train does', () => {
  const context = new FakeContext();
  const plain = recording(5, 8000);
  const bank = createClipBank(context, [{ buffer: plain, speedMph: 46, gain: 1 }], context.destination);
  assert.equal(loudest(context, bank, 5, 'coast'), plain);
  assert.equal(loudest(context, bank, 5, 'power'), plain);
});

// Loops recorded under power hold the motors already, so the motor layer gives way by how much of the sound
// they make. The bank says how much that is, following its loops' crossfade.
/** Run the bank at a speed and drive for `seconds`; its powered share at the end. */
function poweredAfter(context, bank, seconds, drive, mph = 46) {
  for (let t = 0; t < seconds; t += 0.05) {
    bank.update(mph, 1, 1, drive);
    context.advance(0.05);
  }
  return bank.poweredShare;
}

test('the powered share is all of a power loop, none of a coasting one or one with no drive', () => {
  const context = new FakeContext();
  const bank = createClipBank(context, LOOPS, context.destination);
  assert.ok(poweredAfter(context, bank, 6, 'power') > 0.95);
  assert.ok(poweredAfter(context, bank, 6, 'coast') < 0.05);
  const plain = createClipBank(context, [{ buffer: recording(5, 8000), speedMph: 46, gain: 1 }], context.destination);
  assert.ok(poweredAfter(context, plain, 6, 'power') < 0.05);
});

test('the powered share moves with the loops crossfade, not at once', () => {
  const context = new FakeContext();
  const bank = createClipBank(context, LOOPS, context.destination);
  poweredAfter(context, bank, 6, 'coast');
  const early = poweredAfter(context, bank, 1.3, 'power'); // settled after 1 s, then 0.3 s into the crossfade
  assert.ok(early > 0.05 && early < 0.6, `early ${early}`);
  assert.ok(poweredAfter(context, bank, 3, 'power') > 0.9);
});

test('between a coasting and a power speed the powered share is the power loop weight', () => {
  const context = new FakeContext();
  const coast38 = { buffer: recording(5, 8000), speedMph: 38, gain: 1, drive: 'coast' };
  const bank = createClipBank(context, [coast38, ...LOOPS], context.destination);
  const share = poweredAfter(context, bank, 6, 'power', 42);
  assert.ok(share > 0.2 && share < 0.8, `share ${share}`);
});
