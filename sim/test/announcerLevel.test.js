// The train's announcer is lower at a stand and rises with the ride to its usual level, mixDb.train_voice, and never over
// it; the doors, which share the cab's bus, stay as they are. The real src/audio/engine.js runs on a
// stand-in for Web Audio.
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

const CLOSING = 'The doors are closing. Please stand clear of the doors.';
const audio = await createAudio({ clips: [{ role: 'announcement', voice: 'train', words: CLOSING, url: 'closing' }, { role: 'door_open', url: 'door' }] });
await audio.start();
await audio.loadLater();

/** How loud the sound an event starts is on its way to the speakers, in dB, with the train settled at a speed. */
async function levelDb(type, speedMph) {
  const update = (events = []) => {
    context.advance(FRAME_S);
    audio.update({ levels: { ...LEVELS, speedMph }, events }, EAR, []);
  };
  for (let at = 0; at < 6; at += FRAME_S) update();
  const earlier = new Set(context.sources);
  update([{ type, station: null }]);
  await new Promise((resolve) => { setTimeout(resolve, 20); }); // the recording is unpacked
  for (let at = 0; at < 1; at += FRAME_S) update();
  const started = [...context.sources].filter((source) => !earlier.has(source));
  assert.equal(started.length, 1, `${type} plays`);
  return 20 * Math.log10(context.gainFrom(started[0]));
}

test('the announcer is lower at a stand and has its usual level at speed', async () => {
  const [[, standDb]] = AUDIO.announcerDb;
  const standing = await levelDb('train_doors_closing', 0);
  const moving = await levelDb('train_doors_closing', 46);
  assert.ok(standDb < 0);
  assert.ok(Math.abs(standing - moving - standDb) < 0.3, `${(standing - moving).toFixed(1)} dB at a stand`);
});

test('the announcer is never over its one level setting', () => {
  assert.ok(AUDIO.announcerDb.every(([, db]) => db <= 0));
  assert.equal(AUDIO.announcerDb.at(-1)[1], 0);
});

/** The filters a sound passes on its way to the speakers. */
function filtersAfter(node, seen = new Set()) {
  if (seen.has(node)) return [];
  seen.add(node);
  return [...node.to].flatMap((next) => [...(next.kind === 'filter' ? [`${next.type} ${next.frequency.value}`] : []), ...filtersAfter(next, seen)]);
}

test('the announcer has its boom cut, and the doors do not', async () => {
  const lowCut = `highpass ${AUDIO.announcerLowCutHz}`;
  assert.ok(AUDIO.announcerLowCutHz > 125 && AUDIO.announcerLowCutHz < 350);
  const heard = async (type) => {
    const earlier = new Set(context.sources);
    await levelDb(type, 0);
    return filtersAfter([...context.sources].find((source) => !earlier.has(source)));
  };
  assert.ok((await heard('train_doors_closing')).includes(lowCut));
  assert.ok(!(await heard('doors_open')).includes(lowCut));
});

test('the doors do not change with the speed', async () => {
  assert.ok(Math.abs(await levelDb('doors_open', 0) - await levelDb('doors_open', 46)) < 0.1);
});
