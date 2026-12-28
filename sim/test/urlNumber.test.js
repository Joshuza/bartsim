// Numbers from a shared address (src/ui/urlNumber.js): one that makes no sense is left out instead of freezing the train.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { skipsTitle, urlNumber } from '../src/ui/urlNumber.js';
import { packPoints, unpackPoints } from '../src/packedPoints.js';

const at = (query) => new URLSearchParams(query);

test('a number is taken, held within its bounds, and anything else is as if it were not there', () => {
  assert.equal(urlNumber(at('s=9500'), 's'), 9500);
  assert.equal(urlNumber(at('s=-200.5'), 's'), -200.5);
  for (const bad of ['s=bad', 's=', 's=%20', 's=Infinity', 's=NaN', '']) assert.equal(urlNumber(at(bad), 's'), undefined, bad);
  assert.equal(urlNumber(at('speed=-1'), 'speed', 1, 60), 1);
  assert.equal(urlNumber(at('speed=0.2'), 'speed', 1, 60), 1);
  assert.equal(urlNumber(at('speed=1e9'), 'speed', 1, 60), 60);
});

test('only an address that really asks to drive at once skips the title', () => {
  for (const yes of ['s=9500', 'speed=6', 'play=1', 'play', 'centerline=/fixtures/centerline.json']) assert.equal(skipsTitle(at(yes)), true, yes);
  for (const no of ['', 's=bad', 'speed=fast', 'play=0', 'line=red']) assert.equal(skipsTitle(at(no)), false, no);
});

test('the game reads both numbers so, and a published centerline as the title does', () => {
  const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
  assert.match(read('game.js'), /unpackPoints\(await response\.json\(\)\)/);
  assert.doesNotMatch(read('game.js'), /Number\(params\.get/);
  assert.match(read('main.js'), /const skipTitle = skipsTitle\(params\)/);
  const line = { points: [[0, 0, 0, 0], [10, 1, 2, 3]] };
  if (packPoints(line).pointsPacked) assert.deepEqual(unpackPoints(packPoints(line)).points, line.points);
});
