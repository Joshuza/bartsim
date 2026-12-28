// The platform crowd is an underground one: its loops were made for a station hall. The library has no real,
// openly licensed crowd recorded on an open-air platform, so an open-air station has none, rather than the hall's.
// Underground it plays as before. The real src/audio/engine.js runs on a stand-in for Web Audio (as in stationSound.test.js).
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createRoute } from '../src/audio/route.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
const CROWD_S = 7; // the crowd clip's length, which tells its sources from the others
const PLATFORM = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, platformOffsetM: 0, platformSide: 'left', platformStation: 'P', otherTrack: { shared: true, side: 'left' } };
const EAR = { inside: true, sealed: false, train: 1, trainHz: 18000, cab: 1, platform: 1, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 0, closingMps: 0 }) };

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
  fetch: async () => new Response(new ArrayBuffer(CROWD_S)),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: [{ role: 'crowd', url: 'crowd', loop: true }] });
await audio.start();

const crowd = () => [...context.sources].filter(({ buffer }) => buffer.duration === CROWD_S).reduce((sum, source) => sum + context.gainFrom(source), 0);
function stand(platformOutdoors, space, forS = 3) {
  for (let at = 0; at < forS; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: { ...PLATFORM, space, heardSpace: space, platformOutdoors }, events: [] }, EAR, []);
  }
  return crowd();
}

test('the crowd is heard on an underground platform and not on an open-air one', () => {
  const underground = stand(false, 'station');
  assert.ok(underground > 0, 'underground the crowd is heard');
  assert.ok(stand(true, 'open') < underground * 0.01, 'in the open air it is gone');
  assert.ok(Math.abs(stand(false, 'station') / underground - 1) < 0.05, 'back underground it returns to its level');
});

test('the cues say whether the platform heard is in the open air or underground', () => {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214 });
  const centerline = { points, stations: [station('Hall', 0), station('Sky', 2500)], segments: [{ s0: 2000, s1: 3000, kind: 'at_grade' }] };
  const track = createTrack(centerline);
  const route = createRoute(track, centerline, null);
  const at = (s) => {
    const run = { ...createRun(track), phase: 'dwell' };
    run.train.s = s;
    return updateCues(createCues(), run, track, route).levels;
  };
  assert.deepEqual([at(107).platformStation, at(107).platformOutdoors], ['Hall', false]);
  assert.deepEqual([at(2607).platformStation, at(2607).platformOutdoors], ['Sky', true]);
});

// Standing with the doors open, the real car is no louder in any octave than with them shut, at 19th Street and 12th
// Street underground (BHF's ride 2T6JLMjyYZY, within 2 dB). The crowd loops made
// the game's 8 dB louder at 63 Hz and 6 dB at 125 Hz, as much as 7 dB over the car there (runs/ug_live, octabs.py):
// their low end is filtered off, the voices kept.
test('the crowd reaches the platform without its low end', () => {
  const filters = [];
  const walk = (node) => {
    if (node.kind === 'filter') filters.push(node);
    for (const next of node.to) walk(next);
  };
  for (const source of [...context.sources].filter(({ buffer }) => buffer.duration === CROWD_S)) walk(source);
  const highpass = [...new Set(filters)].filter((f) => f.type === 'highpass');
  assert.ok(highpass.length >= 2, `${highpass.length} high-pass filters on its way`);
  // A second-order high-pass, its Q in decibels as Web Audio has it.
  const db = (hz) => highpass.reduce((sum, f) => {
    const r = hz / f.frequency.value;
    const q = 10 ** (f.Q.value / 20);
    return sum + 10 * Math.log10(r ** 4 / ((1 - r ** 2) ** 2 + (r / q) ** 2));
  }, 0);
  assert.ok(db(63) < -25, `${db(63).toFixed(1)} dB at 63 Hz`);
  assert.ok(db(125) < -10, `${db(125).toFixed(1)} dB at 125 Hz`);
  assert.ok(db(250) > -2, `${db(250).toFixed(1)} dB at 250 Hz, where the voices start`);
});
