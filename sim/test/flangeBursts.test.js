// The wheel and flange noise of two Berkeley curves plays where it was recorded: once each time the train goes
// through the curve, either way, and nowhere else. src/audio/squeal.js runs on the stand-in for Web Audio; the cue that
// says where the listener is comes from the real cues.js on a small line.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createRoute } from '../src/audio/route.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';
import { createPlacedBursts, placedAt } from '../src/audio/squeal.js';
import { FakeContext, recording } from './fakeAudio.js';

const FRAME_S = 1 / 30;
const MPH = 0.44704;
const PLACE = { from: 'Downtown Berkeley', toward: 'North Berkeley', m: [191, 555] };
const GAP_M = 1678; // Downtown Berkeley to North Berkeley, centre to centre, on the game's red line

test('a place is the same stretch of track going either way', () => {
  const north = (m) => ({ from: 'Downtown Berkeley', toward: 'North Berkeley', m, gapM: GAP_M });
  const south = (m) => ({ from: 'North Berkeley', toward: 'Downtown Berkeley', m, gapM: GAP_M });
  assert.equal(placedAt(PLACE, north(300)), true);
  assert.equal(placedAt(PLACE, north(100)), false);
  assert.equal(placedAt(PLACE, south(GAP_M - 300)), true, 'southbound, the same curve');
  assert.equal(placedAt(PLACE, south(300)), false, 'southbound, near North Berkeley: not the curve');
  assert.equal(placedAt(PLACE, { from: 'Ashby', toward: 'Downtown Berkeley', m: 300, gapM: 1958 }), false);
  assert.equal(placedAt(PLACE, null), false);
});

/** Drive past the place: metres past Downtown Berkeley from `fromM` to `toM` at `mph`; how many bursts start. */
function drive(context, bursts, fromM, toM, mph) {
  const seen = new Set(context.sources);
  let started = 0;
  const step = Math.sign(toM - fromM) * Math.max(mph, 1) * MPH * FRAME_S;
  for (let m = fromM; step > 0 ? m < toM : m > toM; m += step) {
    context.advance(FRAME_S);
    bursts.update({ from: 'Downtown Berkeley', toward: 'North Berkeley', m, gapM: GAP_M }, mph);
    for (const source of context.sources) if (!seen.has(source) && seen.add(source)) started++;
  }
  return started;
}

test('a burst plays once each time the train goes through its curve, and not at a crawl', () => {
  const context = new FakeContext();
  // 30 s: longer than the 23 s the train spends in the curve, so a pass is one recording (flangeLeave.test.js).
  const bursts = createPlacedBursts(context, [{ buffer: recording(30), gain: 0.5, place: PLACE }], context.createGain());
  assert.equal(drive(context, bursts, 0, 150, 36), 0, 'before the curve, nothing');
  assert.equal(drive(context, bursts, 150, 700, 36), 1, 'through the curve, one burst');
  assert.equal(drive(context, bursts, 700, 1000, 36), 0, 'past it, nothing more');
  assert.equal(drive(context, bursts, 150, 700, AUDIO.squeal.minMph / 2), 0, 'at a crawl, none');
  assert.equal(drive(context, bursts, 700, 900, 36), 0);
  assert.equal(drive(context, bursts, 150, 700, 36), 1, 'the next time through, one again');
});

test('the cues say which stations the listener is between and how far past the first', () => {
  // A straight 3 km line with stations A, B and C.
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, center) => ({ name, gtfs_stop_id: name, s_center: center, s_platform_start: center - 100, s_platform_end: center + 100 });
  const centerline = { points, stations: [station('A', 200), station('B', 1200), station('C', 2700)] };
  const track = createTrack(centerline);
  const route = createRoute(track, centerline, null);
  const run = createRun(track);
  run.phase = 'running';
  run.train.v = 30 * MPH;
  run.train.s = 1500;
  assert.deepEqual(updateCues(createCues(), run, track, route, 1500).levels.between, { from: 'B', toward: 'C', m: 300, gapM: 1500 });
  assert.equal(updateCues(createCues(), run, track, route, 100).levels.between, null, 'before the first station');
  run.target = 2;
  const entryAt = (s) => {
    run.train.s = s;
    return updateCues(createCues(), run, track, route, 100).levels.stationEntry;
  };
  assert.deepEqual([2510, 2570, 2630, 2801].map(entryAt), [0, 0.5, 1, 0], 'the mix follows the train into its next platform');
  run.phase = 'dwell';
  assert.equal(entryAt(2690), 0, 'the approach mix clears when the train is berthed');
});
