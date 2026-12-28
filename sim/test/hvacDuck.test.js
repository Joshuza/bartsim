// The car's air conditioning gives way under the ride: the ride recordings already hold it under their roar, so
// its loop plays at its own level standing, lower at 20 mph and is gone by 38 mph, as fitted against real rides
// The real src/audio/engine.js runs on a stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const LEVELS = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: false, side: 'left' } };
const EAR = { inside: true, sealed: true, train: 1, trainHz: 18000, cab: 1, platform: 1, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 0.5, side: 0, closingMps: 0 }) };

class EngineContext extends FakeContext {
  sampleRate = RATE;
  async resume() {}
  async decodeAudioData(bytes) {
    return recording(bytes.byteLength, RATE);
  }
  createBuffer(channels, length) {
    const data = Array.from({ length: channels }, () => new Float32Array(length));
    return { length, duration: length / RATE, getChannelData: (i) => data[i] };
  }
  createConvolver() {
    return Object.assign(this.createGain(), { connect: (next) => next });
  }
  createWaveShaper() { return this.createDynamicsCompressor(); }
  createDynamicsCompressor() {
    return Object.assign(this.createGain(), Object.fromEntries(['threshold', 'knee', 'ratio', 'attack', 'release'].map((name) => [name, {}])));
  }
}

const context = new EngineContext();
const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch };
Object.assign(globalThis, {
  window: { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } },
  document: { referrer: '' },
  AudioContext: function AudioContext() { return context; },
  fetch: async () => new Response(new ArrayBuffer(5)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: [{ role: 'hvac', url: 'hvac', loop: true }] });
await audio.start();
await audio.loadLater();

const hvac = () => [...context.sources].reduce((sum, source) => sum + context.gainFrom(source), 0);
function ride(speedMph, forS = 4) {
  for (let at = 0; at < forS; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: { ...LEVELS, speedMph }, events: [] }, EAR, []);
  }
  return hvac();
}
const toDb = (gain) => 20 * Math.log10(gain);

test('the air conditioning gives way under the ride as the train speeds up, and comes back as it stops', () => {
  const standing = ride(0);
  assert.ok(standing > 0, 'heard standing');
  assert.ok(Math.abs(toDb(ride(20) / standing) - (-8)) < 0.5, `at 20 mph ${toDb(ride(20) / standing).toFixed(1)} dB`);
  assert.ok(toDb(ride(38) / standing) <= -39, 'gone under the ride by 38 mph');
  assert.ok(toDb(ride(70) / standing) <= -39, 'and at 70 mph');
  assert.ok(Math.abs(ride(0) / standing - 1) < 0.02, 'back at its own level when the train stands');
  assert.deepEqual(AUDIO.hvacDuckDb[0], [0, 0], 'standing, the loop is the real standing car: no duck');
});

// The standing car's loop is a recording of a real passenger car, and it is heard as recorded: the cab-view
// balance (AUDIO.cabViewEq), which shapes the wheel loops toward the film's cab, took up to 8 dB off its low end and
// brightened its top. Without it the game's standing car is 1.0 dB rms from the real one, 50 Hz to 10 kHz, against 3.2
// with it.
function filtersOnTheWay(node, seen = new Set()) {
  if (seen.has(node)) return [];
  seen.add(node);
  return [...node.to].flatMap((next) => [...(next.kind === 'filter' ? [`${next.type} ${next.frequency.value}`] : []), ...filtersOnTheWay(next, seen)]);
}

test('the standing car is heard without the cab-view balance, as it was recorded', () => {
  ride(0);
  const loops = [...context.sources];
  assert.ok(loops.length > 0, 'the loop plays');
  for (const loop of loops) {
    const filters = filtersOnTheWay(loop);
    const { lowShelfHz, presenceHz, highShelfHz } = AUDIO.cabViewEq;
    const cabView = [`lowshelf ${lowShelfHz}`, `peaking ${presenceHz}`, `highshelf ${highShelfHz}`];
    assert.ok(filters.length > 0, 'it has a way to the speakers');
    assert.ok(!cabView.some((filter) => filters.includes(filter)), `on its way: ${filters.join(', ')}`);
  }
});
