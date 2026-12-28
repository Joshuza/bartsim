// Two taps on the picture (src/ui/doubleTap.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDoubleTap } from '../src/ui/doubleTap.js';

/** Plays [what, finger, x, at in ms] and returns how often two taps were heard. */
function heard(touches) {
  const taps = createDoubleTap();
  return touches.filter(([what, pointerId, clientX, timeStamp]) => taps[what]({ pointerId, clientX, clientY: 300, timeStamp })).length;
}
const tap = (finger, x, at) => [['down', finger, x, at], ['up', finger, x, at + 60]];

test('two quick taps near one place count once, and a third starts over', () => {
  assert.equal(heard([...tap(1, 400, 0), ...tap(2, 410, 200)]), 1);
  assert.equal(heard([...tap(1, 400, 0), ...tap(2, 400, 200), ...tap(3, 400, 400)]), 1);
  assert.equal(heard([...tap(1, 400, 0), ...tap(2, 400, 200), ...tap(3, 400, 400), ...tap(4, 400, 600)]), 2);
});

test('slow taps, taps far apart and drags do not', () => {
  assert.equal(heard([...tap(1, 400, 0), ...tap(2, 400, 600)]), 0);
  assert.equal(heard([...tap(1, 400, 0), ...tap(2, 500, 200)]), 0);
  assert.equal(heard([...tap(1, 400, 0), ['down', 2, 400, 200], ['up', 2, 440, 260]]), 0);
  assert.equal(heard([...tap(1, 400, 0), ['down', 2, 400, 200], ['up', 2, 400, 900]]), 0);
});

test('a pinch never does, however its fingers come and go', () => {
  const pinch = (at) => [['down', 1, 400, at], ['down', 2, 430, at + 10], ['up', 1, 400, at + 60], ['up', 2, 430, at + 70]];
  assert.equal(heard(pinch(0)), 0, 'a tap with two fingers');
  assert.equal(heard([...pinch(0), ...pinch(150)]), 0, 'and two of them');
  assert.equal(heard([...tap(1, 400, 0), ...pinch(150)]), 0, 'after a tap');
  assert.equal(heard([...pinch(0), ...tap(3, 430, 150)]), 0, 'before a tap');
  assert.equal(heard([['down', 1, 400, 0], ['down', 2, 430, 10], ['up', 2, 430, 50], ['down', 3, 430, 100], ['up', 3, 430, 150], ['up', 1, 400, 160]]), 0, 'one finger resting');
  assert.equal(heard([...tap(1, 400, 0), ['down', 2, 400, 150], ['cancel', 2, 400, 170], ...tap(3, 400, 250)]), 0, 'taken away');
});
