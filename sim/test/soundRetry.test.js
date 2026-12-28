// A server that refuses sounds for a while, as the site did just after an upload: each one comes back during the
// same ride, none is heard late or twice, and the console says nothing that asks a player to worry. The real
// src/audio/engine.js runs on a stand-in for the Web Audio context (as in tubeRoar.test.js). Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { AUDIO } from '../src/config.js';

const RATE = 8000;
const PLACE = { from: 'A', toward: 'B', m: [100, 200] };
const CLIPS = [
  { role: 'rolling', url: 'tunnel', space: 'tunnel', speed_mph: 40, loop: true },
  { role: 'hvac', url: 'hvac', loop: true },
  { role: 'crowd', url: 'crowd', loop: true },
  { role: 'motor_bed', url: 'motor', loop: true },
  { role: 'body', url: 'body', speed_mph: 40, loop: true },
  { role: 'escalator', url: 'escalator', loop: true },
  { role: 'freeway', url: 'freeway', stations: ['A'], loop: true },
  { role: 'passing', url: 'passing' },
  { role: 'flange', url: 'flange', place: PLACE },
  { role: 'door_open', url: 'door_open' },
  { role: 'rain', url: 'rain', variant: 'light', loop: true },
  { role: 'busker', url: 'busker' },
];
const NAMES = [...CLIPS.map(({ url }) => url), 'tones']; // a file's size, which its decoded buffer carries, is its place here
const TONES = readFileSync(new URL('../../assets/audio/traction_tones.json', import.meta.url));
const LOOPS = ['tunnel', 'hvac', 'crowd', 'motor', 'body', 'escalator', 'freeway'];

const param = (value = 0) => ({ value, setValueAtTime() {}, setTargetAtTime() {}, linearRampToValueAtTime() {}, cancelScheduledValues() {} });

function makeContext(playing, rate = RATE, seen = {}) {
  const node = (extra = {}) => ({ connect: (next) => next, disconnect() {}, ...extra });
  const buffer = (channels, length, size, sampleRate = RATE) => {
    const data = Array.from({ length: channels }, () => new Float32Array(length).fill(0.1));
    return { name: NAMES[size - 1], length, sampleRate, duration: length / sampleRate, numberOfChannels: channels, getChannelData: (i) => (seen.read?.(), data[i]) };
  };
  return {
    state: 'suspended', currentTime: 0, sampleRate: rate, destination: node(),
    async resume() { this.state = 'running'; },
    decodeAudioData: async (bytes) => buffer(1, 20 * RATE, bytes.byteLength),
    createBuffer: (channels, length) => buffer(channels, length, 0, rate),
    createGain: () => node({ gain: param(1) }),
    createBiquadFilter: () => node({ frequency: param(), gain: param(), Q: param() }),
    createStereoPanner: () => node({ pan: param() }),
    createConvolver: () => ({ ...node(), set buffer(response) { seen.reverb?.(response); } }),
    createPeriodicWave: () => ({}),
    createOscillator: () => node({ frequency: param(), detune: param(), setPeriodicWave() {}, start() {}, stop() {} }),
    createWaveShaper() { return this.createDynamicsCompressor(); },
    createDynamicsCompressor: () => node({ threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() }),
    createBufferSource() {
      const source = node({ playbackRate: param(1), start: () => playing.push(source), stop: () => playing.splice(playing.indexOf(source) >>> 0, 1) });
      return source;
    },
  };
}

const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const until = async (done) => { for (let i = 0; i < 200 && !done(); i++) await wait(5); assert.ok(done(), String(done)); };
const LEVELS = {
  speedMph: 40, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'tunnel', heardSpace: 'tunnel', platformOffsetM: null, platformSide: 'left',
  platformStation: null, otherTrack: { shared: true, side: 'left' }, between: null, busker: null,
};
const EAR = { inside: true, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: true, s: 0, movingMps: 18, distance: () => 0, side: () => 0, toPoint: () => ({ distance: 2, side: 0 }), toTrain: () => ({ distance: 2, level: 1, closingMps: 0, side: -1 }) };

/** The engine with `down`, the files the server refuses now, and `playing`, what is playing. */
async function ride(t, refused, { rain = false, retryS = [0.03, 0.03], rate, seen } = {}) {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, retryS: AUDIO.retryS };
  t.after(() => {
    const { retryS: was, ...globals } = before;
    AUDIO.retryS = was;
    Object.assign(globalThis, globals);
  });
  AUDIO.retryS = retryS;
  const [playing, said, down] = [[], [], new Set(refused)];
  t.mock.method(console, 'error', (...words) => said.push(words.join(' ')));
  const context = makeContext(playing, rate, seen);
  globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
  globalThis.document = { referrer: '' };
  globalThis.AudioContext = function AudioContext() { return context; };
  t.mock.method(globalThis, 'fetch', async (url) => {
    const name = String(url).split('/').pop();
    if (down.has(name)) return new Response('busy', { status: 503 });
    return name === 'tones' ? new Response(TONES) : new Response(new ArrayBuffer(NAMES.indexOf(name) + 1));
  });
  const { createAudio } = await import('../src/audio/engine.js');
  const { firstClick } = await import('../src/audio/firstClick.js');
  firstClick().context = () => context; // each test its own player
  const audio = await createAudio({ clips: CLIPS, traction_tones: 'tones' });
  if (rain) audio.setWeather({ rain: 0.3, storm: 0 });
  await audio.start();
  await audio.loadLater();
  const frames = (count, levels = {}, events = [], nearby = []) => {
    for (let i = 0; i < count; i++) {
      context.currentTime += 0.1;
      audio.update({ levels: { ...LEVELS, ...levels }, events: i ? [] : events }, EAR, nearby);
    }
  };
  const count = (name) => playing.filter((source) => source.buffer?.name === name).length;
  return { audio, down, playing, said, frames, count, context };
}

test('every loop a server refused comes back in the same ride, once', async (t) => {
  const { audio, down, frames, count, said } = await ride(t, [...LOOPS, 'tones']);
  frames(5);
  assert.deepEqual(LOOPS.map(count), LOOPS.map(() => 0));
  assert.ok(audio.incomplete);
  down.clear();
  await until(() => !audio.incomplete);
  frames(30, { speedMph: 25, power: 1 }); // under power, or the motors' rumble is silent
  for (const name of LOOPS) assert.ok(count(name) >= 1, `${name} plays`);
  for (const name of ['hvac', 'crowd', 'motor', 'body', 'escalator', 'freeway']) assert.equal(count(name), 1, name);
  assert.deepEqual(said, [], 'nothing in the console');
});

test('the motor tones that did not load count as missing, and are asked for again', async (t) => {
  const { audio, down } = await ride(t, ['tones']);
  assert.ok(audio.incomplete);
  down.clear();
  await until(() => !audio.incomplete);
});

test('a door sound that comes back is heard the next time the doors open, not when it arrives', async (t) => {
  const { audio, down, frames, count } = await ride(t, ['door_open']);
  frames(1, { speedMph: 0 }, [{ type: 'doors_opening' }, { type: 'door_open' }]);
  down.clear();
  await until(() => !audio.incomplete);
  frames(5, { speedMph: 0 });
  assert.equal(count('door_open'), 0);
});

test('a sound that comes back leaves those already playing alone: no train heard twice, none for good', async (t) => {
  const { audio, down, frames, count } = await ride(t, ['door_open']);
  const train = { id: 't', speedMps: 18, distance: 2, level: 1, closingMps: 0, side: -1, alongside: true, noseM: 0 };
  const curve = { between: { from: 'A', toward: 'B', m: 150, gapM: 1000 } };
  frames(1);
  frames(5, curve, [], [train]);
  assert.deepEqual([count('passing'), count('flange')], [1, 1]);
  down.clear();
  await until(() => !audio.incomplete);
  frames(5, curve, [], [train]);
  assert.deepEqual([count('passing'), count('flange')], [1, 1], 'still one of each');
  frames(5);
  assert.deepEqual([count('passing'), count('flange')], [0, 0], 'and none once they are past');
});

test("a curve's sound that arrives while the train is in the curve waits for the next time", async (t) => {
  const { audio, down, frames, count } = await ride(t, ['flange']);
  const curve = { between: { from: 'A', toward: 'B', m: 150, gapM: 1000 } };
  frames(5, curve);
  down.clear();
  await until(() => !audio.incomplete);
  frames(5, curve);
  assert.equal(count('flange'), 0);
  frames(1);
  frames(1, curve);
  assert.equal(count('flange'), 1);
});

test('rain that begins after the last retry is asked for again too', async (t) => {
  const { audio, down } = await ride(t, ['rain']);
  await wait(10);
  audio.setWeather({ rain: 0.3, storm: 0 });
  await until(() => audio.incomplete);
  down.clear();
  await until(() => !audio.incomplete);
});

test("the busker's guitar that was refused is asked for again", async (t) => {
  const { down, frames, count, context } = await ride(t, ['busker']);
  const busker = { busker: { x: 0, y: 0, z: 2 } };
  frames(1, busker);
  await wait(20);
  down.clear();
  context.currentTime += 31;
  for (let i = 0; i < 5; i++) {
    frames(1, busker);
    await wait(5);
  }
  assert.equal(count('busker'), 1);
});

test('what never comes is said once, after the last try', async (t) => {
  const { said } = await ride(t, ['hvac', 'crowd', 'tones']);
  await until(() => said.length > 0);
  await wait(30);
  assert.equal(said.length, 1);
  assert.match(said[0], /3 sound files/);
});

test('a sound that starts while driving is made ready over several frames, and its loops before they start', async (t) => {
  const { requestAnimationFrame } = globalThis;
  t.after(() => Object.assign(globalThis, { requestAnimationFrame }));
  let [frame, reads, over] = [0, 0, false];
  const timer = setInterval(() => (frame += 1), 1);
  t.after(() => {
    over = true; // what is still being made ready may finish
    clearInterval(timer);
  });
  globalThis.requestAnimationFrame = (then) => {
    const asked = frame;
    const look = () => (over || frame > asked ? then() : setTimeout(look, 0));
    look();
  };
  const madeIn = [];
  // At this rate even the shortest reverb is more than a frame's share of work.
  const seen = { reverb: () => madeIn.push(frame), read: () => (reads += 1) };
  const { audio, frames } = await ride(t, [], { rate: 384000, seen });
  assert.equal(madeIn.length, 6);
  assert.equal(new Set(madeIn).size, 6, `one a frame, not ${madeIn}`);
  await until(() => audio.laterIn);
  reads = 0;
  frames(5, { platformStation: 'A' });
  assert.equal(reads, 0, 'no loop is made ready as it starts');
});
