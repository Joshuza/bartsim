// The last step before the speakers rounds off what gets past the limiter (addCeiling, layers.js).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { underCeiling } from '../src/audio/layers.js';

test('sound under nine tenths of full scale passes unchanged', () => {
  for (const x of [0, 0.3, -0.7, 0.9, -0.9]) assert.equal(underCeiling(x), x);
});

test('a peak over full scale stays within it, on both sides', () => {
  for (const x of [1, 1.037, 1.4, 2]) {
    assert.ok(underCeiling(x) < 1 && underCeiling(x) > 0.9);
    assert.equal(underCeiling(-x), -underCeiling(x));
  }
});

test('a louder sample never comes out quieter', () => {
  for (let x = 0; x < 2; x += 0.001) assert.ok(underCeiling(x + 0.001) >= underCeiling(x));
});
