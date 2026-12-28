// Tests for the weight of the ride: the damped spring the cab view moves on, the
// lean from curvature and cant, where the switch jolts fall, the start of a run, and the
// handle's travel between notches (src/ride.js, src/train.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { G, HANDLE_NOTCHES, HANDLE_TRAVEL, MPH, RIDE } from '../src/config.js';
import { createRide, createSpring, designCant, feltSideways, signedCurvature, stepSpring, switchSpots, wheelsOver } from '../src/ride.js';
import { createTrack } from '../src/track.js';
import { createTrain, leverNotch, stepTrain } from '../src/train.js';

const DT = 1 / 60;

test('the spring lags its target, overshoots a little and settles on it', () => {
  const spring = createSpring();
  stepSpring(spring, 1, 0.1, RIDE.bodyHz, RIDE.bodyDamping);
  assert.ok(spring.x > 0 && spring.x < 0.3, `after 0.1 s it has only started: ${spring.x}`);
  let peak = 0;
  for (let t = 0; t < 3; t += DT) {
    stepSpring(spring, 1, DT, RIDE.bodyHz, RIDE.bodyDamping);
    peak = Math.max(peak, spring.x);
  }
  assert.ok(peak > 1.05 && peak < 1.5, `one modest overshoot: peak ${peak}`);
  for (let t = 0; t < 5; t += DT) stepSpring(spring, 1, DT, RIDE.bodyHz, RIDE.bodyDamping);
  assert.ok(Math.abs(spring.x - 1) < 0.01, `settled: ${spring.x}`);
});

test('a long frame steps the spring the same as many short ones', () => {
  const long = createSpring();
  const short = createSpring();
  stepSpring(long, 1, 0.25, RIDE.joltHz, RIDE.joltDamping);
  for (let i = 0; i < 30; i++) stepSpring(short, 1, 0.25 / 30, RIDE.joltHz, RIDE.joltDamping);
  assert.ok(Math.abs(long.x - short.x) < 0.02, `${long.x} against ${short.x}`);
});

// A track that runs straight east for 400 m, then turns left round a 300 m radius.
function curveTrack(limitMph = 45) {
  const radius = 300;
  const points = [];
  for (let s = 0; s <= 1200; s += 2) {
    if (s <= 400) points.push([s, s, 0, 0]);
    else {
      const angle = (s - 400) / radius;
      points.push([s, 400 + radius * Math.sin(angle), radius * (1 - Math.cos(angle)), 0]);
    }
  }
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 50, s_platform_start: start, s_platform_end: start + 100, platform_side: 'left' });
  const data = { points, stations: [station('A', 0), station('B', 1000)], speed_limits: [{ s0: 0, s1: 1200, kmh: (limitMph * MPH) * 3.6 }] };
  return { data, track: createTrack(data) };
}

test('curvature is signed, positive turning left, and measures the radius', () => {
  const { data } = curveTrack();
  const k = signedCurvature(data.points);
  assert.equal(k[100], 0, 'straight at 200 m');
  assert.ok(Math.abs(k[400] - 1 / 300) < 2e-4, `1/300 at 800 m: ${k[400]}`);
  const mirrored = signedCurvature(data.points.map(([s, e, n, u]) => [s, e, -n, u]));
  assert.ok(mirrored[400] < 0, 'a right-hand curve is negative');
});

test('cant follows the design rules: none on a slight curve, equilibrium, then the 4 in cap', () => {
  assert.equal(designCant(1 / 5000, 30 * MPH), 0, 'under 1/2 in of equilibrium gets none');
  const equilibrium = (RIDE.railSpacingM * (35 * MPH) ** 2) / (G * 600);
  assert.ok(Math.abs(designCant(1 / 600, 35 * MPH) - equilibrium) < 1e-9, 'balanced at the design speed');
  assert.equal(designCant(1 / 200, 60 * MPH), RIDE.maxCantM, 'capped at 4 in');
  // At its design speed, on a curve under the cap, a rider feels nothing sideways.
  assert.ok(Math.abs(feltSideways(35 * MPH, 1 / 600, equilibrium)) < 1e-9);
  // Standing on a canted curve, the car leans in: the felt push is toward the inside.
  assert.ok(feltSideways(0, 1 / 600, equilibrium) < 0);
});

test('the car leans out on a left curve taken faster than its cant allows, then settles back', () => {
  const { data, track } = curveTrack(30);
  const ride = createRide(track, data, null);
  const train = { s: 700, v: 40 * MPH, a: 0, startCount: 0 };
  for (let t = 0; t < 4; t += DT) ride.step(train, DT);
  const felt = ride.feltAt(700, train.v);
  assert.ok(felt > 0, 'pushed to the right, the outside of a left curve');
  assert.ok(Math.abs(ride.roll - (RIDE.flexibility * felt) / G) < 1e-3, `roll ${ride.roll} settles on s × the cant deficiency`);
  assert.ok(ride.roll > 0.005 && ride.roll < 0.05, `about a degree: ${ride.roll}`);
  // Far over the curve's speed the lean stops at the line's design maximum of unbalance.
  train.v = 80 * MPH;
  for (let t = 0; t < 4; t += DT) ride.step(train, DT);
  const most = (RIDE.flexibility * RIDE.maxUnbalanceM) / RIDE.railSpacingM;
  assert.ok(Math.abs(ride.roll - most) < 1e-3, `held at ${most}: ${ride.roll}`);
  train.s = 200; // a straight
  for (let t = 0; t < 6; t += DT) ride.step(train, DT);
  assert.ok(Math.abs(ride.roll) < 1e-3, `upright again on the straight: ${ride.roll}`);
});

test('the head pitches back on acceleration and forward on braking, scaled by the setting', () => {
  const { data, track } = curveTrack();
  let strength = 1;
  const ride = createRide(track, data, null, { strength: () => strength });
  const train = { s: 100, v: 10, a: 1.34, startCount: 0 };
  for (let t = 0; t < 4; t += DT) ride.step(train, DT);
  assert.ok(Math.abs(ride.pitch - RIDE.headPitchPerMs2 * 1.34) < 1e-4, `looking up under power: ${ride.pitch}`);
  assert.ok(ride.surge < 0, 'and the head is back');
  train.a = -1.34;
  for (let t = 0; t < 4; t += DT) ride.step(train, DT);
  assert.ok(ride.pitch < 0, 'looking down under the brake');
  strength = 0;
  ride.step(train, DT);
  assert.equal(Math.abs(ride.pitch), 0, 'Cab motion at 0 holds the view still');
});

test('switch jolts come when each wheel of the lead car is over the switch, and only then', () => {
  const spots = switchSpots({ landmarks: [{ type: 'wall_light', s: 10 }, { type: 'switch', s: 500, side: 'left' }] });
  assert.deepEqual(spots, [{ s: 500, away: 1 }]);
  const out = { weight: 0, sway: 0 };
  const [first, second, third] = RIDE.axlesBehindNoseM;
  assert.equal(wheelsOver(490, 500 + first - 0.01, spots, out).weight, 0, 'the first wheel has not reached it yet');
  assert.equal(wheelsOver(500 + first - 0.01, 500 + first, spots, out).weight, RIDE.axleWeights[0], 'the first wheel');
  assert.equal(out.sway, RIDE.axleWeights[0], 'shoved away from the joining track');
  assert.equal(wheelsOver(500 + second - 0.1, 500 + second + 0.1, spots, out).weight, RIDE.axleWeights[1], 'the second wheel');
  assert.equal(wheelsOver(500 + second + 0.1, 500 + third - 0.1, spots, out).weight, 0, 'nothing between the trucks');
  assert.equal(wheelsOver(400, 1000, spots, out).weight, 0, 'a jump (restart or ?s=) shakes nothing');
  assert.equal(wheelsOver(600, 600, spots, out).weight, 0, 'standing still shakes nothing');

  const { data, track } = curveTrack();
  const ride = createRide(track, data, { landmarks: [{ type: 'switch', s: 500, side: 'left' }] });
  const train = { s: 490, v: 50 * MPH, a: 0, startCount: 0 };
  let lowest = 0;
  while (train.s < 530) {
    train.s += train.v * DT;
    ride.step(train, DT);
    lowest = Math.min(lowest, ride.heave);
  }
  assert.equal(ride.jolts, 4, 'one jolt for each of the four wheelsets');
  assert.ok(lowest < -RIDE.joltM * 0.5, `the cab dips: ${lowest}`);
});

test('the start count goes up once each time the train moves off from a stop', () => {
  const train = createTrain(0);
  train.handle = HANDLE_NOTCHES;
  for (let i = 0; i < 120; i++) stepTrain(train, 0, DT);
  assert.equal(train.startCount, 1);
  train.handle = -HANDLE_NOTCHES;
  for (let i = 0; i < 1200 && train.v > 0; i++) stepTrain(train, 0, DT);
  assert.equal(train.v, 0);
  train.handle = HANDLE_NOTCHES;
  for (let i = 0; i < 120; i++) stepTrain(train, 0, DT);
  assert.equal(train.startCount, 2);
});

test('the handle starts moving on the next step and takes its travel time to reach a notch', () => {
  const train = createTrain(0);
  train.leverNotchS = HANDLE_TRAVEL.notchS;
  train.handle = -HANDLE_NOTCHES + 1; // one notch off full service
  stepTrain(train, 0, DT);
  assert.ok(train.lever > -HANDLE_NOTCHES, 'it moved at once');
  assert.ok(train.lever < -HANDLE_NOTCHES + 1, 'but has not arrived');
  for (let t = DT; t < HANDLE_TRAVEL.notchS + DT; t += DT) stepTrain(train, 0, DT);
  assert.equal(leverNotch(train), -HANDLE_NOTCHES + 1);

  // From full service to full power passes every notch in between, and the train only
  // takes power once the handle is past coast.
  train.handle = HANDLE_NOTCHES;
  const seen = new Set();
  let poweredAt = null;
  for (let t = 0; t < 2; t += DT) {
    stepTrain(train, 0, DT);
    seen.add(leverNotch(train));
    if (poweredAt === null && train.effort > 0) poweredAt = t;
  }
  assert.equal(seen.size, 2 * HANDLE_NOTCHES, 'every notch on the way');
  const coastReachedS = (HANDLE_NOTCHES - 1 + 0.5) * HANDLE_TRAVEL.notchS;
  assert.ok(poweredAt >= coastReachedS - DT, `power after the handle passed coast: ${poweredAt} s`);
});

test('with handle travel off the handle jumps, as before', () => {
  const train = createTrain(0);
  train.handle = HANDLE_NOTCHES;
  stepTrain(train, 0, DT);
  assert.equal(train.lever, HANDLE_NOTCHES);
});
