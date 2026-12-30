// In a passenger car the subway's wheels are a real ride's, the car body's rumble in them, so the film's bore drone
// (the body layer) is left out there; the cab view keeps it, as the film was heard from the cab. The real
// src/audio/engine.js runs on a stand-in for the Web Audio context (as in tubeRoar.test.js), whose clock the test moves.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';

const RATE = 8000;
const CLIPS = [
  { role: 'rolling', url: 'tunnel', space: 'tunnel', speed_mph: 46, loop: true },
  { role: 'body', url: 'body', speed_mph: 46, loop: true },
];
const TAG = { tunnel: 8, body: 16 }; // each clip's file is this many bytes, which its decoded buffer carries

/** An AudioParam that is at once where it is told to go. */
function param(value = 0) {
  const p = { value, setValueAtTime: (to) => { p.value = to; }, setTargetAtTime: (to) => { p.value = to; }, linearRampToValueAtTime: (to) => { p.value = to; }, cancelScheduledValues() {} };
  return p;
}

function makeContext() {
  const sources = [];
  const node = (type, extra = {}) => {
    const made = { type, to: new Set(), connect: (next) => (made.to.add(next), next), disconnect: (next) => (next ? made.to.delete(next) : made.to.clear()), ...extra };
    return made;
  };
  const buffer = (channels, length, tag) => {
    const data = Array.from({ length: channels }, () => new Float32Array(length).fill(0.1));
    return { tag, length, sampleRate: RATE, duration: length / RATE, numberOfChannels: channels, getChannelData: (i) => data[i] };
  };
  return {
    sources, state: 'suspended', currentTime: 0, sampleRate: RATE, destination: node('speakers'),
    async resume() { this.state = 'running'; },
    decodeAudioData: async (bytes) => buffer(1, RATE, bytes.byteLength),
    createBuffer: (channels, length) => buffer(channels, length),
    createGain: () => node('gain', { gain: param(1) }),
    createBiquadFilter: () => node('filter', { frequency: param(), gain: param(), Q: param() }),
    createStereoPanner: () => node('pan', { pan: param() }),
    createConvolver: () => node('reverb'),
    createWaveShaper() { return this.createDynamicsCompressor(); },
    createDynamicsCompressor: () => node('limiter', { threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() }),
    createBufferSource() {
      const source = node('source', { playbackRate: param(1), start() {}, stop() { source.stopped = true; } });
      sources.push(source);
      return source;
    },
  };
}

/** The summed gain of every dry way from a node to the speakers. */
function gainOut(from, to, gain = 1) {
  if (from === to) return gain;
  if (from.type === 'reverb') return 0;
  const here = from.type === 'gain' ? gain * from.gain.value : gain;
  return [...from.to].reduce((sum, next) => sum + gainOut(next, to, here), 0);
}

test('in a passenger car the body layer is left out, the subway recordings carrying their own; the cab keeps it', async (t) => {
  const context = makeContext();
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async (url) => new Response(new ArrayBuffer(TAG[String(url).split('/').pop()] ?? 4)));
  const { createAudio } = await import('../src/audio/engine.js');

  const audio = await createAudio({ clips: CLIPS });
  await audio.start();
  const levels = { speedMph: 46, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const heard = (tag) => context.sources.filter((s) => s.buffer?.tag === tag && !s.stopped).reduce((sum, s) => sum + gainOut(s, context.destination), 0);
  const ride = (passenger, seconds, stepS = 0.1) => {
    const ear = { inside: true, passenger, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
    for (let i = 0; i < seconds * 10; i++) {
      context.currentTime += stepS;
      audio.update({ levels, events: [] }, ear, []);
    }
  };

  ride(false, 3);
  assert.ok(heard(TAG.body) > 0 && heard(TAG.tunnel) > 0, 'in the cab the wheels and the body are heard');
  const bodyBefore = heard(TAG.body);
  const wheelsBefore = heard(TAG.tunnel);
  levels.stationEntry = 1;
  ride(false, 0.1, 0);
  const wheelDropDb = 20 * Math.log10(heard(TAG.tunnel) / wheelsBefore);
  assert.ok(Math.abs(wheelDropDb + 6) < 0.5, `wheels changed by ${wheelDropDb.toFixed(2)} dB`);
  assert.ok(Math.abs(20 * Math.log10(heard(TAG.body) / bodyBefore)) < 0.5, 'the body drone keeps its level');
  levels.stationEntry = 0;
  ride(true, 3);
  assert.ok(heard(TAG.tunnel) > 0, 'in a passenger car the wheels are heard');
  assert.equal(heard(TAG.body), 0, 'and not the body');
});
