// "Click or press a key for sound." waits for the opening move to end: the HUD is hidden until then.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const menus = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
const inFrame = menus.match(/\n {6}(if \(askForSound && [\s\S]*?\n {6}\})\n/)[1];

/** The frames of a drive that has just begun: the words set in each, '' for none. */
function wordsOver(frames, { waiting = true, muted = false } = {}) {
  const run = { message: '' };
  const step = new Function('sim', 'settings', 'state', 'askForSound', `${inFrame} return askForSound;`);
  let ask = true;
  return frames.map((opening) => {
    run.message = '';
    ask = step({ run, sound: { waiting }, cameras: { opening } }, { muted }, 'driving', ask);
    return run.message;
  });
}

test('the words come once, as the opening move ends', () => {
  assert.match(menus, /askForSound = true;/);
  assert.deepEqual(wordsOver([0, 5.4, null, null]), ['', '', 'Click or press a key for sound.', '']);
  assert.deepEqual(wordsOver([null, null]), ['Click or press a key for sound.', ''], 'no opening: at once');
});

test('no words when the sound plays or is muted', () => {
  assert.deepEqual(wordsOver([0, null], { waiting: false }), ['', '']);
  assert.deepEqual(wordsOver([0, null], { muted: true }), ['', '']);
});
