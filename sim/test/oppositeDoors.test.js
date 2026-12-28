// Beside a legacy train run trains of both kinds, and each opens and closes its doors with its own sounds
// (src/audio/engine.js). The real engine runs on a stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { setTrain } from '../src/config.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
// Seconds of each recording, which tell them apart.
const CLIPS = [
  { url: 'new_open', role: 'door_open', seconds: 2 }, { url: 'new_chime', role: 'door_chime', seconds: 3 },
  { url: 'old_open', role: 'door_open', train: 'legacy', seconds: 4 }, { url: 'old_chime', role: 'door_chime', train: 'legacy', seconds: 5 },
];
const LEVELS = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: 0, platformSide: 'left', platformStation: 'P', otherTrack: { shared: true, side: 'left' } };
const EAR = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 0, closingMps: 0 }) };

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
  fetch: async (url) => {
    const clip = CLIPS.find(({ url: name }) => String(url).endsWith(name));
    return clip ? new Response(new ArrayBuffer(clip.seconds)) : new Response('', { status: 404 }); // the motor tones, not needed here
  },
});
test.after(() => {
  setTrain('fotf');
  Object.assign(globalThis, before);
});

test('beside a legacy train a new train opens and closes its doors as a new one, and an old one as an old one', async () => {
  setTrain('legacy');
  const { createAudio, soundsOf } = await import('../src/audio/engine.js');
  const audio = await createAudio(soundsOf({ clips: CLIPS }, 'legacy'));
  await audio.start();
  await audio.loadLater();
  /** The recordings begun while a train of this kind stands at the platform, from its stop to its leaving. */
  const heard = (kind) => {
    const played = new Set();
    for (let at = 0; at < 30; at += 0.1) {
      context.advance(0.1);
      const train = { id: kind, kind, lengthM: 214, standing: true, stationName: 'P', stoodS: at, standLeftS: 30 - at, speedMps: 0, nextStop: null, lastStop: null };
      audio.update({ levels: LEVELS, events: [] }, EAR, [train]);
      for (const { buffer } of context.sources) {
        const clip = CLIPS.find(({ seconds }) => seconds === buffer?.duration);
        if (clip) played.add(clip.url);
      }
    }
    for (let at = 0; at < 10; at += 0.1) {
      context.advance(0.1);
      audio.update({ levels: LEVELS, events: [] }, EAR, []);
    }
    return [...played].sort();
  };
  assert.deepEqual(heard('fotf'), ['new_chime', 'new_open']);
  assert.deepEqual(heard('legacy'), ['old_chime', 'old_open']);
});
