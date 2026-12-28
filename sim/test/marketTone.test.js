// Along Market Street the new train's wheels are duller at 2 to 4 kHz than in the Berkeley subway, whose ride the
// subway loops come from: Bart Hawk Films' ride (2T6JLMjyYZY) is 3.7 to 4 dB lower there in a passenger car.
// One cut, a peaking filter on the player's train set by AUDIO.stretches (toneDb), never a lift. The real
// src/audio/engine.js runs on a stand-in for the Web Audio context (as in bodyLayer.test.js).
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';

const RATE = 8000;
const CLIPS = [{ role: 'rolling', url: 'tunnel', space: 'tunnel', speed_mph: 46, loop: true }];
const TAG = { tunnel: 8 }; // each clip's file is this many bytes, which its decoded buffer carries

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
    sources, pans: [], state: 'suspended', currentTime: 0, sampleRate: RATE, destination: node('speakers'),
    async resume() { this.state = 'running'; },
    decodeAudioData: async (bytes) => buffer(1, RATE, bytes.byteLength),
    createBuffer: (channels, length) => buffer(channels, length),
    createGain: () => node('gain', { gain: param(1) }),
    createBiquadFilter: () => node('filter', { frequency: param(), gain: param(), Q: param() }),
    createStereoPanner() { this.pans.push(node('pan', { pan: param() })); return this.pans.at(-1); },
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

/** The peaking filters on every dry way from a node to the speakers. */
function peaksOut(from, to, found = new Set()) {
  if (from === to || from.type === 'reverb') return found;
  if (from.type === 'peaking') found.add(from);
  for (const next of from.to) peaksOut(next, to, found);
  return found;
}

/** Every filter that a node's sound passes. */
function filtersOut(from, found = new Set()) {
  if (from.frequency) found.add(from);
  for (const next of from.to) filtersOut(next, found);
  return found;
}

test('no stretch makes the train brighter: a stretch tone is a cut or nothing', () => {
  for (const { stations, toneDb = 0 } of AUDIO.stretches) assert.ok(toneDb <= 0, `${stations}: ${toneDb}`);
});

test('between Embarcadero and Powell the wheels pass a 4 dB cut at 2.5 kHz, both ways; elsewhere it is flat', async (t) => {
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
  const ear = { inside: true, passenger: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const ride = (from, toward) => {
    levels.between = { from, toward, m: 300, gapM: 600 };
    for (let i = 0; i < 100; i++) {
      context.currentTime += 0.1;
      audio.update({ levels, events: [] }, ear, []);
    }
    const wheels = context.sources.find((s) => s.buffer?.tag === TAG.tunnel && !s.stopped);
    return [...peaksOut(wheels, context.destination)].filter((f) => Math.abs(f.frequency.value - 2500) < 1);
  };

  for (const [from, toward] of [['Embarcadero', 'Montgomery Street'], ['Montgomery Street', 'Powell Street'], ['Powell Street', 'Montgomery Street']]) {
    const cuts = ride(from, toward);
    assert.equal(cuts.length, 1, `${from} to ${toward}: one 2.5 kHz filter on the wheels' way`);
    assert.equal(cuts[0].gain.value, -4, `${from} to ${toward}`);
    assert.ok(Math.abs(cuts[0].Q.value - 0.7) < 1e-9);
  }
  const [flat] = ride('Ashby', 'Downtown Berkeley');
  assert.equal(flat.gain.value, 0, 'the Berkeley subway is as recorded');

  // The other track's trains are panned, the rest is mono: a filter both pass keeps two channels, or Firefox may click.
  const shared = new Set(context.pans.flatMap((pan) => [...filtersOut(pan)]));
  assert.ok(shared.size >= 5, `${shared.size} filters behind a pan`);
  for (const filter of shared) assert.deepEqual([filter.channelCount, filter.channelCountMode], [2, 'explicit'], filter.type);
});
