// The cars of a train meet coupler face to coupler face with both trucks on the rails
// (src/consist.js), on straight track, on BART's tightest curve and on the real line.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { placeConsist, placeOnce, xEndAhead } from '../src/consist.js';
import { createTrack } from '../src/track.js';

// The models' measurements (assets/train/fotf_*_car.glb, node bounds of truck_* and coupler_*):
// trucks 15.24 m apart, coupler faces 21.336 m apart (70 ft, bart.gov System Facts).
const D = { frontCouplerZ: 0.4, frontTruckZ: -2.648, rearTruckZ: -17.888, rearCouplerZ: -20.936 };
const E = { frontCouplerZ: 0, frontTruckZ: -3.048, rearTruckZ: -18.288, rearCouplerZ: -21.336 };
const TRAIN = [{ spec: D }, ...Array.from({ length: 6 }, (_, i) => ({ spec: E, turned: xEndAhead(i + 1) })), { spec: D, turned: true }];
const MEET_M = 0.02;
const ON_RAIL_M = 0.01;
const MAX_SWING_M = 0.15; // a coupler swinging further than this would show a placement bug
// Minimum turning radius of BART cars, 120 m (390 ft): Wikipedia, "Bay Area Rapid Transit rolling stock".
const TIGHTEST_RADIUS_M = 120;

test('a train of ten has all three kinds of joint between its X and Y ends', () => {
  const turned = [false, ...Array.from({ length: 8 }, (_, i) => xEndAhead(i + 1)), true]; // a D car has its Y at the cab
  const joints = turned.slice(1).map((here, i) => [turned[i] ? 'Y' : 'X', here ? 'X' : 'Y'].sort().join(''));
  const count = (kind) => joints.filter((joint) => joint === kind).length;
  assert.deepEqual([count('XY'), count('YY'), count('XX')], [4, 2, 3]);
});

const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/** A made-up line: 400 m straight, then a 120 m radius curve turning 90 degrees, then straight. */
function curvedTrack() {
  const points = [];
  const straight = 400;
  const arc = (TIGHTEST_RADIUS_M * Math.PI) / 2;
  for (let s = 0; s <= straight * 2 + arc; s += 2) {
    let x;
    let y;
    if (s <= straight) [x, y] = [0, s];
    else if (s <= straight + arc) {
      const angle = (s - straight) / TIGHTEST_RADIUS_M;
      [x, y] = [TIGHTEST_RADIUS_M * (1 - Math.cos(angle)), straight + TIGHTEST_RADIUS_M * Math.sin(angle)];
    } else [x, y] = [TIGHTEST_RADIUS_M + (s - straight - arc), straight + TIGHTEST_RADIUS_M];
    points.push([s, x, y, 0]);
  }
  return createTrack({ points, stations: [{ name: 'A', s_center: 0 }, { name: 'B', s_center: 900 }] });
}

/** Metres from a point to the nearest point of the centreline between arclengths s0 and s1 (coarse, then fine). */
function offTrack(track, point, s0, s1) {
  let near = s0;
  for (let s = s0; s <= s1; s += 0.5) if (distance(point, track.at(s)) < distance(point, track.at(near))) near = s;
  let best = Infinity;
  for (let s = near - 1; s <= near + 1; s += 0.002) best = Math.min(best, distance(point, track.at(s)));
  return best;
}

const leftOf = (f) => {
  const n = Math.hypot(f[2], f[0]);
  return [f[2] / n, 0, -f[0] / n];
};
/** A car's coupler faces toward the train's front and back after its couplers swivel. */
function swivelled(car, turned) {
  const left = leftOf(car.forward);
  const [frontShift, backShift] = turned ? [car.rearCouplerShiftM, car.frontCouplerShiftM] : [car.frontCouplerShiftM, car.rearCouplerShiftM];
  return { front: car.frontFace.map((v, k) => v + left[k] * frontShift), back: car.backFace.map((v, k) => v + left[k] * backShift) };
}

/** The worst coupler gap (after swivelling), swivel and truck centre off the rails, for a train whose nose is at sNose. */
function worst(track, sNose) {
  const cars = placeConsist(track, sNose, TRAIN);
  const faces = cars.map((car, i) => swivelled(car, TRAIN[i].turned));
  let gap = 0;
  let swivel = 0;
  let offRail = 0;
  for (const [i, car] of cars.entries()) {
    if (i > 0) gap = Math.max(gap, distance(faces[i - 1].back, faces[i].front));
    swivel = Math.max(swivel, Math.abs(car.frontCouplerShiftM), Math.abs(car.rearCouplerShiftM));
    for (const truck of [car.frontTruck, car.rearTruck]) offRail = Math.max(offRail, offTrack(track, truck, sNose - 200, sNose + 5));
  }
  return { gap, swivel, offRail };
}

test('cars meet coupler face to coupler face on straight track', () => {
  const track = curvedTrack();
  const cars = placeConsist(track, 300, TRAIN);
  for (let i = 1; i < cars.length; i++) assert.ok(distance(cars[i - 1].backFace, cars[i].frontFace) < 0.001);
  // 8 cars of 21.336 m over coupler faces, less the lead car's 0.4 m coupler ahead of its nose.
  assert.ok(Math.abs(cars.at(-1).backFace[2] + (300 + 0.4 - 8 * 21.336)) < 0.001, 'the tail coupler is where 8 cars end');
});

test('cars meet within 2 cm with their trucks on the rails on a 120 m curve', () => {
  const track = curvedTrack();
  for (let s = 400; s <= 800; s += 25) {
    const { gap, swivel, offRail } = worst(track, s);
    assert.ok(gap < MEET_M, `coupler gap ${gap.toFixed(3)} m with the nose at ${s}`);
    assert.ok(swivel < MAX_SWING_M, `a coupler swings ${swivel.toFixed(3)} m with the nose at ${s}`);
    assert.ok(offRail < ON_RAIL_M, `a truck ${offRail.toFixed(3)} m off the rails with the nose at ${s}`);
  }
});

test('the turned-round last car faces backward with its cab at the tail', () => {
  const cars = placeConsist(curvedTrack(), 300, TRAIN);
  assert.ok(cars.at(-1).forward[2] > 0.999, 'its +Z points back along the line (z is minus north)');
  assert.ok(cars[0].forward[2] < -0.999);
});

const realLine = new URL('../../assets/sf/centerline.json', import.meta.url);
test('cars meet, trucks on the rails, along the whole real line', { skip: !existsSync(realLine) && 'no assets/sf/centerline.json' }, () => {
  const track = createTrack(JSON.parse(readFileSync(realLine)));
  for (let s = 200; s < track.length; s += 50) {
    const { gap, swivel, offRail } = worst(track, s);
    assert.ok(gap < MEET_M, `coupler gap ${gap.toFixed(3)} m with the nose at ${s}`);
    assert.ok(swivel < MAX_SWING_M, `a coupler swings ${swivel.toFixed(3)} m with the nose at ${s}`);
    assert.ok(offRail < ON_RAIL_M, `a truck ${offRail.toFixed(3)} m off the rails with the nose at ${s}`);
  }
});

test('a train placed again where it stands is worked out once, and anew once it moves or its cars change', () => {
  const track = curvedTrack();
  const place = placeOnce();
  const first = place(track, 500, TRAIN);
  assert.equal(place(track, 500, TRAIN), first); // standing still: the same placement, no new arrays
  assert.deepEqual(first, placeConsist(track, 500, TRAIN));
  const moved = place(track, 501, TRAIN);
  assert.notEqual(moved, first);
  assert.deepEqual(moved, placeConsist(track, 501, TRAIN));
  const turnedRound = [...TRAIN].reverse(); // the ends changed: a new car list
  assert.deepEqual(place(track, 501, turnedRound), placeConsist(track, 501, turnedRound));
});

test('a train that reaches back past the first point of the line keeps its cars whole, as ten legacy cars do at Millbrae', () => {
  const track = { start: 0, at: (s, out = [0, 0, 0]) => Object.assign(out, [0, 0, Math.max(s, 0)]) }; // the line's own at() stops at its start
  const spec = { frontCouplerZ: 0, frontTruckZ: -3, rearTruckZ: -18, rearCouplerZ: -21 };
  const [lead, last] = placeConsist(track, 36, [{ spec }, { spec, turned: true }]); // the last truck stands 3 m before the start
  assert.ok(Math.abs(last.frontTruck[2] - last.rearTruck[2] - 15) < 1e-6, 'its trucks are a car apart');
  assert.ok(Math.abs(last.backFace[2] + 6) < 1e-6, 'and its back is where the train ends');
  assert.ok(Math.abs(lead.backFace[2] - last.frontFace[2]) < 1e-6);
});
