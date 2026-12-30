// Where the sound is heard from, in each view (src/audio/listener.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createListener, levelAt } from '../src/audio/listener.js';
import { createRoute, tunnelReflectionScale } from '../src/audio/route.js';
import { CAR, TRAIN } from '../src/config.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

// A straight, level line running east, so ahead is +x, left is north (-z) and up is +y.
const points = [];
for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214 });
const centerline = { points, stations: [station('A', 0), station('B', 1800)] };
const track = createTrack(centerline);
const train = { s: 1000, v: 20 };

const AHEAD = [0, 0, 1]; // the camera's right is south when it looks east along the track
const LOOKING_LEFT = [1, 0, 0]; // out of a window on the left, the train's way is to the right
const camera = ([x, y, z], right) => ({ matrixWorld: { elements: [...right, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1] } });
function listen(view, at, right = AHEAD, doors = 'closed') {
  const ear = createListener(track);
  ear.update({ camera: camera(at, right), mode: view === 'cab' ? 'cab' : 'outside', current: view, s: 1000 }, { train, doors });
  return ear;
}

test('in the cab and in a seat the train and its announcer are at full level', () => {
  for (const ear of [listen('cab', [997, 2.5, 0]), listen('passenger', [985, 2.3, -0.5])]) {
    assert.deepEqual([ear.inside, ear.train, ear.cab], [true, 1, 1]);
  }
});

test('from outside the train is quieter the farther off the camera is, and its doors only faint', () => {
  const near = listen('outside', [950, 5, -8]);
  const far = listen('outside', [950, 5, -120]);
  const above = listen('above', [900, 1000, 0]);

  assert.equal(near.train, 1);
  assert.ok(near.cab < 0.1);
  assert.ok(listen('outside', [950, 5, -8], AHEAD, 'open').cab > 3 * near.cab); // the doors stand open
  assert.ok(far.train < 0.4 && above.train < far.train / 5 && above.train > 0);
  assert.ok(above.trainHz < far.trainHz && far.trainHz < near.trainHz + 1);
  assert.ok(Math.abs(levelAt(TRAIN.lengthM / 3) - levelAt(TRAIN.lengthM / 3 + 0.01)) < 1e-3); // no step between the two laws
});

test('it is known which car the listener is in or beside', () => {
  assert.deepEqual([listen('cab', [997, 2.5, 0]).car, listen('outside', [950, 5, -8]).car, listen('trackside', [1100, 2, -8]).car], [0, 2, 0]);
  assert.equal(listen('trackside', [100, 2, -8]).car, CAR.count - 1);
});

test('inside a car with its doors shut the platform is faint and muffled; with them open, or from outside, it is clear', () => {
  const shut = listen('passenger', [985, 2.3, -0.5]);
  const open = listen('cab', [997, 2.5, 0], AHEAD, 'open');
  const platform = listen('trackside', [950, 1.2, -6]);

  assert.deepEqual([shut.sealed, open.sealed, platform.sealed], [true, false, false]);
  assert.ok(shut.platform < 0.5 && shut.platform > 0.1);
  assert.deepEqual([open.platform, platform.platform], [1, 1]);
});

test('left and right are the picture\'s: a train on the left is in the middle for a rider looking out at it', () => {
  const left = 4.5;
  assert.ok(listen('cab', [1000, 1, 0]).side(1000, left) < -0.95);
  assert.ok(Math.abs(listen('passenger', [1000, 1, 0], LOOKING_LEFT).side(1000, left)) < 0.05);
  assert.ok(listen('cab', [1000, 1, 0]).side(1000, -left) > 0.95);
});

test('a camera at the next station hears that platform while the train is still far from it', () => {
  const run = createRun(track, { mode: 'auto' });
  Object.assign(run.train, train);
  const route = createRoute(track, centerline, null);

  assert.equal(updateCues(createCues(), run, track, route).levels.platformStation, null);
  const heard = updateCues(createCues(), run, track, route, 1850).levels;
  assert.equal(heard.platformStation, 'B');
  assert.equal(heard.platformOffsetM, 0);
});


test('surveyed tunnel profiles influence reflections only in their own acoustic space', () => {
  assert.ok(tunnelReflectionScale('tunnel', 'bored_smooth') < tunnelReflectionScale('tunnel', 'bored_ring'));
  assert.ok(tunnelReflectionScale('box', 'crossover') > tunnelReflectionScale('box', 'box'));
  assert.equal(tunnelReflectionScale('station', 'bored_smooth'), 1);
  assert.equal(tunnelReflectionScale('open', 'crossover'), 1);
});
