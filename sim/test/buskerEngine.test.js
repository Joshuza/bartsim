// The engine plays the busker's guitar: not fetched with the rest, only once a busker plays (people.busker,
// passed in the cues' levels), heard while they play near the listener, and stopped when they are left behind. The real
// src/audio/engine.js runs on a stand-in for the Web Audio context (as in tubeRoar.test.js). Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';

const RATE = 8000;
const CLIPS = [
  { role: 'rolling', url: 'tunnel', space: 'tunnel', speed_mph: 50, loop: true },
  { role: 'busker', url: 'busker', loop: false },
];
const TAG = { tunnel: 8, busker: 24 }; // each clip's file is this many bytes, which its decoded buffer carries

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

test('the busker is fetched when one first plays, heard near them, and stopped when they are left behind', async (t) => {
  const context = makeContext();
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  const fetched = [];
  t.mock.method(globalThis, 'fetch', async (url) => {
    fetched.push(String(url).split('/').pop());
    return new Response(new ArrayBuffer(TAG[String(url).split('/').pop()] ?? 4));
  });
  const { createAudio } = await import('../src/audio/engine.js');

  const audio = await createAudio({ clips: CLIPS });
  await audio.start();
  const ear = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, distance: () => 0, side: () => 0, toPoint: () => ({ distance: 2, side: 0 }) };
  const levels = { speedMph: 0, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'station', heardSpace: 'station', platformOffsetM: 0, platformSide: 'left', platformStation: 'Powell St', otherTrack: { shared: true, side: 'left' } };
  // From past each take's own fade (playOnce), which this stand-in's params would take straight to its end.
  const past = (source) => [...source.to].flatMap((take) => [...take.to]);
  const heard = () => context.sources.filter((s) => s.buffer?.tag === TAG.busker && !s.stopped).flatMap(past).reduce((sum, n) => sum + gainOut(n, context.destination), 0);
  const frames = async (busker, count) => {
    for (let i = 0; i < count; i++) {
      context.currentTime += 0.1;
      audio.update({ levels: { ...levels, busker }, events: [] }, ear, []);
      await new Promise((done) => setImmediate(done));
    }
  };

  await frames(null, 5);
  assert.ok(!fetched.includes('busker'), 'not fetched with the rest');
  assert.equal(heard(), 0);
  await frames({ x: 0, y: 0, z: 2 }, 5);
  assert.deepEqual(fetched.filter((f) => f === 'busker'), ['busker'], 'fetched once, when a busker plays');
  assert.ok(heard() > 0, 'heard near them');
  await frames(null, 3);
  assert.equal(heard(), 0, 'stopped once left behind');
});
