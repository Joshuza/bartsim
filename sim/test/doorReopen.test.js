// Doors opened again before the leaves meet (operation.js reopen) take their closing sound with them:
// its thud used to sound over the reopened doors. A train that moves off again within a moment of
// stopping no longer vents its brake air as it goes.
// The real src/audio/engine.js runs on a stand-in for the Web Audio context (as in motorGive.test.js).
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';

const RATE = 8000;
// A motor line heard from 5 to 60 mph, its level against the wheels at ride_reference_mph whatever the speed.
const CLIPS = [
  { role: 'rolling', url: 'plain', space: 'tunnel', speed_mph: 15, loop: true },
  { role: 'door_close', url: 'close' },
  { role: 'door_open', url: 'open' },
  { role: 'air_release', url: 'air' },
];
const BYTES = { plain: 20, close: 12, open: 16, air: 24 }; // each clip's file is this many bytes, which its decoded buffer carries

/** An AudioParam that keeps its events (and is at once where it is told to go). */
function param(value = 0) {
  const p = { value, events: [] };
  for (const kind of ['setValueAtTime', 'setTargetAtTime', 'linearRampToValueAtTime']) {
    p[kind] = (to, time) => { p.value = to; p.events.push({ kind, value: to, time }); };
  }
  p.cancelScheduledValues = (time) => { p.events = p.events.filter((event) => event.time < time); };
  return p;
}

function makeContext() {
  const sources = [];
  const oscillators = [];
  const node = (type, extra = {}) => {
    const made = { type, to: new Set(), connect: (next) => (made.to.add(next), next), disconnect: (next) => (next ? made.to.delete(next) : made.to.clear()), ...extra };
    return made;
  };
  const buffer = (channels, length, tag) => {
    const data = Array.from({ length: channels }, () => new Float32Array(length).fill(0.1));
    return { tag, length, sampleRate: RATE, duration: length / RATE, numberOfChannels: channels, getChannelData: (i) => data[i] };
  };
  return {
    sources, oscillators, state: 'suspended', currentTime: 0, sampleRate: RATE, destination: node('speakers'),
    async resume() { this.state = 'running'; },
    decodeAudioData: async (bytes) => buffer(1, RATE, bytes.byteLength),
    createBuffer: (channels, length) => buffer(channels, length),
    createGain: () => node('gain', { gain: param(1) }),
    createBiquadFilter: () => node('filter', { frequency: param(), gain: param(), Q: param() }),
    createStereoPanner: () => node('pan', { pan: param() }),
    createConvolver: () => node('reverb'),
    createWaveShaper() { return this.createDynamicsCompressor(); },
    createDynamicsCompressor: () => node('limiter', { threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() }),
    createOscillator() {
      const oscillator = node('oscillator', { frequency: param(), start() {} });
      oscillators.push(oscillator);
      return oscillator;
    },
    createBufferSource() {
      const source = node('source', { playbackRate: param(1), start() {}, stop(when) { source.stopped = true; source.stoppedAt = when; } });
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

const context = makeContext(); // one for both tests, as a page has one

/** The engine on the stand-in, with these tones. */
async function engineWith(t, tones) {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async (url) => {
    const name = String(url).split('/').pop();
    return name === 'tones.json' ? Response.json(tones) : new Response(new ArrayBuffer(BYTES[name] ?? 4));
  });
  const { createAudio } = await import('../src/audio/engine.js');
  const audio = await createAudio({ clips: CLIPS, traction_tones: 'tones.json' });
  await audio.start();
  return audio;
}

test('doors opened again while closing fade their closing sound, and air due at a stop the train has left is not vented', async (t) => {
  const context = makeContext();
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async (url) => new Response(new ArrayBuffer(BYTES[String(url).split('/').pop()] ?? 4)));
  const { createAudio } = await import('../src/audio/engine.js');
  const audio = await createAudio({ clips: CLIPS });
  await audio.start();
  const ear = { inside: true, passenger: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const levels = { speedMph: 0, power: 0, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const frame = (events) => {
    context.currentTime += 0.1;
    audio.update({ levels, events }, ear, []);
  };
  frame([]);
  frame([{ type: 'doors_close', shutInS: 3.2 }]);
  const closing = context.sources.find((source) => source.buffer?.tag === BYTES.close);
  assert.ok(closing, 'the closing sound is started');
  frame([]);
  frame([{ type: 'doors_open' }]);
  const now = context.currentTime;
  const level = [...closing.to][0].gain;
  const loudAgain = level.events.filter((event) => event.time >= now && event.value > 0.01);
  assert.deepEqual(loudAgain, [], 'nothing after the reopening brings it back');
  assert.ok(closing.stoppedAt !== undefined && closing.stoppedAt < now + 1.5, `stopped at ${closing.stoppedAt}`);

  // A stop, then away again before the air vents.
  frame([{ type: 'brakes_stopped' }]);
  const air = context.sources.find((source) => source.buffer?.tag === BYTES.air);
  assert.ok(air, 'the air is due');
  levels.speedMph = 2;
  frame([]);
  const airLevel = [...air.to][0].gain;
  assert.deepEqual(airLevel.events.filter((event) => event.time >= context.currentTime && event.value > 0.01), [], 'it never rises');
  assert.ok(air.stoppedAt !== undefined && air.stoppedAt < context.currentTime + 1, `stopped at ${air.stoppedAt}`);
});
