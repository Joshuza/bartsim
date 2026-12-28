// The sky cover read from a station's roof map (src/coverMap.js): its picture, and which station's map is in use.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { COVER, coverPicture, createCoverMap, nearestRoof } from '../src/coverMap.js';

const base64 = (bytes) => Buffer.from(bytes).toString('base64');
const entry = (centre, ns = 3, nl = 2) => ({
  centre, origin: [centre[0] - 5, centre[1] - 5], along: [0.1, 0], across: [0, 0.1], floor: [9, 0.5], ns, nl,
  cover: base64(Array.from({ length: ns * nl }, (_, k) => k)), under: base64(Array.from({ length: ns * nl }, (_, k) => 40 + k)),
});
const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

test('the picture holds the share covered and the roof\'s height of each cell, in that order', () => {
  const picture = coverPicture(entry([0, 0]));
  assert.deepEqual([...picture.image.data], [0, 40, 1, 41, 2, 42, 3, 43, 4, 44, 5, 45]);
  assert.equal(picture.image.width, 3);
  assert.equal(picture.image.height, 2);
});

test('a map whose bytes do not fit its size is refused', () => {
  assert.throws(() => coverPicture({ ...entry([0, 0]), ns: 4 }), /4 x 2 cells/);
});

test('every roof ends inside its map, so no line of shade or rain is left where the map does', () => {
  const { stations } = JSON.parse(readFileSync(new URL('../../assets/people/roofs.json', import.meta.url), 'utf8'));
  for (const [name, { ns, nl, cover }] of Object.entries(stations)) {
    const cells = Buffer.from(cover, 'base64');
    const rim = [...cells].filter((_, k) => k < ns || k >= ns * (nl - 1) || k % ns === 0 || k % ns === ns - 1);
    assert.ok(Math.max(...rim) <= 16, `${name}: a roof runs off its map (${Math.max(...rim)} of 255)`);
  }
});

test('the nearest station within 400 m is the one in use', () => {
  const stations = { A: { centre: [0, 0] }, B: { centre: [1000, 0] } };
  assert.equal(nearestRoof(stations, [100, 5, 0]), 'A');
  assert.equal(nearestRoof(stations, [900, 5, 0]), 'B');
  assert.equal(nearestRoof(stations, [500, 5, 0]), null);
});

test('near a station its map is in use, and leaving frees it', async () => {
  const roofs = { under_step: 0.1, stations: { Somewhere: entry([5000, 0]) } };
  const map = createCoverMap({ at: (s) => [s, 0, 0] }, async () => roofs);
  await flush();
  map.update(0);
  assert.equal(COVER.coverMap.value, null, 'none near');
  map.update(5050);
  const picture = COVER.coverMap.value;
  assert.ok(picture);
  assert.deepEqual(COVER.coverLevel.value.toArray(), [9, 0.5, 0.1, 1]);
  assert.deepEqual(COVER.coverOrigin.value.toArray(), [4995, -5]);
  let freed = false;
  picture.addEventListener('dispose', () => { freed = true; });
  map.update(9000);
  assert.equal(COVER.coverMap.value, null);
  assert.equal(COVER.coverLevel.value.w, 0, 'nothing takes the map');
  assert.ok(freed);
});

test('without roofs.json there is no cover, and nothing breaks', async () => {
  const warn = console.warn;
  let said = '';
  console.warn = (text) => { said = text; };
  try {
    const map = createCoverMap({ at: (s) => [s, 0, 0] }, () => Promise.reject(new Error('404')));
    await flush();
    map.update(0);
    assert.match(said, /no sky cover/);
  } finally {
    console.warn = warn;
  }
});
