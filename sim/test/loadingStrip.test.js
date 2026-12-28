// Which stations the loading bar names (src/ui/loadingStrip.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { namesThatFit } from '../src/ui/loadingStrip.js';

test('a short trip names every station', () => {
  assert.deepEqual(namesThatFit([60, 60], 1300), [0, 1]);
  assert.deepEqual(namesThatFit([60, 160, 60], 1300), [0, 1, 2]);
});

test('a full trip names the first, the last and evenly spaced ones between, and no two crowd', () => {
  const widths = Array.from({ length: 24 }, (_, i) => 60 + ((i * 37) % 110));
  for (const room of [500, 800, 1300, 2200]) {
    const named = namesThatFit(widths, room);
    const left = (i) => (i === 0 ? 0 : i === 23 ? room - widths[i] : (room * i) / 23 - widths[i] / 2);
    assert.equal(named[0], 0);
    assert.equal(named.at(-1), 23);
    named.slice(1).forEach((at, k) => assert.ok(left(named[k]) + widths[named[k]] + 20 <= left(at), `${room} px: ${named[k]} and ${at}`));
    const steps = new Set(named.slice(1, -1).map((at, k) => at - named[k]));
    assert.ok(steps.size <= 1, 'evenly spaced');
  }
  assert.ok(namesThatFit(widths, 2200).length > namesThatFit(widths, 800).length, 'a wider window names more');
});

test('with no room between, only the two ends are named', () => {
  assert.deepEqual(namesThatFit([100, 100, 100], 260), [0, 2]);
});
