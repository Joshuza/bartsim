// The legacy cars' digits (src/legacyDigits.js): all ten are there on one grid, and a number fills the width asked for.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DIGITS, fillNumber } from '../src/legacyDigits.js';

test('all ten digits stand on the same grid', () => {
  assert.equal(Object.keys(DIGITS).join(''), '0123456789');
  for (const [digit, outlines] of Object.entries(DIGITS)) {
    const heights = outlines[0].map((p) => p[1]);
    assert.deepEqual([Math.min(...heights), Math.max(...heights)], [0, 100], `the height of ${digit}`);
    assert.ok(outlines.flat().every(([x]) => x >= 0 && x <= 100), `${digit} keeps to its width`);
  }
});

test('a number is drawn from its left edge to the width asked for', () => {
  const xs = [];
  let origin = null, scale = 1, moved = 0;
  const see = (x) => xs.push(origin + (moved + x) * scale);
  const g = {
    save() {}, restore() {}, beginPath() {}, closePath() {}, fill() {}, moveTo: see, lineTo: see,
    quadraticCurveTo: (bx, by, x) => see(x),
    scale: (x) => { scale = x; },
    translate: (x) => { if (origin === null) origin = x; else moved += x; },
  };
  fillNumber(g, 1272, 10, 50, 200, 40);
  assert.ok(Math.abs(Math.min(...xs) - 10) < 1e-9 && Math.abs(Math.max(...xs) - 210) < 1e-9);
});
