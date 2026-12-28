// In a passenger car the train is heard as the rides were recorded, inside a car (whole-line sound pass): the
// cab-view balance (AUDIO.cabViewEq), fitted for the cab against the film, took 6 to 10 dB off the passenger car's
// 63 Hz octave against rickeverything's ride and BHF's (847645, 2T6JLMjyYZY), and brightened its top. Without it the
// car's shape comes within 1.2 to 2.6 dB rms of theirs in the subway, the Tube and the open; a trim of
// AUDIO.passengerTrimDb keeps it as loud.
// The real src/audio/engine.js runs on a stand-in for Web Audio.  Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const LEVELS = { speedMph: 46, frictionBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: false, side: 'left' } };
const EAR = { inside: true, sealed: true, train: 1, trainHz: 18000, cab: 1, platform: 1, s: 0, movingMps: 20, distance: () => 0, side: () => 0, toTrain: () => ({ level: 0.5, side: 0, closingMps: 0 }) };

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
  fetch: async () => new Response(new ArrayBuffer(9)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: [{ role: 'rolling', url: 'rolling', space: 'tunnel', speed_mph: 50, loop: true }] });
await audio.start();
await audio.loadLater();

const WHEELS_S = 9;
function ride(ear, forS = 3) {
  for (let at = 0; at < forS; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, ear, []);
  }
  return [...context.sources].find(({ buffer }) => buffer.duration === WHEELS_S);
}
/** The filters (type, corner, gain in dB) on a node's way to the speakers. */
function onTheWay(node, seen = new Set()) {
  if (seen.has(node)) return [];
  seen.add(node);
  return [...node.to].flatMap((next) => [
    ...(next.kind === 'filter' ? [{ type: next.type, hz: next.frequency.value, db: next.gain.value, node: next }] : []),
    ...onTheWay(next, seen),
  ]);
}
const { lowShelfHz, lowShelfDb, presenceHz, presenceDb, highShelfHz, highShelfDb } = AUDIO.cabViewEq;
const cabView = (way) => [['lowshelf', lowShelfHz], ['peaking', presenceHz], ['highshelf', highShelfHz]].map(([type, hz]) => way.find((f) => f.type === type && f.hz === hz));
const near = (a, b) => Math.abs(a - b) < 0.05;

test('in a passenger car the wheels are heard without the cab-view balance, trimmed to as loud', () => {
  const wheels = ride({ ...EAR, passenger: true });
  assert.ok(wheels, 'the wheels play');
  const way = onTheWay(wheels);
  cabView(way).forEach((filter) => assert.ok(filter && near(filter.db, 0), `flat: ${filter?.type} ${filter?.db}`));
  // From the balance on: the wheels' own level wanders (layers.js), the way after them does not.
  const seat = context.gainFrom(cabView(way)[0].node);
  const cab = context.gainFrom(cabView(onTheWay(ride({ ...EAR, passenger: false })))[0].node);
  const overCab = 20 * Math.log10(seat / cab);
  assert.ok(near(overCab, AUDIO.passengerTrimDb - AUDIO.cabViewEq.trimDb), `${overCab.toFixed(2)} dB over the cab's`);
  assert.ok(AUDIO.passengerTrimDb > 3.5 && AUDIO.passengerTrimDb < 4.5, 'about the 4.1 dB(A) the balance added (trim.py)');
});

test('in the cab and outside the cars the cab-view balance stays', () => {
  for (const ear of [{ ...EAR, passenger: false }, { ...EAR, inside: false, sealed: false, passenger: false }]) {
    const [low, presence, high] = cabView(onTheWay(ride(ear)));
    assert.ok(near(low.db, lowShelfDb) && near(presence.db, presenceDb) && near(high.db, highShelfDb), `${low.db} ${presence.db} ${high.db}`);
  }
});
