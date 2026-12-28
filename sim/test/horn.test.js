// The horn (src/audio/horn.js), on a stand-in for the Web Audio context.
import assert from 'node:assert/strict';
import test from 'node:test';
import { AIR_HORN_RELEASE_S, createHorn, RELEASE_S, SEAM_S, SHORTEST_S } from '../src/audio/horn.js';
import { FakeContext, recording } from './fakeAudio.js';

const held = (loopS = [0.1, 0.85]) => ({ buffer: recording(2, 8000), gain: 1, loopS });

test('holding the key sounds the Fleet of the Future horn, looped, until it is let go', () => {
  const context = new FakeContext();
  const horn = createHorn(context, context.destination, (role) => (role === 'horn_held' ? held() : undefined));
  horn.press(true);
  const [blast] = context.sources;
  assert.deepEqual([blast.loop, blast.loopStart, blast.loopEnd], [true, 0.1, 0.85]);
  context.advance(3);
  assert.ok(context.gainFrom(blast) > 0.99, 'still sounding while held');
  horn.press(false);
  context.advance(3 * RELEASE_S);
  assert.ok(context.gainFrom(blast) < 0.05, 'gone within a few hundredths of a second, as the real horn stops dead');
  context.advance(1);
  assert.equal(context.sources.size, 0);
});

test('a quick tap still sounds the shortest blast', () => {
  const context = new FakeContext();
  const horn = createHorn(context, context.destination, () => held());
  horn.press(true);
  context.advance(0.05);
  horn.press(false);
  const [blast] = context.sources;
  context.advance(SHORTEST_S - 0.06);
  assert.ok(context.gainFrom(blast) > 0.99, 'sounding until the shortest blast is over');
  context.advance(0.01 + 3 * RELEASE_S);
  assert.ok(context.gainFrom(blast) < 0.05);
});

test('a tap plays only the held recording, never a second horn sound', () => {
  const context = new FakeContext();
  const asked = [];
  const horn = createHorn(context, context.destination, (role) => (asked.push(role), held()));
  horn.press(true);
  horn.press(false);
  assert.deepEqual(asked, ['horn_held']);
  assert.equal(context.sources.size, 1);
});

test('the horn is silent while its recording has not come', () => {
  const context = new FakeContext();
  const horn = createHorn(context, context.destination, () => undefined);
  horn.press(true);
  horn.press(false);
  assert.equal(context.sources.size, 0);
});

test('the loop joins without a step: its last stretch fades into what comes just before its start', () => {
  const context = new FakeContext();
  const clip = held([0.1, 0.85]);
  const data = clip.buffer.getChannelData(0);
  const rate = clip.buffer.sampleRate;
  const [s, e] = [Math.round(0.1 * rate), Math.round(0.85 * rate)];
  data[e - 1] = 5; // a step that would tick, where the loop jumps back
  const horn = createHorn(context, context.destination, () => clip);
  horn.press(true);
  assert.ok(Math.abs(data[e - 1] - data[s - 1]) < 1e-6, 'the last sample before the jump is the one before the start');
  assert.ok(Math.round(SEAM_S * rate) > 1);
  horn.press(false);
  horn.press(true);
  assert.ok(Math.abs(data[e - 1] - data[s - 1]) < 1e-6, 'made once, not again on the next press');
});

test('the loop is joined before the player gets the recording, as Firefox plays the samples it is given', () => {
  const context = new FakeContext();
  const clip = held([0.1, 0.85]);
  const data = clip.buffer.getChannelData(0);
  const [s, e] = [0.1, 0.85].map((at) => Math.round(at * clip.buffer.sampleRate));
  data[e - 1] = 5;
  let given;
  const make = context.createBufferSource.bind(context);
  context.createBufferSource = () => Object.defineProperty(make(), 'buffer', { set: (buffer) => (given = buffer.getChannelData(0).slice()), get: () => clip.buffer });
  createHorn(context, context.destination, () => clip).press(true);
  assert.ok(Math.abs(given[e - 1] - given[s - 1]) < 1e-6);
});

test('the air horn is a horn of its own: its recording, and the slower fall of the real one as it is let go', () => {
  const context = new FakeContext();
  const asked = [];
  const horn = createHorn(context, context.destination, (role) => (asked.push(role), held()), { role: 'air_horn', releaseS: AIR_HORN_RELEASE_S });
  horn.press(true);
  context.advance(1);
  const [blast] = context.sources;
  horn.press(false);
  context.advance(RELEASE_S);
  assert.ok(context.gainFrom(blast) > 0.2, 'still falling when the electronic horn would be gone');
  context.advance(3 * AIR_HORN_RELEASE_S);
  assert.ok(context.gainFrom(blast) < 0.05, 'gone within its own release');
  assert.deepEqual(asked, ['air_horn']);
});
