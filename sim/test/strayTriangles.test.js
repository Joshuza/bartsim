// No torn scenery hangs over the track: nothing overhead shows only its top side, and no
// long thin triangle crosses the trackway. scripts/stray-triangles.mjs looks straight up from both
// tracks of each line. Takes about 30 s.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { checkStrays, describe, selfCheck } from '../scripts/stray-triangles.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const haveAssets = ['sf/models.json', 'sf/centerline_red.json'].every((f) => existsSync(new URL(f, ASSETS)));

// Places where a top side over the track is right, with the reason.
const FINE = [
  // The box that is built at Glen Park starts at s 1461, about 7 m before the map's tunnel does, so this is the ground on its roof.
  (f) => /above_ground\.glb above_s01250_s01560/.test(f.what) && f.low > 4.9 && f.high < 5.5,
];

test('the stray triangle check finds a torn road and a spike, and passes a whole bridge', selfCheck);

test('the stray triangle check says so when a name matches nothing, instead of finding no fault', { skip: !haveAssets && 'no assets' }, async () => {
  await assert.rejects(checkStrays({ only: ['rde'] }), /no line called rde/);
  await assert.rejects(checkStrays({ only: ['red'], models: /nothing_like_it/ }), /no model to look at/);
});

test('no torn scenery hangs over any track', { skip: !haveAssets && 'no assets' }, async () => {
  const found = await checkStrays();
  assert.deepEqual(found.filter((f) => !FINE.some((fine) => fine(f))).map(describe), []);
});
