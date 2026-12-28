// Trackside stands on the platform, not behind it. A 10-car train stops with its
// front at the platform's end, and a spot 12 m past the front would stand beyond the end wall, over the pit
// between the tracks. The spot past the front stays on the platform, and passengers keep clear of where it really is.
// Run with: node --test test/tracksideOnPlatform.test.js
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createPlaces, outsideStands, PLATFORM_END_SPARE_M } from '../src/views/places.js';

const station = { name: 'Testing', platform_side: 'left', s_platform_start: 500, s_platform_end: 713 };
const table = { north: { stops: {}, spots: [] }, south: { stops: {}, spots: [] } };
const trackStopping = (stop) => ({
  modelDir: 1,
  modelS: (m) => m,
  start: 0,
  length: 2000,
  stations: [station],
  stopPoint: () => stop,
  departurePoint: () => stop,
});

test('a train stopping at the platform end: Trackside stands on the platform, short of its end', () => {
  const [spot] = createPlaces(trackStopping(713), { points: [] }, table).spots;
  assert.ok(spot.platform);
  assert.ok(spot.s <= station.s_platform_end - PLATFORM_END_SPARE_M + 1e-9, `${spot.s} past the platform end`);
  assert.equal(spot.at[0], spot.s - spot.from, 'the camera stands where the spot is');
});

test('with room on the platform it still stands 12 m past the front', () => {
  const [spot] = createPlaces(trackStopping(650), { points: [] }, table).spots;
  assert.equal(spot.s, 662);
});

test('where a wall stands at the platform end, a train that fills the platform has its own spot, and passengers keep clear of it', () => {
  const full = { north: { stops: { Testing: { full: [3.8, 2.75, 18] } }, spots: [] }, south: { stops: {}, spots: [] } };
  assert.deepEqual(createPlaces(trackStopping(713), { points: [] }, full).spots[0].at, [-18, 3.8, 2.75]);
  assert.deepEqual(createPlaces(trackStopping(650), { points: [] }, full).spots[0].at, [12, 3.2, 2.75], 'a shorter train keeps the usual one');
  assert.ok(outsideStands('Testing', full, 0).some(([inM, l, frontOnly]) => frontOnly && inM === 18 && l === 3.8));
});

test('passengers keep clear of the spot where it really stands', () => {
  const fromFront = outsideStands('Testing', table, 0).filter(([, , frontOnly]) => frontOnly);
  assert.equal(fromFront.length, 2, 'one each way');
  for (const [inM] of fromFront) assert.equal(inM, PLATFORM_END_SPARE_M, 'just behind the front, on the platform');
});
