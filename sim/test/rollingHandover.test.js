// The subway's wheels between 15 and 46 mph: the rolling bank crossfades between its loops' speeds, and across
// 15 to 46 mph it blended a departure's heavy low end into coasting at 38 mph. A real loop coasting near 38 mph now
// sits between them. Reads the built manifest (assets/audio/manifest.json).
// Run with: npm test
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import test from 'node:test';

const MANIFEST = new URL('../../assets/audio/manifest.json', import.meta.url);
const WIDEST_GAP_MPH = 25; // between two neighbouring speeds of the subway's loops, up to 46 mph

const tunnelLoops = () => JSON.parse(readFileSync(MANIFEST, 'utf8')).clips.filter((c) => c.role === 'rolling' && c.train !== 'legacy' && c.space === 'tunnel');

test('a real loop coasting near 38 mph sits between the 15 and 46 mph loops', (t) => {
  if (!existsSync(MANIFEST)) return t.skip('no assets/audio/manifest.json built yet');
  const near = tunnelLoops().filter((c) => Math.abs(c.speed_mph - 38) <= 2);
  assert.ok(near.length > 0, 'no tunnel loop near 38 mph');
  for (const clip of near) {
    assert.equal(clip.drive, 'coast', `${clip.id} was recorded coasting`);
    assert.match(clip.credit.url, /^https:\/\//, `${clip.id} names where it was recorded`);
  }
});

test('no two neighbouring speeds of the subway loops are far apart up to 46 mph', (t) => {
  if (!existsSync(MANIFEST)) return t.skip('no assets/audio/manifest.json built yet');
  const speeds = [...new Set(tunnelLoops().map((c) => c.speed_mph))].filter((v) => v <= 46).sort((a, b) => a - b);
  const gaps = speeds.slice(1).map((v, i) => v - speeds[i]);
  assert.ok(Math.max(...gaps) <= WIDEST_GAP_MPH, `speeds ${speeds.join(', ')} mph`);
});

test('up to 46 mph each speed of the subway loops plays between its neighbours, so a change of loops is not heard', (t) => {
  if (!existsSync(MANIFEST)) return t.skip('no assets/audio/manifest.json built yet');
  // Every clip is levelled before it plays (src/audio/layers.js clipGainDb): gain_db alone sets a speed's level.
  const loops = tunnelLoops().filter((c) => c.speed_mph <= 46);
  const speeds = [...new Set(loops.map((c) => c.speed_mph))].sort((a, b) => a - b);
  const gainAt = (v) => Math.max(...loops.filter((c) => c.speed_mph === v).map((c) => c.gain_db ?? 0));
  for (let i = 1; i < speeds.length - 1; i++) {
    const [low, here, high] = [gainAt(speeds[i - 1]), gainAt(speeds[i]), gainAt(speeds[i + 1])];
    assert.ok(here >= Math.min(low, high) && here <= Math.max(low, high), `${speeds[i]} mph at ${here} dB, between ${low} and ${high}`);
  }
});
