// A tab hidden while scenery work waits for a frame must not spin: the page then never answers again.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';

const ASKED_TOO_OFTEN = 1000;
let hidden = false;
let asked = 0;
globalThis.document = {
  get hidden() {
    asked += 1;
    if (asked > ASKED_TOO_OFTEN) return false; // lets a spinning wait end, so that the test fails and does not hang
    return hidden;
  },
};
globalThis.requestAnimationFrame = () => {}; // a hidden tab draws no frames
after(() => {
  delete globalThis.document;
  delete globalThis.requestAnimationFrame;
});

const { spend, frameRoom, nextFrame } = await import('../src/nextFrame.js');

test('work that is waiting for room in a frame goes on when the tab is hidden', async () => {
  hidden = false;
  asked = 0;
  spend(50); // more than a frame's share, counted while the tab still shows
  hidden = true;
  await frameRoom(4);
  assert.ok(asked < 10, `asked ${asked} times`);
});

test('waiting for frames in a hidden tab lets timers and downloads run', async () => {
  hidden = true;
  asked = 0;
  let ran = false;
  setTimeout(() => (ran = true), 0);
  while (!ran && asked < ASKED_TOO_OFTEN) await nextFrame();
  assert.ok(ran, 'the timer never ran');
});
