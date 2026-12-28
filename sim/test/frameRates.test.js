// A 120 Hz screen draws twice as many frames as a 60 Hz one, and game.js advanceRun takes one sim step a frame, so the
// run must come out the same at both: the distance, the stops and the door times (browser_launch.md, item 8b).
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HANDLE_NOTCHES } from '../src/config.js';
import { setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

const CENTERLINE = new URL('../../assets/sf/centerline.json', import.meta.url);
const data = existsSync(CENTERLINE) ? JSON.parse(readFileSync(CENTERLINE)) : null;

/** The whole trip in automatic operation: each change of the doors, with when and where. */
function autoTrip(hz) {
  const track = createTrack(data);
  const run = createRun(track, { mode: 'auto' });
  const changes = [];
  let doors = run.doors;
  let t = 0;
  for (; t < 3600 && run.phase !== 'finished'; t += 1 / hz) {
    stepRun(run, track, 1 / hz);
    if (run.doors !== doors) changes.push({ t, doors: run.doors, s: run.train.s });
    doors = run.doors;
  }
  return { t, s: run.train.s, changes };
}

/** A manual stop from 70 km/h on open track: how far it takes. */
function stopFrom70(hz, notch) {
  const track = createTrack(data);
  const run = createRun(track, { mode: 'manual' });
  setOperation(run, 'manual');
  run.phase = 'running';
  run.doors = 'closed';
  Object.assign(run.train, { s: 4000, v: 70 / 3.6, handle: notch });
  for (let t = 0; t < 120 && run.train.v > 0.01; t += 1 / hz) {
    run.train.handle = notch;
    stepRun(run, track, 1 / hz);
  }
  return run.train.s - 4000;
}

test('a trip comes out the same at 60 and 120 frames a second: its time, every stop and every door change', (t) => {
  if (!data) return t.skip('assets/sf is not built');
  const [at60, at120] = [autoTrip(60), autoTrip(120)];
  assert.ok(Math.abs(at60.t - at120.t) < 0.5, `trip ${at60.t.toFixed(2)} s against ${at120.t.toFixed(2)} s`);
  assert.ok(Math.abs(at60.s - at120.s) < 0.05);
  assert.equal(at60.changes.length, at120.changes.length);
  at60.changes.forEach((change, i) => {
    const other = at120.changes[i];
    assert.equal(change.doors, other.doors);
    assert.ok(Math.abs(change.t - other.t) < 0.1, `doors ${change.doors} at ${change.t.toFixed(2)} s against ${other.t.toFixed(2)} s`);
    assert.ok(Math.abs(change.s - other.s) < 0.05, `doors ${change.doors} at ${change.s.toFixed(2)} m against ${other.s.toFixed(2)} m`);
  });
});

test('a manual stop takes the same distance at 60 and 120 frames a second, at every brake notch', (t) => {
  if (!data) return t.skip('assets/sf is not built');
  for (let notch = -1; notch >= -HANDLE_NOTCHES; notch--) {
    const [m60, m120] = [stopFrom70(60, notch), stopFrom70(120, notch)];
    assert.ok(Math.abs(m60 - m120) < Math.max(0.5, m60 * 0.001), `notch ${notch}: ${m60.toFixed(2)} m against ${m120.toFixed(2)} m`);
  }
});
