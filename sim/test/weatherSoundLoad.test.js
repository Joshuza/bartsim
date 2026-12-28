// The rain and thunder are fetched only for a trip with rain: 10.8 MB a dry trip never plays, which came in with
// the first view. The real src/audio/engine.js runs on a stand-in for the Web Audio context, with fetch counted.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';

const RATE = 8000;
const param = () => ({ value: 0, setValueAtTime() {}, setTargetAtTime() {}, linearRampToValueAtTime() {}, cancelScheduledValues() {} });
const node = (extra = {}) => ({ connect: (next) => next, disconnect() {}, ...extra });
const buffer = () => ({ length: RATE, sampleRate: RATE, duration: 1, numberOfChannels: 1, getChannelData: () => new Float32Array(RATE).fill(0.1) });
const context = {
  state: 'suspended', currentTime: 0, sampleRate: RATE, destination: node(),
  async resume() { this.state = 'running'; },
  decodeAudioData: async () => buffer(),
  createBuffer: buffer,
  createGain: () => node({ gain: param() }),
  createBiquadFilter: () => node({ frequency: param(), gain: param(), Q: param() }),
  createStereoPanner: () => node({ pan: param() }),
  createConvolver: () => node(),
  createWaveShaper() { return this.createDynamicsCompressor(); },
  createDynamicsCompressor: () => node({ threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() }),
  createBufferSource: () => node({ playbackRate: param(), start() {}, stop() {} }),
};
const CLIPS = [
  { role: 'horn_held', url: 'held.m4a' },
  { role: 'rain', variant: 'screen', url: 'rain.m4a' },
  { role: 'thunder', url: 'thunder.m4a' },
  { role: 'wiper', url: 'wiper.m4a' },
];
const WEATHER = ['/rain.m4a', '/thunder.m4a', '/wiper.m4a'];
const asked = [];
globalThis.window = { addEventListener() {}, removeEventListener() {}, location: { origin: 'http://sim', pathname: '/' } };
globalThis.document = { referrer: '' };
globalThis.AudioContext = function AudioContext() { return context; };
globalThis.fetch = async (url) => {
  const path = new URL(url, 'http://sim').pathname;
  asked.push(path);
  return path.endsWith('manifest.json') ? Response.json({ clips: CLIPS }) : new Response(new ArrayBuffer(8));
};
const { createAudio } = await import('../src/audio/engine.js');
const weatherAsked = () => asked.filter((path) => WEATHER.includes(path)).sort();

test('a dry trip never fetches the rain and thunder; a wet one fetches them with the later sounds', async () => {
  for (const rain of [0, 1]) {
    asked.length = 0;
    const audio = await createAudio({ clips: CLIPS });
    audio.setWeather({ rain });
    await audio.start();
    await audio.loadLater();
    assert.ok(asked.includes('/held.m4a'), 'the other later sounds still come');
    assert.deepEqual(weatherAsked(), rain ? WEATHER : []);
  }
});

test('rain set once the later sounds are in fetches its sounds then', async () => {
  asked.length = 0;
  const audio = await createAudio({ clips: CLIPS });
  audio.setWeather({ rain: 0 });
  await audio.start();
  await audio.loadLater();
  audio.setWeather({ rain: 1 });
  audio.setWeather({ rain: 1 });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.deepEqual(weatherAsked(), WEATHER, 'once each');
});

test('light rain fetches nothing only a storm plays, and a storm no light rain', async () => {
  const kinds = [['rain', 'bed_light'], ['rain', 'bed_heavy'], ['rain', 'gust_in'], ['rain', 'screen'], ['thunder', 'near'], ['wiper', 'sweep']];
  const clips = kinds.map(([role, variant]) => ({ role, variant, url: `${variant}.m4a` }));
  const fetchedIn = async (audio, rain) => {
    asked.length = 0;
    audio.setWeather({ rain });
    await new Promise((resolve) => setTimeout(resolve, 10));
    return asked.map((path) => path.slice(1, -4)).sort();
  };
  const light = await createAudio({ clips });
  await light.start();
  await light.loadLater();
  assert.deepEqual(await fetchedIn(light, 0.5), ['bed_light', 'screen', 'sweep']);
  assert.deepEqual(await fetchedIn(light, 1), ['bed_heavy', 'gust_in', 'near'], 'a storm that comes later brings the rest');
  const storm = await createAudio({ clips });
  await storm.start();
  await storm.loadLater();
  assert.deepEqual(await fetchedIn(storm, 1), ['bed_heavy', 'gust_in', 'near', 'screen', 'sweep']);
});

test('a storm keeps one near and one far thunder unpacked, and fetches another as one is heard', async (t) => {
  const clips = [['near', 'n1'], ['near', 'n2'], ['near', 'n3'], ['far', 'f1'], ['far', 'f2']].map(([variant, name]) => ({ role: 'thunder', variant, url: `${name}.m4a` }));
  const audio = await createAudio({ clips });
  audio.setWeather({ rain: 1 });
  await audio.start();
  asked.length = 0;
  await audio.loadLater();
  const kinds = () => asked.map((path) => path[1]).sort().join('');
  assert.equal(kinds(), 'fn', 'one of each');
  const ear = { inside: false, train: 1, trainHz: 18000, cab: 1, platform: 1, sealed: false, s: 0, distance: () => 0, side: () => 0, toPoint: () => ({ distance: 2, side: 0 }) };
  const levels = { speedMph: 0, frictionBrake: 0, electricBrake: 0, squeal: 0, tube: false, space: 'open', heardSpace: 'open', platformOffsetM: 0, platformSide: 'left', platformStation: null, otherTrack: { shared: true, side: 'left' } };
  audio.update({ levels, events: [] }, ear, []);
  const played = [];
  const make = context.createBufferSource;
  t.after(() => { context.createBufferSource = make; });
  context.createBufferSource = () => {
    const source = make();
    played.push(source);
    return source;
  };
  for (let i = 0; i < 6; i++) {
    const before = asked.length;
    audio.thunder({ near: true, delayS: 1 });
    await new Promise((resolve) => setTimeout(resolve, 5));
    assert.equal(asked.length, before + 1, 'the next one is fetched as this one is heard');
  }
  assert.equal(new Set(played.map((source) => source.buffer)).size, 6, 'each clap is the recording fetched last');
  const near = asked.filter((path) => path[1] === 'n');
  assert.ok(near.every((path, i) => path !== near[i - 1]), `never the same one twice running: ${near}`);
});
