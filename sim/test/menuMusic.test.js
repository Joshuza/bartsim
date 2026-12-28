// The music of the main menu (src/ui/menuMusic.js): it waits for the player's first press, loops, and stops for the drive.
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';

let page;
/** Just enough of a browser: a page that hears presses, a file server and an audio context that notes what is asked of it. */
beforeEach((context) => {
  context.mock.timers.enable({ apis: ['setTimeout'] });
  page = { heard: {}, fetched: [], sources: [], levels: [], contexts: [] };
  globalThis.document = { hidden: false, addEventListener: (name, f) => (page.heard[name] = f) };
  globalThis.fetch = async (url) => (page.fetched.push(url), { ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  globalThis.AudioContext = class {
    constructor() {
      Object.assign(this, { state: 'running', currentTime: 0, destination: {} });
      page.contexts.push(this);
    }
    decodeAudioData = async () => ({});
    createGain = () => ({ gain: { value: 0, setTargetAtTime: (level) => page.levels.push(level) }, connect: (to) => to });
    createBufferSource() {
      const source = { connect: (to) => to, start: (when = 0, at = 0) => (source.startedAt = at) };
      page.sources.push(source);
      return source;
    }
    resume = async () => (this.state = 'running');
    suspend = async () => (this.state = 'suspended');
    close = async () => (this.state = 'closed');
  };
});
const { createMenuMusic, LOOP_S } = await import('../src/ui/menuMusic.js');
const settled = () => new Promise((resolve) => setImmediate(resolve));
const music = (settings = { volume: 0.8, muted: false }) => createMenuMusic(() => settings);

test('nothing is fetched before the first press, then the opening plays once and the rest loops', async () => {
  music().show(true);
  await settled();
  assert.deepEqual(page.fetched, []);
  page.heard.pointerdown();
  await settled();
  assert.equal(page.fetched.length, 1);
  const [source] = page.sources;
  assert.ok(source.loop);
  assert.equal(source.startedAt, 0);
  assert.ok(source.loopStart > 0);
  assert.ok(Math.abs(source.loopEnd - source.loopStart - LOOP_S) < 1e-9);
  assert.ok(page.levels.at(-1) > 0);
});

test('it fades out and frees its memory when the trip loads, and plays again on the next menu', async (context) => {
  const menu = music();
  menu.show(true);
  page.heard.keydown();
  await settled();
  menu.show(false);
  assert.equal(page.levels.at(-1), 0);
  context.mock.timers.tick(10_000);
  assert.equal(page.contexts[0].state, 'closed');
  menu.show(true);
  await settled();
  assert.equal(page.sources.length, 2);
});

test('a trip chosen while the music still loads keeps it silent', async () => {
  const menu = music();
  menu.show(true);
  page.heard.keydown();
  menu.show(false);
  await settled();
  assert.equal(page.sources.length, 0);
});

test('a trip chosen and loaded before the music has come closes it without a note', async (context) => {
  let arrive;
  globalThis.fetch = () => new Promise((resolve) => (arrive = resolve));
  const menu = music();
  menu.show(true);
  page.heard.keydown();
  menu.show(false);
  context.mock.timers.tick(10_000);
  arrive({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  await settled();
  assert.equal(page.sources.length, 0);
});

test('muted, or with the volume at nothing, it is not even fetched; unmuted it starts', async () => {
  const settings = { volume: 0.8, muted: true };
  const menu = music(settings);
  menu.show(true);
  page.heard.keydown();
  await settled();
  assert.deepEqual(page.fetched, []);
  settings.muted = false;
  menu.update();
  await settled();
  assert.ok(page.levels.at(-1) > 0);
  settings.muted = true;
  menu.update();
  assert.equal(page.levels.at(-1), 0);
});

test('it keeps playing while the tab is hidden', async () => {
  music().show(true);
  page.heard.keydown();
  await settled();
  const level = page.levels.at(-1);
  assert.ok(level > 0);
  document.hidden = true;
  page.heard.visibilitychange();
  assert.equal(page.levels.at(-1), level);
  document.hidden = false;
});

test('Drive stops music that is still coming in, and the next menu loads and plays it', async () => {
  const signals = [];
  let answer = (signal) => new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)));
  globalThis.fetch = (url, { signal }) => (signals.push(signal), answer(signal));
  const menu = music();
  menu.show(true);
  page.heard.keydown();
  menu.show(false);
  await settled();
  assert.deepEqual([signals[0].aborted, page.contexts[0].state, page.sources.length], [true, 'closed', 0]);
  answer = async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  menu.show(true);
  await settled();
  assert.deepEqual([signals.length, signals[1].aborted, page.sources.length], [2, false, 1]);
  assert.ok(page.levels.at(-1) > 0);
});

test('music that is all in fades out at Drive and is not stopped', async () => {
  let signal;
  globalThis.fetch = async (url, options) => ((signal = options.signal), { ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  const menu = music();
  menu.show(true);
  page.heard.keydown();
  await settled();
  menu.show(false);
  assert.deepEqual([signal.aborted, page.contexts[0].state], [false, 'running']);
});

test('music that fails to load closes its player, and the next screen of the menu asks again', async (context) => {
  context.mock.method(console, 'warn', () => {});
  const answers = [{ ok: false, status: 503 }, { ok: true, arrayBuffer: async () => new ArrayBuffer(8) }];
  globalThis.fetch = async () => answers.shift();
  const menu = music();
  menu.show(true);
  page.heard.pointerdown();
  await settled();
  assert.deepEqual([page.contexts[0].state, page.sources.length], ['closed', 0]);
  menu.show(true);
  await settled();
  assert.equal(page.sources.length, 1);
});
