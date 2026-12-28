// Beside a legacy train run trains of both kinds. Each is heard as its own kind: the recording of it coming in, the one of
// it leaving, and its wheels as it rolls (src/audio/engine.js). The real engine runs on a stand-in for Web Audio.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { setTrain } from '../src/config.js';
import { TRAINS, familyOf } from '../src/trains.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
// Seconds of each recording, which tell them apart.
const CLIPS = [
  { url: 'new_arrival', role: 'opposite_arrival', motion_s: 2, seconds: 3 },
  { url: 'new_departure', role: 'opposite_departure', motion_s: 0.5, seconds: 4 },
  { url: 'new_wheels_open', role: 'rolling', space: 'open', speed_mph: 30, seconds: 5 },
  { url: 'new_wheels_tunnel', role: 'rolling', space: 'tunnel', speed_mph: 30, seconds: 6 },
  { url: 'old_arrival', role: 'opposite_arrival', train: 'legacy', motion_s: 2, seconds: 7 },
  { url: 'old_departure', role: 'opposite_departure', train: 'legacy', motion_s: 0.5, seconds: 8 },
  { url: 'old_wheels_open', role: 'rolling', train: 'legacy', space: 'open', speed_mph: 30, seconds: 9 },
  { url: 'old_wheels_tunnel', role: 'rolling', train: 'legacy', space: 'tunnel', speed_mph: 30, seconds: 10 },
];
const STEP_S = 0.1;
const LEVELS = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: 0, platformSide: 'left', platformStation: 'P', otherTrack: { shared: true, side: 'left' } };
const EAR = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 1, closingMps: 0 }) };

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

const context = new EngineContext(); // a page has one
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

/** The real engine with a player's train, and what is heard of the trains it is given. */
async function rideWith(player) {
  setTrain(player);
  context.sources.clear(); // the ride before is over
  const { createAudio, soundsOf } = await import('../src/audio/engine.js');
  const audio = await createAudio(soundsOf({ clips: CLIPS }, familyOf(player)));
  await audio.start();
  await audio.loadLater();
  const step = (trains, space = 'open') => {
    context.advance(STEP_S);
    audio.update({ levels: { ...LEVELS, space }, events: [] }, EAR, trains);
  };
  const clipOf = ({ buffer }) => CLIPS.find(({ seconds }) => seconds === buffer?.duration);
  return {
    quiet: (seconds) => { for (let t = 0; t < seconds; t += STEP_S) step([]); },
    /** The recordings of a role begun while these moments of a train go by. */
    during(role, moments) {
      const played = new Set();
      for (const moment of moments) {
        step([moment]);
        for (const source of context.sources) if (clipOf(source)?.role === role) played.add(clipOf(source).url);
      }
      return [...played];
    },
    /** The wheels of the train beside, once its loops have faded in: those that reach the speakers through its own side. */
    wheels(train, space) {
      for (let t = 0; t < 12; t += STEP_S) step([train], space);
      const beside = (node) => (node.kind === 'pan' && node.pan.value > 0.5) || [...node.to].some(beside);
      return [...new Set([...context.sources].filter((source) => source.loop && beside(source) && context.gainFrom(source) > 1e-3).map((source) => clipOf(source).url))];
    },
  };
}

const beside = (kind, id = kind) => ({ id, kind, lengthM: 214, standing: false, stationName: null, stoodS: 0, standLeftS: 0, speedMps: 13, nextStop: null, lastStop: null });
const arriving = (kind, id) => Array.from({ length: 30 }, (_, i) => ({ ...beside(kind, id), nextStop: { name: 'P', toStopM: 100 - i, inS: 3 - i * STEP_S } }));
const leaving = (kind, id) => [
  ...Array.from({ length: 5 }, () => ({ ...beside(kind, id), standing: true, stationName: 'P', stoodS: 20, standLeftS: 10, speedMps: 0 })),
  ...Array.from({ length: 10 }, (_, i) => ({ ...beside(kind, id), speedMps: i * STEP_S, lastStop: { name: 'P', sinceStopM: i * 0.1 } })),
];
const age = (kind) => (familyOf(kind) === 'legacy' ? 'old' : 'new');

for (const player of ['legacy', 'fotf']) {
  test(`with the ${player} train, ten trains on the other track come in and leave with their own kind's recordings`, async () => {
    const ride = await rideWith(player);
    // A new train meets only new ones (trains.js trainOfTrip); a legacy one meets every kind, trains led by C cars too.
    const kinds = player === 'fotf' ? ['fotf'] : Object.keys(TRAINS);
    for (let i = 0; i < 10; i++) {
      const kind = kinds[i % kinds.length];
      assert.deepEqual(ride.during('opposite_arrival', arriving(kind, i)), [`${age(kind)}_arrival`], `${kind} coming in`);
      ride.quiet(12);
      assert.deepEqual(ride.during('opposite_departure', leaving(kind, `${i}b`)), [`${age(kind)}_departure`], `${kind} leaving`);
      ride.quiet(12);
    }
  });
}

test('beside a legacy train each train rolls on the wheels of its own kind, in the open and in the subway', async () => {
  const ride = await rideWith('legacy');
  for (const space of ['open', 'tunnel']) {
    for (const kind of ['fotf', 'legacy', 'fotf']) {
      assert.deepEqual(ride.wheels(beside(kind), space), [`${age(kind)}_wheels_${space}`], `${kind} in the ${space}`);
      ride.quiet(12);
    }
  }
});

test('beside a new train a new one rolls on new wheels', async () => {
  const ride = await rideWith('fotf');
  assert.deepEqual(ride.wheels(beside('fotf'), 'open'), ['new_wheels_open']);
});
