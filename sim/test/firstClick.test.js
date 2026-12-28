// One click is enough for all the sound of a visit (src/audio/firstClick.js): a click in the menu also starts the
// train's sound, which is only made after Drive has been pressed.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createFirstClick } from '../src/audio/firstClick.js';
import { installUiSound, playMoveClick } from '../src/ui/uiSound.js';

/** A page that hears presses, and an audio context that a browser lets run only when `page.allowed`. */
function browser({ allowed = true, cameFromGame = false } = {}) {
  const page = { allowed, cameFromGame, heard: new Map(), contexts: [] };
  page.target = {
    addEventListener: (name, f) => page.heard.set(name, f),
    removeEventListener: (name) => page.heard.delete(name),
  };
  page.press = (name) => page.heard.get(name)?.();
  page.makeContext = () => {
    const context = {
      state: 'suspended',
      resumes: 0,
      async resume() {
        context.resumes += 1;
        if (!page.allowed) return new Promise(() => {}); // left unanswered, as browsers do
        context.state = 'running';
        context.onstatechange?.();
      },
    };
    page.contexts.push(context);
    return context;
  };
  return page;
}
const settled = () => new Promise((resolve) => setImmediate(resolve));

test('a click in the menu is remembered by what asks for the sound after it', async () => {
  const page = browser();
  const first = createFirstClick(page);
  page.press('pointerdown');
  await settled();
  let told = 0;
  first.whenAllowed(() => (told += 1)); // the train's sound, made after Drive
  assert.equal(told, 1);
  assert.equal(first.context(), page.contexts[0]); // and it plays through the player the click unlocked
  assert.equal(page.contexts.length, 1);
});

test('nothing is told, and no player is made, before a press', () => {
  const page = browser();
  let told = 0;
  createFirstClick(page).whenAllowed(() => (told += 1));
  assert.equal(told, 0);
  assert.equal(page.contexts.length, 0);
});

test('a finger coming down does not count in the browser, but the next press does', async () => {
  const page = browser({ allowed: false });
  let told = 0;
  createFirstClick(page).whenAllowed(() => (told += 1));
  page.press('pointerdown');
  await settled();
  assert.equal(told, 0);
  page.allowed = true;
  page.press('pointerup');
  await settled();
  assert.equal(told, 1);
  assert.equal(page.heard.size, 0); // the pause menu suspends the sound, and a click there must not bring it back
});

test('after Restart or Quit the page asks the browser at once, without a press', async () => {
  const page = browser({ cameFromGame: true });
  let told = 0;
  createFirstClick(page).whenAllowed(() => (told += 1));
  await settled();
  assert.equal(told, 1);
});

test('a browser with no sound at all still opens the game, on the title and after a restart', async () => {
  const warn = console.warn;
  console.warn = () => {};
  const page = browser({ cameFromGame: true });
  let broken = true;
  const { makeContext } = page;
  page.makeContext = () => {
    if (broken) throw new ReferenceError('AudioContext is not defined');
    return makeContext();
  };
  try {
    let told = 0;
    const first = createFirstClick(page);
    first.whenAllowed(() => (told += 1));
    page.press('keydown');
    assert.throws(() => first.context(), /AudioContext/, 'the train\'s sound hears why, and says "failed" (sound.js)');
    assert.equal(told, 0);
    broken = false; // a player that could not be made this once
    page.press('keydown');
    await settled();
    assert.equal(told, 1, 'is tried again at the next press');
  } finally {
    console.warn = warn;
  }
});

test('the menus work without their click where there is no Web Audio', () => {
  const { document, AudioContext, console: real } = globalThis;
  const page = new EventTarget();
  globalThis.document = page;
  delete globalThis.AudioContext;
  const { warn } = real;
  real.warn = () => {};
  try {
    installUiSound(() => ({ volume: 1, muted: false }));
    const press = Object.assign(new Event('pointerdown'), {});
    page.dispatchEvent(press);
    page.dispatchEvent(new Event('keydown'));
    playMoveClick();
  } finally {
    real.warn = warn;
    globalThis.document = document;
    if (AudioContext) globalThis.AudioContext = AudioContext;
  }
});
