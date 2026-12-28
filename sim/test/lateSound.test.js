// The train's sound comes in after the drive has begun, or stops without being asked to. The real sound.js and
// engine.js run on a stand-in for the Web Audio context, with the files held back until a test lets them go.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AUDIO } from '../src/config.js';
import { createTrack } from '../src/track.js';

const RATE = 8000;
const param = () => ({ value: 0, setValueAtTime() {}, setTargetAtTime() {}, linearRampToValueAtTime() {}, cancelScheduledValues() {} });
const node = (extra = {}) => ({ connect: (next) => next, disconnect() {}, ...extra });
const buffer = (bytes) => ({ size: bytes, length: RATE, sampleRate: RATE, duration: 1, numberOfChannels: 1, getChannelData: () => new Float32Array(RATE).fill(0.1) });
const playing = new Set();
class Context extends EventTarget {
  state = 'suspended';
  currentTime = 0;
  sampleRate = RATE;
  destination = node();
  refuses = false; // as while a phone call goes on
  become(state) {
    if (this.state === state) return;
    this.state = state;
    this.dispatchEvent(new Event('statechange'));
  }
  async resume() {
    if (this.refuses) throw new Error('interrupted');
    this.become('running');
  }
  async suspend() { this.become('suspended'); }
  decodeAudioData = async (bytes) => buffer(bytes.byteLength);
  createBuffer = () => buffer(0);
  createGain = () => node({ gain: param() });
  createBiquadFilter = () => node({ frequency: param(), gain: param(), Q: param() });
  createStereoPanner = () => node({ pan: param() });
  createConvolver = () => node();
  createWaveShaper() { return this.createDynamicsCompressor(); }
  createDynamicsCompressor = () => node({ threshold: param(), knee: param(), ratio: param(), attack: param(), release: param() });
  createBufferSource() {
    const source = node({ playbackRate: param(), start: () => playing.add(source), stop: () => playing.delete(source) });
    return source;
  }
}
const SIZE = { 'held.m4a': 24, 'rolling.m4a': 8, 'chime.m4a': 16 };
const CLIPS = [
  { role: 'rolling', url: 'rolling.m4a', space: 'tunnel', speed_mph: 50, loop: true },
  { role: 'door_chime', url: 'chime.m4a' },
  { role: 'horn_held', url: 'held.m4a' },
];
const points = [];
for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
const centerline = { points, stations: ['A', 'B'].map((name, i) => ({ name, gtfs_stop_id: name, s_center: 107 + i * 2500, s_platform_start: i * 2500, s_platform_end: 214 + i * 2500 })) };
const hornSounds = () => [...playing].some((source) => source.buffer.size === SIZE['held.m4a']);
const until = async (done) => { for (let i = 0; i < 200 && !done(); i++) await new Promise((r) => setTimeout(r, 5)); assert.ok(done(), String(done)); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/** A page with its own sound: `open()` lets the manifest through, `down` is the files that fail. */
async function page(t) {
  const before = { window: globalThis.window, document: globalThis.document, AudioContext: globalThis.AudioContext, fetch: globalThis.fetch, error: console.error };
  t.after(() => { console.error = before.error; Object.assign(globalThis, before); });
  console.error = () => {};
  playing.clear();
  const context = new Context();
  const label = { textContent: '' };
  const down = new Set();
  let open;
  const opened = new Promise((resolve) => (open = resolve));
  globalThis.window = Object.assign(new EventTarget(), { location: { origin: 'http://sim', pathname: '/' } });
  globalThis.document = { referrer: '', getElementById: (id) => (id === 'sound-status' ? label : null) };
  globalThis.AudioContext = function AudioContext() { return context; };
  globalThis.fetch = async (url) => {
    const name = new URL(url, 'http://sim').pathname.slice(1);
    if (name.endsWith('manifest.json')) { await opened; if (down.has('manifest')) return new Response('busy', { status: 503 }); return Response.json({ clips: CLIPS }); }
    if (down.has(name)) throw new TypeError('Failed to fetch');
    return new Response(new ArrayBuffer(SIZE[name] ?? 8));
  };
  const { firstClick } = await import('../src/audio/firstClick.js');
  firstClick().context = () => context; // one page after another in this file: each has its own player
  const { createSound } = await import('../src/audio/sound.js');
  const sound = createSound(createTrack(centerline), centerline, null);
  const press = () => window.dispatchEvent(new Event('keydown'));
  return { context, label, down, open, sound, press };
}

test('a sound that comes in after the drive has begun still gets its later recordings: the horn is not silent', async (t) => {
  const { sound, open, press } = await page(t);
  press();
  sound.loadAnnouncements();
  sound.loadLater(); // game.js, once, after the opening move
  open();
  await until(() => sound.engine?.running);
  await wait(20);
  sound.horn(true);
  assert.ok(hornSounds());
  sound.horn(false);
});

test('a horn held before its recording is in sounds as soon as it is', async (t) => {
  const { sound, open, press } = await page(t);
  press();
  open();
  await until(() => sound.engine?.running);
  sound.horn(true);
  assert.ok(!hornSounds());
  sound.loadLater();
  await until(hornSounds);
  sound.horn(false);
});

test('a pause before the sound is in keeps it silent until the pause is over', async (t) => {
  const { sound, open, press, context } = await page(t);
  press();
  sound.hold();
  open();
  await until(() => sound.engine);
  await wait(150);
  assert.equal(context.state, 'suspended');
  press(); // in the pause menu
  await wait(20);
  assert.equal(context.state, 'suspended');
  sound.release();
  await until(() => sound.engine.running);
});

test('a player the browser stops comes back at once if it may, else at the next press, and says so meanwhile', async (t) => {
  const { sound, open, press, context, label } = await page(t);
  press();
  open();
  await until(() => sound.engine?.running);
  context.become('suspended');
  await until(() => sound.engine.running);
  context.refuses = true;
  context.become('interrupted');
  await wait(20);
  const run = { message: '' };
  sound.follow(run, 0);
  sound.follow(run, 500);
  assert.equal(run.message, '', 'a start takes a moment');
  sound.follow(run, 1600);
  assert.match(run.message, /press a key for sound/);
  assert.match(label.textContent, /waiting/);
  press();
  await wait(20);
  assert.equal(sound.engine.running, false);
  context.refuses = false;
  press();
  await until(() => sound.engine.running);
  sound.follow(run, 1700);
  assert.equal(label.textContent, 'on');
});

test('a pause that ends while the picture is lost leaves the sound off until the scenery is back, and the other way round', async (t) => {
  const { sound, open, press, context } = await page(t);
  press();
  open();
  await until(() => sound.engine?.running);
  sound.hold('picture'); // a graphics card reset (game.js)
  sound.hold(); // Esc
  sound.release(); // Resume, with the train still standing
  await until(() => context.state === 'suspended');
  sound.release('picture');
  await until(() => sound.engine.running);
  sound.hold('picture');
  sound.hold();
  sound.release('picture'); // the scenery is back behind the pause menu
  await until(() => context.state === 'suspended');
  sound.release();
  await until(() => sound.engine.running);
});

test('a press in the pause menu does not start a player that was paused', async (t) => {
  const { sound, open, press, context } = await page(t);
  press();
  open();
  await until(() => sound.engine?.running);
  sound.hold();
  await until(() => context.state === 'suspended');
  press();
  await wait(20);
  assert.equal(context.state, 'suspended');
});

test('recordings that did not come are asked for again, and the settings say that some are missing', async (t) => {
  const { retryS } = AUDIO;
  t.after(() => (AUDIO.retryS = retryS));
  AUDIO.retryS = [0.03, 0.03];
  const { sound, open, press, down, label } = await page(t);
  down.add('held.m4a');
  press();
  open();
  await until(() => sound.engine?.running);
  sound.loadLater();
  await until(() => sound.engine.incomplete);
  sound.follow({ message: '' }, 0);
  assert.match(label.textContent, /some recordings did not load/);
  down.clear();
  await until(() => !sound.engine.incomplete);
  sound.follow({ message: '' }, 0);
  assert.equal(label.textContent, 'on');
  sound.horn(true);
  assert.ok(hornSounds());
  sound.horn(false);
});

test('a server that refuses the list of sounds is asked again: the ride starts silent and gets its sound', async (t) => {
  const { retryS } = AUDIO;
  t.after(() => (AUDIO.retryS = retryS));
  AUDIO.retryS = [0.03, 0.03];
  const { sound, open, press, down, label } = await page(t);
  down.add('manifest');
  press();
  sound.loadLater();
  open();
  await until(() => sound.settled); // the loading screen does not wait
  assert.equal(label.textContent, 'failed');
  down.clear();
  await until(() => sound.engine?.running);
  assert.equal(label.textContent, 'on');
  await wait(20);
  sound.horn(true);
  assert.ok(hornSounds());
  sound.horn(false);
});

test('the results fade the sound out, which is not taken for a player the browser stopped', async (t) => {
  const { sound, open, press, context, label } = await page(t);
  press();
  open();
  await until(() => sound.engine?.running);
  sound.engine.fadeAfterSpeech = async () => sound.engine.hold(); // at once, not after the last line and its fade
  sound.fadeAfterSpeech();
  await until(() => context.state === 'suspended');
  const run = { message: '' };
  sound.follow(run, 0);
  sound.follow(run, 5000);
  assert.equal(run.message, '');
  assert.equal(label.textContent, 'on');
});
