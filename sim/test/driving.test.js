// Tests for driving like a BART train: the Fleet of the Future's traction and brakes,
// cab speed commands, automatic train operation, and station stops
// (src/train.js, src/track.js, src/ato.js, src/run.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CAB, MPH, STOP, TRAIN } from '../src/config.js';
import { openDoors } from '../src/operation.js';
import { setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, loadChained, speedCode, withPlatformCodes } from '../src/track.js';
import { createTrain, resistanceAccel, stepTrain, tractionAccel } from '../src/train.js';

const DT = 1 / 60;
const CAR_M = 21.34; // a Fleet of the Future car

// A straight, level 3 km line: stations A and B, and a 45 mph zone (a 50 mph code) from 1000 to 1400 m.
function straightTrack() {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });
  return createTrack({
    points,
    stations: [station('A', 0), station('B', 2500)],
    speed_limits: [{ s0: 1000, s1: 1400, kmh: 45 * 1.609344, source: 'film' }],
    scheduled_run_times_s: [{ from: 'A', to: 'B', seconds: 150 }],
  });
}

/** Run until finished or the time is up; returns the highest speed over the command seen. */
function runToEnd(run, track, seconds = 600, eachStep = () => {}) {
  let worstOver = -Infinity;
  for (let t = 0; t < seconds && run.phase !== 'finished'; t += DT) {
    eachStep(run);
    stepRun(run, track, DT);
    worstOver = Math.max(worstOver, run.train.v - run.speedCommand);
  }
  return worstOver;
}

test('an 8-car train stops one car short of the platform end, a 10-car train at the end', () => {
  const track = straightTrack();
  const b = track.stations[1];
  assert.ok(Math.abs(track.stopPoint(b, 8 * CAR_M) - (b.s_platform_end - CAR_M)) < 1e-9);
  assert.equal(track.stopPoint(b), track.stopPoint(b, 8 * CAR_M)); // the sim's own train is 8 cars
  assert.equal(track.stopPoint(b, 10 * CAR_M), b.s_platform_end);
  assert.equal(track.stopPoint(b, 11 * CAR_M), b.s_platform_end); // never past the end
});

test('on the real line the 8-car train stops where BART\'s 2025 Cab Cam trains stop, both ways', (t) => {
  // The Cab Cam measures the stopped camera about 20 m short of the platform end, ±10 % (2 m),
  // from the focal length and camera height (docs/cabcam-findings.md); the sim's camera is
  // CAB.eyeBehindFrontM behind the front.
  const assets = new URL('../../assets/sf/', import.meta.url);
  const [centerlineFile, cabcamFile] = ['centerline.json', 'cabcam_alignment.json'].map((f) => new URL(f, assets));
  if (!existsSync(centerlineFile) || !existsSync(cabcamFile)) return t.skip('assets/sf is not built');
  const track = createTrack(JSON.parse(readFileSync(centerlineFile)));
  const rides = Object.values(JSON.parse(readFileSync(cabcamFile)).rides);
  let checked = 0;
  for (const pin of rides.flatMap((ride) => ride.pins)) {
    const station = track.stations.find((st) => st.name === pin.name);
    if (!station) continue; // beyond San Francisco
    const measuredShort = pin.s_platform_end - pin.s_stop;
    const simShort = station.s_platform_end - (track.stopPoint(station) - CAB.eyeBehindFrontM);
    assert.ok(Math.abs(simShort - measuredShort) <= 0.1 * measuredShort + 0.5, `${pin.name}: camera ${simShort.toFixed(1)} m short, Cab Cam ${measuredShort.toFixed(1)} m`);
    checked += 1;
  }
  assert.ok(checked >= 15, `only ${checked} stops checked`);
});

test('from a standstill full power moves at once and reaches 30 mph in the time the Cab Cam videos show', () => {
  // 3.2 mph/s held to 31 mph (config.js PERFORMANCE): 9.4 s, plus about 0.3 s while the jerk limit
  // builds it up. BART's 2025 Cab Cam departures reach 30 mph in 9.5 to 11.1 s.
  const train = createTrain(0); // standing on full service brake
  train.handle = 5;
  let moving = null;
  let t = 0;
  for (; train.v < 30 * MPH && t < 30; t += DT) {
    stepTrain(train, 0, DT);
    if (moving === null && train.v > 0) moving = t;
  }
  assert.ok(moving < 0.05, `first moved after ${moving.toFixed(2)} s`);
  assert.ok(t > 9.4 && t < 10.2, `30 mph after ${t.toFixed(1)} s`);
});

test('at speed the power cuts back as fast as the jerk limit allows, and no faster', () => {
  const train = createTrain(0);
  train.v = 50 * MPH;
  train.effort = 1;
  train.handle = 0;
  let lastA = tractionAccel(train.v) - resistanceAccel(train.v);
  let worstJerk = 0;
  let t = 0;
  for (; train.effort > 0; t += DT) {
    stepTrain(train, 0, DT);
    worstJerk = Math.max(worstJerk, Math.abs(train.a - lastA) / DT);
    lastA = train.a;
  }
  // About 1.9 mph/s of power at 50 mph, gone at 2.5 mph/s per second: 0.75 s.
  assert.ok(t < 0.85, `power took ${t.toFixed(2)} s to cut`);
  assert.ok(worstJerk <= TRAIN.jerk * 1.05, `jerk ${(worstJerk / MPH).toFixed(2)} mph/s²`);
});

test('a speed limit becomes the next BART speed code up', () => {
  assert.equal(speedCode(45 * MPH) / MPH, 50);
  assert.equal(speedCode(33.4 * MPH) / MPH, 36);
  assert.equal(speedCode(70 * MPH) / MPH, 70);
  assert.equal(speedCode(95 * MPH) / MPH, 80); // above every code: the top one
  assert.equal(straightTrack().speedCommandAt(1200) / MPH, 50);
});

test('dwell is the film stop less the door closing, or BART standard 20 s elsewhere', () => {
  const track = straightTrack();
  assert.equal(track.dwellSeconds({ name: 'Powell Street' }), STOP.filmStandS['Powell Street'] - STOP.doorCloseS);
  assert.equal(track.dwellSeconds({ name: 'Nowhere' }), STOP.dwellS);
});

test('traction follows the configured curve: 3.2 mph/s held to 31 mph, 0.78 mph/s left at 80 mph', () => {
  assert.equal(tractionAccel(5), TRAIN.accelMax);
  assert.ok(Math.abs(TRAIN.accelMax / MPH - 3.2) < 1e-9);
  assert.ok(Math.abs(tractionAccel(30.9 * MPH) - TRAIN.accelMax) < 1e-9); // still full rate just under 31 mph
  assert.ok(tractionAccel(40 * MPH) < TRAIN.accelMax);
  const residual = (tractionAccel(79.99 * MPH) - resistanceAccel(79.99 * MPH)) / MPH;
  assert.ok(Math.abs(residual - 0.78) < 0.01, `residual ${residual.toFixed(3)} mph/s`);
});

test('the electric brake does the braking at speed and hands over to friction for the stop', () => {
  const train = createTrain(0);
  train.v = 20;
  train.effort = -1;
  stepTrain(train, 0, DT);
  assert.ok(train.brakeElectric > 0.99 && train.brakeFriction < 0.01);

  train.v = 0.5;
  stepTrain(train, 0, DT);
  assert.ok(train.brakeFriction > 0.8, `friction ${train.brakeFriction}`);
});

test('automatic operation drives A to B on its own, under the command, and stops on the mark', () => {
  const track = straightTrack();
  const run = createRun(track, { mode: 'auto' });

  const worstOver = runToEnd(run, track);

  assert.equal(run.phase, 'finished');
  assert.equal(run.results[0].status, 'ok');
  assert.ok(Math.abs(run.results[0].errorM) < 0.2, `stopped ${run.results[0].errorM.toFixed(2)} m from the mark`);
  assert.ok(worstOver <= 0, `went ${(worstOver / MPH).toFixed(1)} mph over the command`);
  assert.equal(run.results[0].mode, 'auto');
});

test('automatic operation holds a little under the command and slows for a lower one in time', () => {
  const track = straightTrack();
  const run = createRun(track, { mode: 'auto' });
  let atZone = null;
  let cruising = 0;
  runToEnd(run, track, 600, (r) => {
    if (atZone === null && r.train.s >= 1000) atZone = r.train.v;
    if (r.train.s > 600 && r.train.s < 900) cruising = Math.max(cruising, r.train.v);
  });

  assert.ok(atZone <= 50 * MPH, `entered the 50 mph zone at ${(atZone / MPH).toFixed(1)} mph`);
  assert.ok(cruising > 62 * MPH && cruising < 70 * MPH, `cruised at ${(cruising / MPH).toFixed(1)} mph under a 70 mph command`);
});

test('moving the handle takes over from automatic operation without a jump', () => {
  const track = straightTrack();
  const run = createRun(track, { mode: 'auto' });
  for (let t = 0; t < 30; t += DT) stepRun(run, track, DT);
  const effort = run.train.effort;

  setOperation(run, 'manual');

  assert.equal(run.mode, 'manual');
  assert.equal(run.train.autoDemand, null);
  assert.equal(run.train.handle, Math.round(effort * 5));
});

test('automatic operation drives the whole Red Line both ways, never over the speed command, and stops on every mark', async (t) => {
  const assets = new URL('../../assets/sf/', import.meta.url);
  for (const file of ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']) {
    if (!existsSync(new URL(file, assets))) return t.skip('assets/sf is not built');
    const track = createTrack(withPlatformCodes(await loadChained(file, async (url) => JSON.parse(readFileSync(new URL(url, assets))))));
    const run = createRun(track, { operation: 'auto' });
    let worst = { over: -Infinity };
    for (let s = 0; s < 9000 && run.phase !== 'finished'; s += 0.05) {
      stepRun(run, track, 0.05); // the longest step the game takes (game.js MAX_STEP_S)
      const { v, s: at } = run.train;
      const over = (v - track.speedCommandAt(at)) / MPH;
      if (over > worst.over) worst = { over, at };
      if (v > 0) assert.equal(run.doors, 'closed', `doors ${run.doors} on the move at s ${at.toFixed(0)}`);
    }
    assert.ok(worst.over <= 0, `${file}: ${worst.over.toFixed(2)} mph over at s ${worst.at.toFixed(0)}`);
    assert.equal(run.results.length, track.stations.length - 1);
    for (const r of run.results) assert.ok(r.status === 'ok' && Math.abs(r.errorM) < 0.2, `${r.station}: ${r.status}, ${r.errorM.toFixed(2)} m`);
  }
});
