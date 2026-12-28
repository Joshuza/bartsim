// The subway's wheels at speed are a real ride's: every tunnel loop from 30 mph up is cut from a recording,
// none generated, and one is near the subway's running speed. Reads the built manifest (assets/audio/manifest.json).
// Run with: npm test
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';

const MANIFEST = new URL('../../assets/audio/manifest.json', import.meta.url);
const AT_SPEED_MPH = 30;

test('the subway wheels at speed are recordings of a real ride', (t) => {
  if (!existsSync(MANIFEST)) return t.skip('no assets/audio/manifest.json built yet');
  const loops = JSON.parse(readFileSync(MANIFEST, 'utf8')).clips.filter((c) => c.role === 'rolling' && c.train !== 'legacy' && c.space === 'tunnel' && c.speed_mph >= AT_SPEED_MPH);
  assert.ok(loops.some((c) => Math.abs(c.speed_mph - 46) <= 2), 'a loop near the 46 mph the subway is run at');
  for (const clip of loops) {
    assert.ok(!clip.credit.generated && clip.credit.license !== 'Generated', `${clip.id} is generated`);
    assert.match(clip.credit.url, /^https:\/\//, `${clip.id} names where it was recorded`);
  }
});
