// The Transbay Tube has a roar of its own: while the train is in the Tube, the wheels heard are the loops cut
// from a real ride through it, and the tunnel's loops fade away; out of it, the other way round. The real
// src/audio/engine.js runs on a stand-in for the Web Audio context (as in hornLevel.test.js), whose clock the test moves.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';

const RATE = 8000;
const CLIPS = [
  { role: 'rolling', url: 'tunnel', space: 'tunnel', speed_mph: 50, loop: true },
  { role: 'rolling', url: 'tube', space: 'tube', speed_mph: 70, loop: true },
];
const TAG = { tunnel: 8, tube: 16 }; // each clip's file is this many bytes, which its decoded buffer carries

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

test('in the Transbay Tube its own roar takes over from the tunnel wheels, over AUDIO.tubeFadeS, and gives way after', async (t) => {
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
  const ear = { inside: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const levels = { speedMph: 68, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const heard = (tag) => context.sources.filter((s) => s.buffer?.tag === tag && !s.stopped).reduce((sum, s) => sum + gainOut(s, context.destination), 0);
  const ride = (tube, seconds) => {
    for (let i = 0; i < seconds * 10; i++) {
      context.currentTime += 0.1;
      audio.update({ levels: { ...levels, tube }, events: [] }, ear, []);
    }
  };

  ride(false, 3);
  assert.ok(heard(TAG.tunnel) > 0, 'in a tunnel the tunnel wheels are heard');
  assert.equal(heard(TAG.tube), 0, 'and no Tube roar');
  const tunnelBefore = heard(TAG.tunnel);

  ride(true, AUDIO.tubeFadeS / 2);
  const halfway = [heard(TAG.tunnel), heard(TAG.tube)];
  assert.ok(halfway[0] > 0 && halfway[1] > 0, 'halfway in, both are heard');

  ride(true, AUDIO.tubeFadeS);
  assert.ok(heard(TAG.tube) > 0, 'in the Tube its roar is heard');
  assert.ok(heard(TAG.tunnel) < 0.35 * tunnelBefore, `and the tunnel wheels have gone (${(heard(TAG.tunnel) / tunnelBefore).toFixed(2)} of before; only what plays under 70 mph is left)`);

  ride(false, AUDIO.tubeFadeS + 0.5);
  assert.equal(heard(TAG.tube), 0, 'out of the Tube its roar is gone');
  assert.ok(Math.abs(heard(TAG.tunnel) / tunnelBefore - 1) < 0.25, 'and the tunnel wheels are back');
});

test('the wheels of a space the trip does not start in come later, and fade in where the train already is', async (t) => {
  const context = makeContext();
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  const OPEN = 24;
  const fetched = [];
  t.mock.method(globalThis, 'fetch', async (url) => {
    const name = String(url).split('/').pop();
    fetched.push(name);
    return new Response(new ArrayBuffer({ ...TAG, outside: OPEN }[name] ?? 4));
  });
  const { firstClick } = await import('../src/audio/firstClick.js');
  firstClick().context = () => context; // the page of the test above had its own player
  const { createAudio } = await import('../src/audio/engine.js');
  const audio = await createAudio({ clips: [...CLIPS, { role: 'rolling', url: 'outside', space: 'open', speed_mph: 50, loop: true }] }, undefined, undefined, [], 'station');
  assert.deepEqual(fetched, ['tunnel']);
  await audio.start();
  const ear = { inside: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const levels = { speedMph: 50, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: null, platformSide: 'left', platformWaiting: 0, otherTrack: { shared: false } };
  const ride = (more = {}, seconds = 3) => {
    for (let i = 0; i < seconds * 10; i++) {
      context.currentTime += 0.1;
      audio.update({ levels: { ...levels, ...more }, events: [] }, ear, []);
    }
  };
  const playing = (tag) => context.sources.filter((source) => source.buffer?.tag === tag && !source.stopped);
  ride({ space: 'tunnel', heardSpace: 'tunnel' }, 1);
  const inTunnel = playing(TAG.tunnel);
  ride();
  assert.ok(playing(TAG.tunnel).length > inTunnel.length, 'until its own are in, the open air has the tunnel wheels, not silence');
  const atStart = []; // what each new loop is heard at as it starts
  const make = context.createBufferSource;
  context.createBufferSource = () => {
    const source = make.call(context);
    source.start = () => atStart.push(gainOut(source, context.destination));
    return source;
  };
  assert.equal(audio.laterIn, false);
  await audio.loadLater();
  assert.equal(audio.laterIn, true);
  assert.deepEqual(fetched.toSorted(), ['outside', 'tube', 'tunnel']);
  assert.ok(inTunnel.length > 0 && inTunnel.every((source) => !source.stopped), 'the tunnel has no new recordings, so its wheels play on');
  ride();
  assert.ok(playing(OPEN).length > 0 && playing(TAG.tunnel).every((source) => inTunnel.includes(source)), 'the open air has its own wheels now');
  ride({ space: 'tunnel', heardSpace: 'tunnel', tube: true, speedMph: 68 }, AUDIO.tubeFadeS + 1);
  assert.ok(playing(TAG.tube).length > 0, 'and the Tube its roar');
  assert.ok(atStart.length > 0 && atStart.every((gain) => gain === 0), 'each starts from silence');
});
