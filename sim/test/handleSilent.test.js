// The driver's handle makes no interface sound, by key or by mouse. A click at every
// notch would be louder than the train as it slows. The menu's buttons
// keep their click (src/ui/uiSound.js).
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { installUiSound } from '../src/ui/uiSound.js';

const NOTCHES = 11;
const settled = () => new Promise((resolve) => setTimeout(resolve, 100)); // longer than a key press's two clicks

/** A page with just the sound of its interface: what it hears, and how many sounds it started. */
async function page(install = installUiSound) {
  const heard = new Map();
  const started = { count: 0 };
  const node = () => ({ gain: {}, connect: (to) => to, start: () => (started.count += 1) });
  globalThis.document = { addEventListener: (name, f) => heard.set(name, f) };
  globalThis.fetch = async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(0) });
  globalThis.AudioContext = class {
    state = 'running';
    createGain = node;
    createBufferSource = node;
    decodeAudioData = async () => ({});
  };
  install(() => ({ volume: 1, muted: false }));
  await settled();
  return { started, send: (name, event) => heard.get(name)?.(event) };
}
const lever = { closest: (selector) => (selector.includes('#lever') ? lever : null) }; // <div id="lever"> in index.html
const button = { closest: (selector) => (selector.includes('button') ? button : null) };

test('moving the handle through every notch plays no interface sound, and a menu button still clicks', async () => {
  const { started, send } = await page();
  for (let notch = 0; notch < NOTCHES; notch++) {
    send('keydown', { code: 'KeyS', target: button }); // the brake key, even with a button still focused
    send('pointerdown', { target: lever });
    send('click', { target: lever, detail: 1 });
  }
  await settled();
  assert.equal(started.count, 0);

  send('pointerdown', { target: button });
  send('click', { target: button, detail: 1 });
  assert.equal(started.count, 2, 'the button goes down and comes back up');
});

test('Esc as Back plays the whole switch, and only once when the Back button itself was pressed', async () => {
  const { installUiSound: install, playKeyClick } = await import('../src/ui/uiSound.js?again'); // a player of its own
  const { started, send } = await page(install);
  playKeyClick();
  await settled();
  assert.equal(started.count, 2, 'Esc: down and up');
  send('click', { target: button, detail: 0 }); // Enter on the Back button, whose listener then goes back
  playKeyClick();
  await settled();
  assert.equal(started.count, 4, 'the button from the keys: down and up, not twice');
  send('pointerdown', { target: button });
  send('click', { target: button, detail: 1 });
  playKeyClick();
  await settled();
  assert.equal(started.count, 6, 'the button by mouse: down and up, not twice');
});

test('only the menus and the Play screen ask for an interface sound', () => {
  const src = new URL('../src/', import.meta.url);
  const askers = readdirSync(src, { recursive: true })
    .filter((file) => file.endsWith('.js') && /import .*\/uiSound\.js'/.test(readFileSync(new URL(file, src), 'utf8')))
    .sort();
  assert.deepEqual(askers, ['ui/input.js', 'ui/menus.js', 'ui/playMap.js', 'ui/tripPicker.js']);
  assert.match(readFileSync(new URL('../index.html', import.meta.url), 'utf8'), /<div id="lever"/, 'a button would click');
});
