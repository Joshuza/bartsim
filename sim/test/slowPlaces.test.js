// The reason beside a long low speed limit (src/ui/slowPlaces.js), on the Red Line itself, both ways.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { limitNote } from '../src/hud.js';
import { createTrack, loadChained } from '../src/track.js';
import { SLOW_PLACES, slowPlace } from '../src/ui/slowPlaces.js';

const ASSETS = new URL('../../assets/', import.meta.url);
const skip = !existsSync(new URL('sf/centerline_red_millbrae.json', ASSETS)) && 'no centerlines';
const json = async (url) => JSON.parse(readFileSync(new URL(url.replace(/^\//, ''), ASSETS)));
const MPH = 2.23694;
const run = (s) => ({ train: { s }, limits: true, operation: 'semi', endInForce: false });

for (const [way, names] of [['centerline_red_millbrae.json', ['SFO wye', 'Daly City curve', 'Oakland Wye']], ['centerline_red_toward_millbrae.json', ['Oakland Wye', 'Daly City curve', 'SFO wye']]]) {
  test(`every slow place is named once, from its limit's beginning to its end: ${way}`, { skip }, async () => {
    const track = createTrack(await loadChained(`/sf/${way}`, json));
    const seen = [];
    for (let s = track.start; s < track.length; s += 5) {
      const slow = slowPlace(track, s);
      if (!slow) continue;
      const now = Math.round(track.speedCommandAt(s) * MPH);
      const last = seen.at(-1);
      if (last?.name !== slow.name) seen.push({ name: slow.name, s0: s, mph: now, first: slow.leftM });
      else assert.ok(Math.abs(last.leftM - slow.leftM - 5) < 1e-6, 'it counts down');
      Object.assign(seen.at(-1), { leftM: slow.leftM, next: Math.round(slow.next * MPH), s1: s + slow.leftM });
    }
    assert.deepEqual(seen.map(({ name }) => name), names);
    assert.equal(seen.length, SLOW_PLACES.length);
    for (const { leftM, first, mph, next, s1 } of seen) {
      assert.ok(leftM <= 5 && first > 220 && mph <= 36);
      assert.equal(next, Math.round(track.speedCommandAt(s1 + 0.1) * MPH), 'the limit after it');
    }
    const wye = seen.find(({ name }) => name === 'Oakland Wye');
    assert.equal(wye.mph, 18); // the real code, which an operator confirms; it is short, about 230 m
    assert.equal(limitNote(run(wye.s1 - 200), null, 'imperial', slowPlace(track, wye.s1 - 200)), `Oakland Wye\n650 ft, then ${wye.next}`);
  });
}

test('the reason is left out where the limit is advice only, and near the end of the track', () => {
  const slow = { name: 'Oakland Wye', leftM: 300, next: 12 };
  assert.equal(limitNote({ ...run(0), operation: 'manual', limits: false }, null, 'imperial', slow), 'Advice only');
  assert.equal(limitNote({ ...run(0), endInForce: true }, null, 'imperial', slow), 'End of track ahead');
});
