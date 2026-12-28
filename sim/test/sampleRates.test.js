// The sound at every output rate a player may have: a Bluetooth headset in a call runs at 16 or 24 kHz, a studio card at
// 96. No filter is set above half the rate, the most it can hold: Chrome logs a warning each time, 190 a second.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createBusker } from '../src/audio/busker.js';
import { createHorn } from '../src/audio/horn.js';
import { createClipBank, impulseResponse, loudestMomentS } from '../src/audio/layers.js';
import { recordedSwell } from '../src/audio/opposite.js';
import { createPassingPlayer } from '../src/audio/passing.js';
import { createRollingBy } from '../src/audio/rollingBy.js';
import { createWeatherSound } from '../src/audio/weatherSound.js';
import { BUSKER_SOUND } from '../src/peopleStaff.js';
import { FakeContext, recording } from './fakeAudio.js';

const RATES = [16000, 24000, 44100, 48000, 96000];
const FRAME_S = 1 / 30;
const TRAIN = { id: 1, level: 1, speedMps: 20, side: 1, toStation: 0, closingMps: 5 };

function contextAt(sampleRate) {
  const context = new FakeContext();
  context.sampleRate = sampleRate;
  context.resume = async () => {};
  context.decodeAudioData = async (bytes) => recording(bytes.byteLength, context.sampleRate);
  context.createBuffer = (channels, length) => {
    const data = Array.from({ length: channels }, () => new Float32Array(length));
    return { length, duration: length / context.sampleRate, getChannelData: (i) => data[i] };
  };
  context.createConvolver = () => {
    const reverb = context.createGain();
    context.reverbs = [...(context.reverbs ?? []), reverb];
    // How loud a browser makes it (Web Audio spec, calculateNormalizationScale): less, the higher the output's rate.
    Object.defineProperty(reverb, 'buffer', { set: ({ length }) => (reverb.gain.value = Math.sqrt(length) * 0.00125 * (44100 / context.sampleRate)) });
    return reverb;
  };
  context.createWaveShaper = () => context.createGain();
  context.createDynamicsCompressor = () => Object.assign(context.createGain(), Object.fromEntries(['threshold', 'knee', 'ratio', 'attack', 'release'].map((name) => [name, {}])));
  return context;
}

for (const rate of RATES) {
  const clip = (seconds, more = {}) => ({ buffer: recording(seconds, rate), gain: 0.5, ...more });

  test(`${rate} Hz: no filter is set above half the rate by the trains beside, the weather or the busker`, async () => {
    const context = contextAt(rate);
    const passing = createPassingPlayer(context, [clip(5)], context.destination);
    const bank = (space, to) => createClipBank(context, [clip(4, { speedMph: 40 })], to);
    const beside = createRollingBy(context, bank, bank, context.destination);
    const weather = createWeatherSound(context, context.destination, [clip(4, { role: 'rain', variant: 'bed_heavy' }), clip(3, { role: 'thunder', variant: 'near' })]);
    const busker = createBusker(context, BUSKER_SOUND, [context.destination], async () => clip(4), () => 0);
    weather.setWeather({ rain: 1, storm: 1 });
    for (let i = 0; i < 20; i++) {
      passing.update([TRAIN], 1, 20);
      beside.update([TRAIN], 1, true);
      weather.update(true, { inside: i > 10, sealed: i > 15 });
      busker.update({ x: 0, y: 0, z: 0 }, { sealed: false, platform: 1, toPoint: () => ({ distance: 2, side: 0 }) });
      if (i === 3) weather.thunder({ near: true, delayS: 0.3 });
      context.advance(FRAME_S);
      await Promise.resolve();
    }
    assert.deepEqual([...new Set(context.overLimit)], []);
    assert.ok(context.heard > 0.1, 'and it is all heard');
  });

  test(`${rate} Hz: the horn's loop, the reverb and the moments found in recordings are the same as at any other`, () => {
    const context = contextAt(rate);
    createHorn(context, context.destination, () => clip(2, { loopS: [0.108375, 0.856364] })).press(true);
    const [{ loopStart, loopEnd }] = context.sources;
    assert.ok(Math.abs(loopStart - 0.108375) < 1 / rate && Math.abs(loopEnd - 0.856364) < 1 / rate);
    const response = impulseResponse(context, 0.8);
    assert.ok(Math.abs(response.duration - 0.8) < 2 / rate);
    assert.ok(response.getChannelData(0).every(Number.isFinite));
    const loudAt2 = Float32Array.from({ length: 4 * rate }, (_, i) => Math.sin((2 * Math.PI * 200 * i) / rate) * (Math.abs(i / rate - 2) < 0.2 ? 1 : 0.1));
    assert.ok(Math.abs(loudestMomentS(loudAt2, rate) - 2) < 0.13);
    const { stepS, levels } = recordedSwell(loudAt2, rate);
    assert.ok(Math.abs(levels.length * stepS - 4) <= stepS && levels.every(Number.isFinite));
  });
}

const page = contextAt(48000); // a page has one player for all its rides (firstClick.js)
/** A ride with the whole engine, heard outside, in the cab and from far off: how loud the reverb was in each against the rest. */
async function ride(t, rate) {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch };
  t.after(() => Object.assign(globalThis, before));
  t.mock.method(Math, 'random', () => 0.5); // levels wander at random and with the clock: here every ride wanders alike
  const context = Object.assign(page, { sampleRate: rate, overLimit: [], heardTime: 0, reverbs: [] });
  context.sources.clear();
  Object.assign(globalThis, {
    window: { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } },
    document: { referrer: '' },
    AudioContext: function AudioContext() { return context; },
    fetch: async () => new Response(new ArrayBuffer(4)),
  });
  const { createAudio } = await import('../src/audio/engine.js');
  const audio = await createAudio({ clips: [
    { url: 'crowd', role: 'crowd', loop: true },
    { url: 'open', role: 'rolling', space: 'open', speed_mph: 40, loop: true },
    { url: 'tunnel', role: 'rolling', space: 'tunnel', speed_mph: 40, loop: true },
  ] });
  await audio.start();
  await audio.loadLater();
  const levels = { speedMph: 40, frictionBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: 0, platformSide: 'left', platformStation: 'P', otherTrack: { shared: true, side: 'left' } };
  const ear = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, movingMps: 0, distance: () => 0, side: () => 0, toTrain: () => ({ level: 1, side: 1, closingMps: 0 }) };
  const echo = [];
  for (const place of [{}, { inside: true, sealed: true }, { trainHz: 6000 }]) {
    for (let i = 0; i < 5; i++) {
      context.advance(FRAME_S);
      audio.update({ levels, events: [] }, { ...ear, ...place }, []);
    }
    context.advance(5);
    const all = context.heard;
    const was = context.reverbs.map(({ gain }) => gain.value);
    for (const { gain } of context.reverbs) gain.value = 0;
    echo.push(all / context.heard - 1);
    context.reverbs.forEach(({ gain }, i) => (gain.value = was[i]));
  }
  return { echo, overLimit: [...new Set(context.overLimit)] };
}

test('the whole engine at every rate: no filter over half of it, and the reverb as loud as at 48000 Hz', async (t) => {
  const { echo: usual } = await ride(t, 48000);
  for (const rate of RATES) {
    const { echo, overLimit } = await ride(t, rate);
    assert.deepEqual(overLimit, [], `${rate} Hz`);
    echo.forEach((level, i) => assert.ok(level > 0.005 && Math.abs(level / usual[i] - 1) < 0.02, `${rate} Hz, place ${i}: ${level} against ${usual[i]}`));
  }
});
