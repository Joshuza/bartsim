// The speed code over a platform (track.js withPlatformCodes): a train standing at a stop reads one steady limit,
// 36 mph or lower, at every Red line stop both ways. Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { MPH, setTrain } from '../src/config.js';
import { createTrack, loadChained, withFilmLimits, withPlatformCodes } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';

const read = (url) => JSON.parse(readFileSync(new URL(`../../assets${url}`, import.meta.url), 'utf8'));
const rows = (list) => list.map((r) => [r.s0, r.s1, Math.round(r.kmh / 1.609344)]);
const kmh = (mph) => mph * 1.609344;

test('a piece too short to act on keeps its limit: 50 to 36 to 27 mph within 23 m, before Montgomery Street', () => {
  const data = { stations: [{ s_platform_start: 1000, s_platform_end: 1200 }], speed_limits: [{ s0: 0, s1: 923, kmh: kmh(50) }, { s0: 923, s1: 2000, kmh: kmh(27) }] };
  assert.deepEqual(rows(withPlatformCodes(data).speed_limits), [[0, 923, 50], [923, 2000, 27]]);
});

test('a platform holds 36 mph from before it to past it, and a lower limit there stays', () => {
  const data = {
    stations: [{ s_platform_start: 1000, s_platform_end: 1200 }, { s_platform_start: 3000, s_platform_end: 3200 }],
    speed_limits: [{ s0: 0, s1: 1180, kmh: kmh(70) }, { s0: 1180, s1: 2000, kmh: kmh(50) }, { s0: 2000, s1: 4000, kmh: kmh(18) }],
  };
  assert.deepEqual(rows(withPlatformCodes(data).speed_limits), [[0, 900, 70], [900, 1180, 36], [1180, 1260, 36], [1260, 2000, 50], [2000, 4000, 18]]);
  assert.equal(data.speed_limits.length, 3, 'the centerline itself is left as it was');
});

for (const { id, centerlineUrl } of LINES.find((line) => line.id === 'red').directions) {
  test(`${id}: the limit is the same just before and just past every stop mark, and no more than 36 mph`, async () => {
    const data = await loadChained(centerlineUrl, async (url) => read(url));
    const track = createTrack(withPlatformCodes(withFilmLimits(data, data.model_s ? null : read('/sf/speed_profile.json'))));
    const mph = (s) => Math.round(track.speedCommandAt(s) / MPH);
    for (const train of ['fotf', 'legacy']) {
      setTrain(train);
      for (const st of track.stations) {
        const mark = track.stopPoint(st);
        const near = [-10, 0, 5].map((m) => mph(mark + m));
        assert.ok(near[0] <= 36 && near.every((v) => v === near[0]), `${train} at ${st.name}: ${near.join(', ')} mph 10 m before the mark, on it and 5 m past it`);
      }
    }
    setTrain('fotf');
  });
}
