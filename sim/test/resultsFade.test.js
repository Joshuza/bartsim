// With the results up the ride's sound used to go on for as long as they stayed: the cars' air, the
// platform, and a train still rolling past its last station at speed. Now the last announcement finishes, then it fades
// and the player stops, as for a pause. Leaving the results reloads the page.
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
];
const BYTES = { plain: 20, close: 12, open: 16 }; // each clip's file is this many bytes, which its decoded buffer carries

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
    async suspend() { this.state = 'suspended'; },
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

test('behind the results the sound fades once the last announcement is over, and the player stops', async (t) => {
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
  const levels = { speedMph: 30, power: 0, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  context.currentTime = 1;
  audio.update({ levels, events: [] }, ear, []);
  const wheels = context.sources.find((source) => source.buffer?.tag === BYTES.plain);
  assert.ok(gainOut(wheels, context.destination) > 0, 'the wheels are heard while the train rolls');

  t.mock.timers.enable({ apis: ['setTimeout'] });
  await audio.fadeAfterSpeech();
  assert.ok(gainOut(wheels, context.destination) < 1e-6, 'faded behind the results');
  assert.equal(context.state, 'running', 'the player still runs while it fades');
  t.mock.timers.tick(2000); // the fade
  t.mock.timers.tick(1000); // and the pause's own short wait (firstClick.js holdSound)
  assert.equal(context.state, 'suspended', 'then the player stops');
});
