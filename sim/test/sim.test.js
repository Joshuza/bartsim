// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ATP, MPH, STOP, TRAIN } from '../src/config.js';
import { openDoors } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, withFilmLimits } from '../src/track.js';
import { createTrain, stepTrain } from '../src/train.js';
import { leaveFirst } from './firstStation.js';

const DT = 1 / 120;

// A straight, level 3 km line with two stations and one 50 km/h zone. Data, not geometry.
function straightTrack(zoneEnd = 1200) {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({
    name,
    gtfs_stop_id: name,
    s_center: start + 107,
    s_platform_start: start,
    s_platform_end: start + 214,
    platform_side: 'both',
  });
  return createTrack({
    points,
    stations: [station('A', 0), station('B', 2500)],
    speed_limits: [{ s0: 1000, s1: zoneEnd, kmh: 50, source: 'default' }],
    scheduled_run_times_s: [{ from: 'A', to: 'B', seconds: 150 }],
  });
}

test('a full service brake stop from 70 mph takes the distance the brake rate implies', () => {
  // Arrange
  const train = createTrain(0);
  train.v = 70 * MPH;
  const ideal = train.v ** 2 / (2 * TRAIN.brakeService); // about 365 m

  // Act
  while (train.v > 0) stepTrain(train, 0, DT);

  // Assert: running resistance helps a little, so slightly under the ideal.
  assert.ok(train.s <= ideal, `stopped in ${train.s.toFixed(1)} m, ideal ${ideal.toFixed(1)} m`);
  assert.ok(train.s > 0.93 * ideal, `stopped in ${train.s.toFixed(1)} m, ideal ${ideal.toFixed(1)} m`);
});

test('a stop inside the tolerance lets the doors open, and the stop is recorded when they do', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' }); // the driver stops where they choose
  run.phase = 'running';
  run.train.s = track.stopPoint(track.stations[1]) - 0.532; // stopped 0.532 m short of the mark

  stepRun(run, track, DT);
  assert.equal(run.results.length, 0); // standing on the mark, doors still closed
  assert.equal(openDoors(run), true);
  for (let t = 0; t < STOP.doorWaitS; t += DT) stepRun(run, track, DT);

  assert.equal(run.results[0].status, 'ok');
  assert.ok(Math.abs(run.results[0].errorM + 0.532) < 0.001);
  assert.match(run.message, /Stopped 0\.532 m short of the mark/); // not rounded yet: in feet it is 1.7, as on the results page
  assert.ok(Math.abs(run.results[0].arrivedS) < 2 * DT, 'it has stood there since the run clock began');
  assert.equal(run.results[0].score, undefined); // no scoring
  assert.equal(run.phase, 'finished'); // B is the last station
});

test('stopping past the tolerance is an overshoot, and short of it is not an arrival', () => {
  const track = straightTrack();
  const mark = track.stopPoint(track.stations[1]);

  const short = createRun(track);
  short.phase = 'running';
  short.train.s = mark - STOP.toleranceM - 5;
  stepRun(short, track, DT);
  assert.equal(short.results.length, 0);
  assert.match(short.message, /short/);

  const long = createRun(track);
  long.phase = 'running';
  long.train.s = mark + STOP.toleranceM + 1;
  stepRun(long, track, DT);
  assert.equal(long.results[0].status, 'overshot');
});

test('holding a speed over the limit brings on the penalty brake', () => {
  const track = straightTrack();
  const run = createRun(track, { limits: true, operation: 'manual' });
  run.phase = 'running';
  run.train.s = 1001; // inside the 50 km/h zone
  run.train.v = 50 / 3.6 + ATP.penaltyMargin + 5;
  run.train.handle = 5;
  run.train.effort = 1;

  for (let t = 0; t < ATP.penaltyDelayS + 0.5; t += DT) stepRun(run, track, DT);

  assert.equal(run.train.penalty, true);
});

test('a driver who brakes as soon as the speed code drops gets no penalty brake, and one who does not brake gets it', () => {
  for (const [handle, expected] of [[-5, false], [-1, true], [0, true]]) {
    const track = straightTrack(2000); // long enough that a light brake is still over its code after ATP.penaltyDelayS
    const run = createRun(track, { limits: true, operation: 'manual', startS: 990 });
    run.train.v = 70 * MPH; // into the 50 km/h zone, far over its code
    let penalty = false;
    for (let i = 0; i < (ATP.penaltyDelayS + 3) / DT; i++) {
      run.train.handle = track.speedCommandAt(run.train.s) < 69 * MPH ? handle : 0;
      stepRun(run, track, DT);
      penalty ||= run.train.penalty;
    }
    assert.equal(penalty, expected, `handle at ${handle}`);
  }
});

test('film limits replace the centerline limits where the film covers the line', () => {
  const data = {
    speed_limits: [
      { s0: 0, s1: 500, kmh: 80, source: 'osm' },
      { s0: 500, s1: 3000, kmh: 112.7, source: 'default' },
    ],
  };
  const profile = {
    limits: [
      { s0: 1000, s1: 1500, mph: 50 },
      { s0: 1700, s1: 2000, mph: 27 },
    ],
  };

  const merged = withFilmLimits(data, profile).speed_limits;

  assert.deepEqual(
    merged.map((r) => [r.s0, r.s1, Math.round(r.kmh / 1.609344), r.source]),
    [
      [0, 500, 50, 'osm'],
      [500, 1000, 70, 'default'],
      [1000, 1500, 50, 'film'],
      [1500, 1700, 50, 'film'], // the gap takes the faster neighbour
      [1700, 2000, 27, 'film'],
      [2000, 3000, 70, 'default'],
    ],
  );
  assert.equal(withFilmLimits(data, null), data); // no profile: the centerline limits stand
});

test('a train driven from A can stop at B and the doors open', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  const mark = track.stopPoint(track.stations[1]);
  const { train } = run;
  leaveFirst(run, track, DT);

  // Full power, then full service brake so as to stop 1 m short of the mark.
  for (let i = 0; i < 400 / DT && run.phase !== 'finished'; i++) {
    const limit = track.nextLowerLimit(train.s)?.limit ?? track.limitAt(train.s);
    const brakeDistance = train.v ** 2 / (2 * TRAIN.brakeService) + train.v * 1.6;
    if (train.s + brakeDistance >= mark - 0.3) train.handle = train.v > 1 ? -5 : -1;
    else train.handle = train.v < Math.min(limit, track.limitAt(train.s)) - 2 ? 5 : 0;
    if (train.v === 0 && run.phase === 'running' && train.s < mark - STOP.toleranceM) train.handle = 1;
    if (run.canOpenDoors) openDoors(run);
    stepRun(run, track, DT);
  }

  assert.equal(run.phase, 'finished');
  assert.equal(run.results[0].status, 'ok');
});
