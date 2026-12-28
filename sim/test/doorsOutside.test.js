// Inside a car, the sounds from outside it come in louder while its doors stand open: a train going by on the
// other track, as the platform already did (listener.js THROUGH_THE_CAR), and in the rain, the rain outside in place of
// the rain on the roof. The real src/audio/engine.js runs on a stand-in for Web Audio (as in stationTrain.test.js).
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { THROUGH_THE_CAR } from '../src/audio/listener.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATE = 8000;
const FRAME_S = 1 / 30;
// Each clip's file is as many bytes as its recording is seconds long, which is how the test tells them apart.
const CLIPS = [
  { role: 'passing', url: 'passing', seconds: 5 },
  { role: 'rolling', url: 'rolling', space: 'open', speed_mph: 50, loop: true, seconds: 7 },
  { role: 'rain', variant: 'roof_heavy', url: 'rain_roof', loop: true, seconds: 9 },
  { role: 'rain', variant: 'bed_heavy', url: 'rain_outside', loop: true, seconds: 11 },
];
// The train stands at an open-air station; no platform is heard, so only the other train and the rain are.
const LEVELS = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
const EAR = { inside: true, train: 1, trainHz: 18000, cab: 1, platform: 1, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 0.5, side: 0, closingMps: 0 }) };
const SHUT = { ...EAR, sealed: true };
const OPEN = { ...EAR, sealed: false };
const LIFT = 1 / THROUGH_THE_CAR;
const PASSING = { id: 7, lengthM: 214, speedMps: 20, standing: false, nextStop: null, lastStop: null };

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
    return Object.assign(this.createGain(), { connect: (next) => next }); // reverb is left out of what is heard
  }
  createWaveShaper() { return this.createDynamicsCompressor(); }
  createDynamicsCompressor() {
    return Object.assign(this.createGain(), Object.fromEntries(['threshold', 'knee', 'ratio', 'attack', 'release'].map((name) => [name, {}])));
  }
}

// The rain's loops wander in level at random (weatherSound.js); held at the middle, they stay at their own levels here.
Math.random = () => 0.5;
const context = new EngineContext();
const seconds = Object.fromEntries(CLIPS.map((clip) => [clip.url, clip.seconds]));
const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch };
Object.assign(globalThis, {
  window: { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } },
  document: { referrer: '' },
  AudioContext: function AudioContext() { return context; },
  fetch: async (url) => new Response(new ArrayBuffer(seconds[String(url).split('/').at(-1)])),
});
test.after(() => Object.assign(globalThis, before));
const { createAudio } = await import('../src/audio/engine.js');
const audio = await createAudio({ clips: CLIPS.map(({ seconds: _, ...clip }) => clip) });
await audio.start();
await audio.loadLater();
audio.setWeather({ rain: 1 });
// The rain's recordings come in, a few turns of the event loop later (more of them under load): until the roof's plays.
for (let tries = 0; tries < 200 && ![...context.sources].some(({ buffer }) => buffer?.duration === seconds.rain_roof); tries += 1) {
  await new Promise((resolve) => setTimeout(resolve, 10));
  audio.update({ levels: LEVELS, events: [] }, SHUT, []);
}

const heard = (url) => [...context.sources].filter(({ buffer }) => buffer.duration === seconds[url]).reduce((sum, source) => sum + context.gainFrom(source), 0);
function stand(ear, nearby, forS = 3) {
  for (let at = 0; at < forS; at += FRAME_S) {
    context.advance(FRAME_S);
    audio.update({ levels: LEVELS, events: [] }, ear, nearby);
  }
  return { passing: heard('passing'), rolling: heard('rolling'), roof: heard('rain_roof'), outside: heard('rain_outside') };
}

// The glides take about 0.5 s; in 0.6 s the wheels' own slow wander (layers.js, 1.5 dB at 0.07 Hz) moves them under 5 %.
const STEP_S = 0.6;

test('inside a standing car, a train on the other track comes in louder while the doors stand open', () => {
  assert.equal(stand(SHUT, []).rolling, 0, 'the player\'s own wheels are silent at a stand');
  stand(SHUT, [PASSING]);
  const shut = stand(SHUT, [PASSING], STEP_S);
  const open = stand(OPEN, [PASSING], STEP_S);
  const shutAgain = stand(SHUT, [PASSING], STEP_S);
  assert.ok(shut.passing > 0 && shut.rolling > 0, 'with the doors shut the other train is heard');
  for (const key of ['passing', 'rolling']) {
    const up = open[key] / shut[key];
    const down = shutAgain[key] / shut[key];
    assert.ok(Math.abs(up / LIFT - 1) < 0.08, `its ${key} sound comes in by 1 / THROUGH_THE_CAR with the doors open (x${up.toFixed(2)})`);
    assert.ok(Math.abs(down - 1) < 0.08, `and goes back down when they shut (x${down.toFixed(2)})`);
  }
});

test("inside a standing car in the rain, the rain outside is heard while the doors stand open, and the roof's while they are shut", () => {
  const shut = stand(SHUT, [], 2);
  const open = stand(OPEN, [], 2);
  const shutAgain = stand(SHUT, [], 2);
  // The rain outside is still heard faintly through the shut car, and the roof's faintly through open doors.
  assert.ok(shut.roof > 0 && shut.outside < shut.roof / 5, 'with the doors shut the rain is the rain on the roof');
  assert.ok(open.outside > 0 && open.roof < open.outside / 2, 'with them open, the rain outside');
  assert.ok(shutAgain.roof > 0 && shutAgain.outside < shutAgain.roof / 5, 'and the roof again once they shut');
});
