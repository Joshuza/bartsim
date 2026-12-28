// A wipe or a clap of thunder asked for just before the view or the place changes goes with the
// change: the wiper is heard in the cab, thunder in the open air. They used to play on regardless.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createWeatherSound } from '../src/audio/weatherSound.js';
import { FakeContext, recording } from './fakeAudio.js';

const CLIPS = [
  { role: 'wiper', buffer: recording(2, 8000), gain: 0.1 },
  { role: 'thunder', variant: 'near', buffer: recording(6, 8000), gain: 0.3 },
];

test('a wipe goes when the listener leaves the cab', () => {
  const context = new FakeContext();
  const sound = createWeatherSound(context, context.destination, CLIPS);
  sound.update(true, { inside: true });
  sound.wipe();
  context.advance(0.2);
  assert.ok(context.heard > 0.05, `the wipe is heard in the cab: ${context.heard}`);
  sound.update(true, { inside: false });
  context.advance(1);
  assert.ok(context.heard < 0.001, `and not once outside: ${context.heard}`);
});

test('a clap of thunder still on its way when the train enters a tunnel is not heard there', () => {
  const context = new FakeContext();
  const sound = createWeatherSound(context, context.destination, CLIPS);
  sound.update(true);
  sound.thunder({ near: true, delayS: 1 });
  sound.update(false); // into a tunnel before it comes
  context.advance(3);
  assert.ok(context.heard < 0.01, `heard ${context.heard} in the tunnel`);
});
