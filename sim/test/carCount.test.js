// The number of cars is the player's to choose on Play, 3 to 10, 8 unless chosen.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AUDIO, CAR, CAR_COUNTS, setCars, TRAIN } from '../src/config.js';
import { placeConsist, xEndAhead } from '../src/consist.js';
import { doorOffsets } from '../src/peoplePlacement.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';
import { joinedCab, LEGACY, TRAINS } from '../src/trains.js';
import { SETTINGS } from '../src/ui/settings.js';

globalThis.window ??= { location: { search: '' } }; // scene.js asks the browser for these as soon as it is read
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const { placeInTrain } = await import('../src/otherTrains.js');

const CAR_M = CAR.pitchM;

// A straight, level line with two stations whose platforms are 700 ft long (10 cars).
function straightTrack() {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 5 * CAR_M, s_platform_start: start, s_platform_end: start + 10 * CAR_M, platform_side: 'both' });
  return createTrack({ points, stations: [station('A', 400), station('B', 2500)], speed_limits: [], scheduled_run_times_s: [{ from: 'A', to: 'B', seconds: 150 }] });
}

test('the train is 8 cars unless the player chooses, and any of 3 to 10 can be chosen', () => {
  assert.deepEqual(CAR_COUNTS, { min: 3, max: 10, default: 8 });
  assert.equal(SETTINGS.cars.default, '8');
  assert.deepEqual(SETTINGS.cars.options, ['3', '4', '5', '6', '7', '8', '9', '10']);
});

test('setCars sets the length of the train, its cars and the train the announcements describe', () => {
  try {
    setCars(3);
    assert.equal(CAR.count, 3);
    assert.equal(TRAIN.lengthM, 3 * CAR_M);
    assert.equal(AUDIO.service.cars, 3);
    setCars('10');
    assert.equal(CAR.count, 10);
    assert.equal(TRAIN.lengthM, 10 * CAR_M);
  } finally {
    setCars(8);
  }
});

test('a count out of range or not a whole number gives the default train', () => {
  try {
    for (const bad of [2, 11, 7.5, 'x', null, undefined]) {
      setCars(bad);
      assert.equal(CAR.count, 8, `${bad}`);
    }
  } finally {
    setCars(8);
  }
});

test('every length stops whole cars back from the head end, so its doors stand on the platform marks', () => {
  const track = straightTrack();
  const [station] = track.stations;
  try {
    for (let cars = 3; cars <= 10; cars++) {
      setCars(cars);
      const front = track.stopPoint(station);
      const back = (station.s_platform_end - front) / CAR_M;
      assert.ok(Math.abs(back - Math.round(back)) < 1e-9, `${cars} cars stop ${back} cars back`);
      assert.ok(front - TRAIN.lengthM >= station.s_platform_start - 1e-9, `${cars} cars stand on the platform`);
      // As near the middle as whole cars allow: never more than half a car off centre.
      const middle = front - TRAIN.lengthM / 2;
      assert.ok(Math.abs(middle - (station.s_platform_start + station.s_platform_end) / 2) <= CAR_M / 2 + 1e-9, `${cars} cars near the middle`);
    }
    setCars(8);
    assert.equal(track.stopPoint(station), station.s_platform_end - CAR_M, 'an 8-car train one car back, as in the Cab Cam rides');
    setCars(10);
    assert.equal(track.stopPoint(station), station.s_platform_end, 'a 10-car train at the end');
  } finally {
    setCars(8);
  }
});

test('the doors of every length open within the platform', () => {
  const track = straightTrack();
  const [station] = track.stations;
  try {
    for (let cars = 3; cars <= 10; cars++) {
      setCars(cars);
      const front = track.stopPoint(station);
      const doors = doorOffsets(CAR.count).map((d) => front - d);
      assert.equal(doors.length, 3 * cars, `${cars} cars have three doors a side each`);
      assert.ok(doors.every((s) => s > station.s_platform_start && s < station.s_platform_end), `${cars} cars' doors on the platform`);
    }
  } finally {
    setCars(8);
  }
});

test("a run made after setCars starts at that length's stopping point", () => {
  const track = straightTrack();
  try {
    setCars(4);
    const run = createRun(track);
    assert.equal(run.train.s, track.stations[0].s_platform_end - 3 * CAR_M);
  } finally {
    setCars(8);
  }
});

test('no module keeps a copy of the train length or car count made when it loads', async () => {
  const { readdirSync, readFileSync } = await import('node:fs');
  const root = new URL('../src/', import.meta.url);
  const files = readdirSync(root, { recursive: true }).filter((f) => f.endsWith('.js'));
  // A line at the top level of a module (no indent) that reads them: setCars comes later and it would not see it.
  const stale = files.flatMap((file) =>
    readFileSync(new URL(file, root), 'utf8').split('\n').filter((line) => /^(export )?(const|let) .*(TRAIN\.lengthM|CAR\.count)/.test(line) && !line.includes('=>')).map((line) => `${file}: ${line}`),
  );
  assert.deepEqual(stale, []);
});

test("BART's own length for the player's departure comes from its timetable, for the riders in each car", async () => {
  const { ownTrainCars } = await import('../src/otherTrainsSchedule.js');
  const track = straightTrack();
  const timetable = { stations: ['A', 'B'], trips: [{ line: 'Red-N', cars: 5, first: 0, times: [[100, 120], [300, 320]] }, { line: 'Yellow-N', cars: 10, first: 0, times: [[100, 120], [300, 320]] }] };
  assert.equal(ownTrainCars(timetable, track, 120, 'Red'), 5);
  assert.equal(ownTrainCars(timetable, track, 5000, 'Red'), undefined, 'no train of the line leaves then');
});

test('ten new cars are two trains of five, cab to cab in the middle, and no other train has a cab there', () => {
  const cabs = (car, n) => Array.from({ length: n }, (_, i) => joinedCab(car, i, n));
  assert.deepEqual(cabs(TRAINS.fotf.car, 10), [null, null, null, null, 'back', 'front', null, null, null, null]);
  for (let n = 3; n < 10; n++) assert.ok(cabs(TRAINS.fotf.car, n).every((cab) => cab === null), `${n} cars`);
  assert.ok(cabs(LEGACY.car, 10).every((cab) => cab === null), 'a legacy train');
});

test('a train on the other track uses one of its cars for every place, cab cars where the cabs are', () => {
  for (const { car } of [TRAINS.fotf, TRAINS.legacy]) {
    for (let n = 3; n <= 10; n++) {
      const used = Array.from({ length: car.joined ? 12 : 10 }, (_, i) => [placeInTrain(i, n, car), i === 0 || i >= 9]).filter(([place]) => place !== null);
      used.sort((a, b) => a[0] - b[0]);
      assert.deepEqual(used.map(([place]) => place), Array.from({ length: n }, (_, i) => i), `${n} cars`);
      for (const [place, isCab] of used) assert.equal(isCab, place === 0 || place === n - 1 || joinedCab(car, place, n) !== null, `car ${place + 1} of ${n}`);
    }
  }
});

test('the doorways of ten cars are where the coupled cars stand', () => {
  const car = TRAINS.fotf.car;
  const lead = { frontCouplerZ: car.noseOverhangM, frontTruckZ: -2.65, rearTruckZ: -17.89, rearCouplerZ: car.noseOverhangM - car.pitchM };
  const middle = { frontCouplerZ: 0, frontTruckZ: -3, rearTruckZ: -18.34, rearCouplerZ: -car.pitchM };
  const track = { at: (s) => [0, 0, -s], endAhead: () => Infinity }; // north is -Z
  const cars = Array.from({ length: 10 }, (_, i) => {
    const cab = joinedCab(car, i, 10);
    return i === 0 || i === 9 || cab ? { spec: lead, turned: i === 9 || cab === 'back' } : { spec: middle, turned: xEndAhead(i) };
  });
  const doors = placeConsist(track, 1000, cars).flatMap(({ origin, forward }, i) => (cars[i].spec === lead ? car.leadDoorsM : car.middleDoorsM).map((d) => 1000 + (origin[2] - forward[2] * d)));
  const wanted = doorOffsets(10, car);
  assert.equal(wanted.length, 30);
  assert.ok(wanted.every((d, k) => k === 0 || d > wanted[k - 1]), 'front to back');
  doors.sort((a, b) => a - b).forEach((d, k) => assert.ok(Math.abs(d - wanted[k]) < 0.01, `door ${k + 1}: ${d.toFixed(2)}, not ${wanted[k].toFixed(2)}`));
});
