// The wheel and flange roar of each curve a real ride recorded is played where it was heard.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';

const MANIFEST = new URL('../../assets/audio/manifest.json', import.meta.url);

// Metres past the first station's centre. rickeverything's ride from
// MacArthur to Richmond (Freesound 847645) roars in both curves leaving Downtown Berkeley: at 346 to 367 s and 397 to 418 s.
const CURVES = [
  { from: 'Downtown Berkeley', toward: 'North Berkeley', m: 300 },
  { from: 'Downtown Berkeley', toward: 'North Berkeley', m: 1300 },
  { from: 'North Berkeley', toward: 'El Cerrito Plaza', m: 300 },
];

test('each curve a real ride roars in has its own placed flange clip', (t) => {
  if (!existsSync(MANIFEST)) return t.skip('no assets/audio/manifest.json built yet');
  const { clips } = JSON.parse(readFileSync(MANIFEST, 'utf8'));
  const placed = clips.filter((c) => c.role === 'flange' && c.place);
  for (const curve of CURVES) {
    const clip = placed.find(({ place }) => place.from === curve.from && place.toward === curve.toward
      && place.m[0] <= curve.m && curve.m <= place.m[1]);
    assert.ok(clip, `no flange clip ${curve.m} m past ${curve.from} toward ${curve.toward}`);
    assert.ok(existsSync(new URL(`../../assets/${clip.url}`, import.meta.url)), `${clip.url} is missing`);
  }
});
