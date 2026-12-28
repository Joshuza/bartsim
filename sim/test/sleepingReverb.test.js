// A reverb works the audio thread only while it can be heard (src/audio/layers.js createSleepingLink): the six
// reverbs of the spaces and the platform took 6 to 8 times the work of all the other sound, though at most two are
// heard at once. A sleeping reverb is cut from the mix once its tail has died away, and joined again when its space
// comes, so the sound has more of each block in hand when the whole computer stalls.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createGlide, createSleepingLink } from '../src/audio/layers.js';

/** A node that notes what it is joined to. */
function node() {
  const joined = new Set();
  return { joined, connect: (to) => (joined.add(to), to), disconnect: (to) => joined.delete(to) };
}

test('a reverb is joined to the mix as soon as it is wanted', () => {
  const [reverb, mix] = [node(), node()];
  const link = createSleepingLink(reverb, mix, 3);
  assert.equal(reverb.joined.size, 0, 'asleep until wanted');
  link.update(true, 10);
  assert.ok(reverb.joined.has(mix));
});

test('it stays joined for its tail after, then sleeps', () => {
  const [reverb, mix] = [node(), node()];
  const link = createSleepingLink(reverb, mix, 3);
  link.update(true, 10);
  link.update(false, 11);
  link.update(false, 13.9);
  assert.ok(reverb.joined.has(mix), 'its tail still sounds');
  link.update(false, 14.1);
  assert.equal(reverb.joined.size, 0);
});

test('asleep, it wakes when its space comes again', () => {
  const [reverb, mix] = [node(), node()];
  const link = createSleepingLink(reverb, mix, 3);
  link.update(true, 10);
  link.update(false, 11);
  link.update(false, 14.1);
  assert.equal(reverb.joined.size, 0, 'asleep');
  link.update(true, 20);
  assert.ok(reverb.joined.has(mix), 'joined again');
  link.update(false, 21);
  link.update(false, 24.1);
  assert.equal(reverb.joined.size, 0, 'and asleep again after its tail');
});

test('wanted again within its tail, it is never cut', () => {
  const [reverb, mix] = [node(), node()];
  const link = createSleepingLink(reverb, mix, 3);
  link.update(true, 10);
  link.update(false, 11);
  link.update(true, 13);
  link.update(false, 13.5);
  link.update(false, 16);
  assert.ok(reverb.joined.has(mix), 'the tail counts from the last time it was wanted');
  link.update(false, 16.6);
  assert.equal(reverb.joined.size, 0);
});

// Safari keeps every level change of a node it is not playing until the node plays again, and looks through them all at
// each new one. The way into a sleeping reverb was set again every frame: 216,000 changes an hour for each.
test('the level into a sleeping reverb is set when it changes, not every frame', () => {
  const set = [];
  const toward = createGlide({ currentTime: 5 }, { setTargetAtTime: (value) => set.push(value) }, 0.8);
  for (const value of [0, 0, 0.3, 0.3, 0.3, 0]) toward(value);
  assert.deepEqual(set, [0, 0.3, 0]);
  const engine = readFileSync(new URL('../src/audio/engine.js', import.meta.url), 'utf8');
  assert.doesNotMatch(engine, /glide\(context, (sends\[|platformWet)/, 'engine.js sets both ways in through it');
});
