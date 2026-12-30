// The horn is as loud from outside the cars as in the cab: it takes neither the cab-view balance nor the one of a train
// beside the track, whose trim gives back what its filters cut from the wheels (R2-3, config.js outsideEq). The real
// src/audio/engine.js runs on a stand-in for the Web Audio context, and the way from the horn to the speakers is added up.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';

const RATE = 8000;
const CLIP_RMS_DB = -20; // the level every clip is brought to (layers.js), so its own gain is its place in the mix
const toDb = (gain) => 20 * Math.log10(gain);

/** An AudioParam that is at once where it is told to go. The clock stands at 0, and a fade set to begin later is left out. */
function param(value = 0) {
  const set = (to) => { p.value = to; };
  const glideTo = (to, when) => { if (when <= 0 || to > 0) p.value = to; };
  const p = { value, setValueAtTime: set, setTargetAtTime: glideTo, linearRampToValueAtTime: set, cancelScheduledValues() {} };
  return p;
}

function makeContext() {
  const sources = [];
  const node = (type, extra = {}) => {
    const made = { type, to: new Set(), connect: (next) => (made.to.add(next), next), disconnect: (next) => made.to.delete(next), ...extra };
    return made;
  };
  const buffer = (channels, length) => {
    const data = Array.from({ length: channels }, () => new Float32Array(length).fill(10 ** (CLIP_RMS_DB / 20)));
    return { length, sampleRate: RATE, duration: length / RATE, numberOfChannels: channels, getChannelData: (i) => data[i] };
  };
  return {
    sources, state: 'suspended', currentTime: 0, sampleRate: RATE, destination: node('speakers'),
    async resume() { this.state = 'running'; },
    decodeAudioData: async () => buffer(1, RATE),
    createBuffer: buffer,
    createGain: () => node('gain', { gain: param(1) }),
    createBiquadFilter: () => node('filter', { frequency: param(), gain: param(), Q: param() }),
    createStereoPanner: () => node('pan', { pan: param() }),
    createConvolver: () => node('reverb'),
    createWaveShaper: () => node('gain', { gain: param(2) }), // its curve undoes the halving before it (addCeiling)
    createDynamicsCompressor: () => node('limiter', { threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() }),
    createBufferSource() {
      const source = node('source', { playbackRate: param(1), start() {}, stop() {} });
      sources.push(source);
      return source;
    },
  };
}

/** Every dry way from a node to the speakers: the gains on it multiplied, and the filters it meets. */
function waysOut(from, to, gain = 1, filters = 0) {
  if (from === to) return [{ gain, filters }];
  if (from.type === 'reverb') return [];
  const [here, met] = [from.type === 'gain' ? gain * from.gain.value : gain, filters + (from.type === 'filter')];
  return [...from.to].flatMap((next) => waysOut(next, to, here, met));
}

// One stand-in for both tests: the engine keeps the first context it makes (firstClick.js).
const context = makeContext();

test('the horn is as loud from outside as in the cab, past every filter', async (t) => {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async () => new Response(new ArrayBuffer(8)));
  const { createAudio } = await import('../src/audio/engine.js');

  const audio = await createAudio({ clips: [{ role: 'horn_held', url: 'held' }] });
  await audio.start();
  await audio.loadLater();
  const levels = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const heardDb = (inside) => {
    audio.update({ levels, events: [] }, { inside, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: inside, s: 0, distance: () => 0, side: () => 0 }, []);
    context.sources.length = 0;
    audio.horn(true);
    const ways = context.sources.map((source) => waysOut(source, context.destination));
    audio.horn(false);
    assert.equal(ways.length, 1, 'one horn sound, the Fleet of the Future blast');
    for (const way of ways) assert.deepEqual(way.map((w) => w.filters), [0], 'one dry way, with no filter on it');
    return ways.map(([way]) => toDb(way.gain / AUDIO.volume));
  };
  const [cab, outside] = [heardDb(true), heardDb(false)];
  assert.ok(Math.abs(cab[0] - AUDIO.mixDb.horn_held) < 0.01, `in the cab it plays at ${cab[0].toFixed(2)} dB`);
  assert.ok(Math.abs(outside[0] - cab[0]) < 0.01, `outside it plays ${(outside[0] - cab[0]).toFixed(2)} dB over the cab's`);
});

test('the air horn plays on its own key at its own level, louder than the electronic horn, and both can sound at once', async (t) => {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext };
  t.after(() => Object.assign(globalThis, before));
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async () => new Response(new ArrayBuffer(8)));
  const { createAudio } = await import('../src/audio/engine.js');

  const audio = await createAudio({ clips: [{ role: 'horn_held', url: 'held' }, { role: 'air_horn', url: 'air' }] });
  await audio.start();
  await audio.loadLater();
  const levels = { speedMph: 0, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const ear = { inside: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const at = (space, heardSpace = space) => audio.update({ levels: { ...levels, space, heardSpace }, events: [] }, ear, []);
  at('open');
  context.sources.length = 0;
  audio.airHorn(true);
  assert.equal(context.sources.length, 1, 'the air horn alone');
  const [air] = context.sources.map((source) => waysOut(source, context.destination));
  assert.deepEqual(air.map((w) => w.filters), [0], 'one dry way, with no filter on it, as the electronic horn');
  assert.ok(Math.abs(toDb(air[0].gain / AUDIO.volume) - AUDIO.mixDb.air_horn) < 0.01);
  assert.ok(AUDIO.mixDb.air_horn > AUDIO.mixDb.horn_held, 'louder than the electronic horn');
  audio.horn(true);
  assert.equal(context.sources.length, 2, 'the electronic horn sounds beside it');
  for (const source of context.sources) {
    const [level] = source.to;
    const [hornBus] = level.to;
    const send = [...hornBus.to].find((node) => [...node.to].some((next) => next.type === 'reverb'));
    assert.ok(send, 'both horns feed the echo');
    const [echo] = send.to;
    const [wet] = echo.to;
    for (const [space, heardSpace, expected, boostDb] of [
      ['open', 'open', 0, 0], ['tunnel', 'open', 1, 3], ['box', 'box', 1, 3],
      ['station', 'station', 1, 0], ['cut', 'tunnel', 0, 0], ['open', 'open', 0, 0],
    ]) {
      at(space, heardSpace);
      assert.equal(send.gain.value, expected, `echo input in ${space}`);
      assert.equal(wet.gain.value, expected, `echo output in ${space}`);
      assert.ok(Math.abs(toDb(hornBus.gain.value) - boostDb) < 0.01, `horn boost in ${space}`);
    }
    assert.equal(echo.normalize, false, 'echo taps keep their relative gain');
    const response = echo.buffer.getChannelData(0);
    const taps = [0.19, 0.37, 0.59].map((s) => response[Math.round(s * RATE)]);
    assert.ok(taps[0] > taps[1] && taps[1] > taps[2] && taps[2] > 0, 'three fading repeats');
    assert.ok(waysOut([...echo.to][0], context.destination).length, 'the repeats reach the master mix');
  }
  audio.horn(false);
  audio.airHorn(false);
});
