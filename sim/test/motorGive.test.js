// Under power at 46 mph in the subway the passenger car had 4.6 dB too much at 63 Hz and 3.6 dB at 250 Hz,
// because the motor layer (the measured tones and the motor bed) played over wheel loops recorded under power, which
// hold the motors already. Those loops now make the motor layer give way; loops with no drive recorded keep it.
// The real src/audio/engine.js runs on a stand-in for the Web Audio context (as in bodyLayer.test.js).
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';

const RATE = 8000;
// A motor line heard from 5 to 60 mph, its level against the wheels at ride_reference_mph whatever the speed.
const TONES = { band_mph: 5, ride_reference_mph: 46, states: { power: { tracks: [], motor_lines: [{ hz_per_mph: 10, rel_db: -10, from_mph: 5, to_mph: 60 }] } } };
const CLIPS = [
  { role: 'rolling', url: 'plain', space: 'tunnel', speed_mph: 15, loop: true },
  { role: 'rolling', url: 'power', space: 'tunnel', speed_mph: 46, loop: true, drive: 'power' },
  { role: 'rolling', url: 'coast', space: 'tunnel', speed_mph: 46, loop: true, drive: 'coast' },
  { role: 'motor_bed', url: 'motor', loop: true },
];
const BYTES = { plain: 20, power: 8, coast: 12, motor: 16 }; // each clip's file is this many bytes, which its decoded buffer carries

/** An AudioParam that is at once where it is told to go. */
function param(value = 0) {
  const p = { value, setValueAtTime: (to) => { p.value = to; }, setTargetAtTime: (to) => { p.value = to; }, linearRampToValueAtTime: (to) => { p.value = to; }, cancelScheduledValues() {} };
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

test('the motor layer plays under power over wheel loops with no drive, and gives way over loops recorded under power', async (t) => {
  const audio = await engineWith(t, TONES);
  const ear = { inside: true, passenger: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const heard = (list) => list.filter((n) => !n.stopped).reduce((sum, n) => sum + gainOut(n, context.destination), 0);
  /** The motor bed and the tones as heard after `seconds` at a speed under power in a passenger car. */
  const ride = (speedMph, seconds) => {
    const levels = { speedMph, power: 1, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
    for (let i = 0; i < seconds * 10; i++) {
      context.currentTime += 0.1;
      audio.update({ levels, events: [] }, ear, []);
    }
    return { bed: heard(context.sources.filter((s) => s.buffer?.tag === BYTES.motor)), tones: heard(context.oscillators) };
  };

  const plain = ride(15, 5);
  assert.ok(plain.bed > 0 && plain.tones > 0, `over loops with no drive: bed ${plain.bed}, tones ${plain.tones}`);
  const powered = ride(46, 6);
  assert.ok(powered.bed < plain.bed * 0.05, `bed ${powered.bed} against ${plain.bed}`);
  assert.ok(powered.tones < plain.tones * 0.05, `tones ${powered.tones} against ${plain.tones}`);
});

test('riding from a legacy A or B car into a C car, the one\'s motors give way to the other\'s without a gap', async (t) => {
  const { CAR } = await import('../src/config.js');
  const only = (hz_per_mph) => ({ power: { tracks: [], motor_lines: [{ hz_per_mph, rel_db: -10, from_mph: 5, to_mph: 60 }] } });
  CAR.cCars = [4];
  t.after(() => (CAR.cCars = null));
  const before = context.oscillators.length;
  const audio = await engineWith(t, { ...TONES, states: only(10), c_car_states: only(20) });
  const ear = { inside: true, passenger: true, car: 3, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, distance: () => 0, side: () => 0 };
  const levels = { speedMph: 15, power: 1, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  const heard = (seconds) => {
    for (let i = 0; i < seconds * 10; i++) {
      context.currentTime += 0.1;
      audio.update({ levels, events: [] }, ear, []);
    }
    return context.oscillators.slice(before).map((tone) => gainOut(tone, context.destination));
  };

  const inB = heard(5);
  ear.car = 4;
  const between = heard(0.3);
  const inC = heard(5);
  ear.inside = false;
  const beside = heard(5);

  assert.ok(inB[0] > 0 && inB[1] === 0);
  assert.ok(between[0] > 0.2 * inB[0] && between[1] > 0.2 * inB[0], `both are heard on the way: ${between}`);
  assert.ok(inC[1] > 0.8 * inB[0] && inC[0] < 0.01 * inB[0]);
  assert.ok(beside[1] > beside[0] && beside[0] > 0, 'from outside the next cars are heard too');
});
