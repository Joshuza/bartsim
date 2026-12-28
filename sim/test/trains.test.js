// The two kinds of train (src/trains.js): the current one keeps every value it had, the legacy one is laid out and
// stops as the real one did, and each has its own sounds.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { afterEach, test } from 'node:test';
import { readGlb } from '../scripts/clearance.mjs';
import { soundsOf } from '../src/audio/engine.js';
import { flashLit } from '../src/doors.js';
import { atoDemand } from '../src/ato.js';
import { ATC, AUDIO, CAB, CAR, consistLength, LOOK, MPH, OTHER_TRAINS, RIDE, setCars, setTrain, STOP, TRAIN } from '../src/config.js';
import { familyOf, FOTF, isCCar, LEGACY, LEGACY_C, TRAINS, trainId, trainOfRun, trainOfTrip } from '../src/trains.js';
import { createTrack } from '../src/track.js';
import { SETTINGS } from '../src/ui/settings.js';

const C_CAR = new URL('../../assets/train/legacy_c_car.glb', import.meta.url);
const state = () => JSON.stringify([CAR, CAB, TRAIN, ATC, STOP, RIDE, LOOK, AUDIO]);
afterEach(() => setTrain('fotf'));

test('the current train is what it was, also after a trip with the other', () => {
  const before = state();
  assert.deepEqual([CAR.pitchM, CAR.url, CAB.eyeHeightM, STOP.doorCloseS, CAR.leadDoorsM.length], [21.34, '/train/fotf_d_car.glb', 2.24, 8.2, 3]);
  setTrain('legacy');
  assert.notEqual(state(), before);
  setTrain('fotf');
  assert.equal(state(), before);
});

test('the legacy train is ten cars of 216.4 m with two doorways a side', () => {
  setTrain('legacy');
  setCars(10);
  assert.ok(Math.abs(consistLength(10) - 216.44) < 0.05, `${consistLength(10)} m`);
  assert.equal(CAR.leadDoorsM.length, 2);
  assert.equal(CAR.middleDoorsM.length, 2);
});

test('every doorway of a legacy train opens where a new car\'s first or third door does', () => {
  // BART lined those doors of the new cars up with the marks its platforms had (blender/station_details.py door_marks).
  const station = { name: 'a', s_platform_start: 1000, s_platform_end: 1230, s_center: 1115 }; // longer than 700 ft, as some modelled platforms are
  const track = createTrack({ points: [[0, 0, 0, 0], [5000, 5000, 0, 0]], stations: [station, { name: 'far', s_platform_start: 3000, s_platform_end: 3214, s_center: 3107 }] });
  const usual = CAR.count;
  const doorways = (train, cars, pick) => {
    setTrain(train);
    setCars(cars);
    const lead = CAR.leadDoorsM.filter(pick);
    const middle = Array.from({ length: cars - 2 }, (_, i) => CAR.middleDoorsM.filter(pick).map((d) => CAR.leadPitchM + i * CAR.pitchM + d)).flat();
    return [...lead, ...middle, ...lead.map((d) => consistLength(cars) - d)].map((d) => track.stopPoint(station) - d);
  };
  for (const train of ['legacy', 'legacy_c']) for (const cars of [10, 8]) {
    const marks = doorways('fotf', cars, (_, i) => i !== 1);
    const off = doorways(train, cars, () => true).map((s) => Math.min(...marks.map((m) => Math.abs(m - s))));
    assert.equal(off.length, 2 * cars);
    assert.ok(Math.max(...off) < 0.5, `${train} ${cars} cars: ${off.map((d) => d.toFixed(2))}`);
  }
  setCars(usual);
});

test('every fact the game reads is in both tables', () => {
  for (const part of ['performance', 'car', 'doors', 'ride', 'look', 'sound']) {
    assert.deepEqual(Object.keys(FOTF[part]).filter((key) => !(key in LEGACY[part])), [], part);
  }
  assert.deepEqual(SETTINGS.train.options, ['fotf', 'legacy'], 'the one with C cars at its ends is no choice of its own');
  assert.equal(trainId('constructor'), 'fotf');
  assert.equal(trainId(null), 'fotf');
});

test('beside the legacy train both kinds run, each trip the same kind every time; beside the current one only its own', () => {
  const trips = Array.from({ length: 400 }, (_, i) => String(1840000 + i * 7));
  const legacy = trips.filter((id) => trainOfTrip(id, 'legacy') !== 'fotf').length / trips.length;
  assert.ok(Math.abs(legacy - 33 / 59) < 0.1, `${legacy}`);
  assert.ok(trips.every((id) => trainOfTrip(id, 'legacy') === trainOfTrip(id, 'legacy')));
  assert.ok(trips.every((id) => trainOfTrip(id, 'fotf') === 'fotf'));
});

test('a train plays its own clips where it has them, and never the other\'s', () => {
  const clip = (url, role, more = {}) => ({ url, role, ...more });
  const manifest = {
    traction_tones: 'tones.json',
    clips: [
      clip('roll', 'rolling'), clip('roll_old', 'rolling', { train: 'legacy' }), clip('horn', 'horn'),
      clip('cab', 'announcement', { voice: 'train' }), clip('cab_old', 'announcement', { voice: 'train', train: 'legacy' }), clip('platform', 'announcement', { voice: 'platform' }),
    ],
  };
  // What a legacy train keeps for the new ones beside it has a role of its own (other_, otherKindSounds.test.js).
  const others = (train) => soundsOf(manifest, train).clips.filter(({ role }) => role.startsWith('other_')).map(({ url }) => url);
  const urls = (train) => soundsOf(manifest, train).clips.map(({ url }) => url).filter((url) => !others(train).includes(url));
  assert.deepEqual(urls('fotf'), ['roll', 'horn', 'cab', 'platform']);
  assert.deepEqual(urls('legacy'), ['roll_old', 'horn', 'platform'], 'nobody speaks on board');
  assert.deepEqual([others('fotf'), others('legacy')], [[], ['roll']]);
});

test('in automatic the legacy train holds 65 mph under an 80 command, and the current one 78', () => {
  const track = { speedCommandAt: () => 80 * MPH, commandsAhead: () => [], grade: () => 0 };
  const aim = () => Math.round(atoDemand({ s: 0, v: 60 * MPH, effort: 0 }, track, 50000).target / MPH);
  assert.equal(aim(), 78);
  setTrain('legacy');
  assert.equal(aim(), 65);
});

test('a legacy car\'s red door lamps flash three times, the first half a second before the leaves move', () => {
  setTrain('legacy');
  const lit = Array.from({ length: STOP.doorsShutS * 100 }, (_, i) => flashLit(i / 100 + 0.005));
  const starts = lit.flatMap((on, i) => (on && !lit[i - 1] ? [i / 100] : []));
  assert.deepEqual(starts, [0, 0.5, 1].map((s) => STOP.closeLeadS - 0.5 + s));
  assert.ok(Math.abs(lit.filter(Boolean).length / 100 - 3 * 0.14) < 0.03);
});

test('the legacy train has one C car between other cars and the new one has none', () => {
  const { cCars, cUrl, set } = LEGACY.car;
  assert.deepEqual(set.flatMap((number, i) => (number >= 301 && number <= 450 ? [i] : [])), cCars);
  assert.ok(cCars.every((place) => place > 0 && place < set.length - 1));
  assert.ok(cUrl && !FOTF.car.cUrl);
});

test('C cars lead about one legacy trip in four, always the same ones, on both tracks', () => {
  const places = ['Richmond', 'Ashby', 'MacArthur', 'Embarcadero', 'Daly City', 'Colma', 'Millbrae'];
  const trips = places.flatMap((from) => ['north', 'south'].flatMap((way) => OTHER_TRAINS.times.map((time) => `red|${way}|${from}|${time}`)));
  const ledByC = (ids) => ids.filter((id) => id === 'legacy_c').length / ids.length;
  const own = trips.map((trip) => trainOfRun('legacy', trip));
  assert.ok(Math.abs(ledByC(own) - 0.25) < 0.1, `${ledByC(own)} of the player's`);
  assert.deepEqual(trips.map((trip) => trainOfRun('legacy', trip)), own);
  assert.ok(trips.every((trip) => trainOfRun('fotf', trip) === 'fotf'));
  const others = Array.from({ length: 311 }, (_, i) => trainOfTrip(1965000 + i, 'legacy')).filter((id) => id !== 'fotf');
  assert.ok(Math.abs(ledByC(others) - 0.25) < 0.08, `${ledByC(others)} of the others`);
});

test('an address may name the train with C cars at its ends, which a restart keeps, but only for a legacy trip', () => {
  const trip = Array.from({ length: 50 }, (_, i) => `trip ${i}`).find((name) => trainOfRun('legacy', name) === 'legacy');
  assert.equal(trainOfRun('legacy', trip, 'legacy_c'), 'legacy_c');
  assert.equal(trainOfRun('fotf', trip, 'legacy_c'), 'fotf', 'another train was picked since');
  assert.equal(trainOfRun('legacy', trip, 'fotf'), 'legacy');
  assert.deepEqual(['legacy_c', 'legacy', 'fotf', 'constructor', null].map(familyOf), ['legacy', 'legacy', 'fotf', 'fotf', 'fotf']);
  setTrain('legacy_c');
  assert.deepEqual([CAR.train, CAR.kind, STOP.doorCloseS, TRAIN.lengthM], ['legacy', 'legacy_c', LEGACY.doors.doorCloseS, consistLength(CAR.count)]);
});

test('a train led by a C car has one at each end and none between, with its own ten numbers', () => {
  const c = Array.from({ length: 10 }, (_, i) => isCCar(LEGACY_C.car, i, 10));
  assert.deepEqual(c.flatMap((is, i) => (is ? [i] : [])), [0, 9]);
  const { set } = LEGACY_C.car;
  assert.equal(new Set(set).size, 10);
  assert.deepEqual(set.flatMap((number, i) => (number >= 301 && number <= 450 ? [i] : [])), [0, 9]);
});

test("the C car's table fits its model: doorways, trucks, lamps, wiper and length", { skip: !existsSync(C_CAR) }, () => {
  const { json } = readGlb(C_CAR);
  const box = (name) => {
    const node = json.nodes.find((n) => n.name === name);
    const [x, y, z] = [0, 1, 2].map((k) => json.meshes[node.mesh].primitives.map((p) => json.accessors[p.attributes.POSITION]).reduce(([lo, hi], a) => [Math.min(lo, a.min[k]), Math.max(hi, a.max[k])], [Infinity, -Infinity]).map((v) => v + (node.translation?.[k] ?? 0)));
    return { x, y, z };
  };
  const middle = ([lo, hi]) => (lo + hi) / 2;
  const { car, ride, look } = LEGACY_C;
  car.leadDoorsM.forEach((d, i) => assert.ok(Math.abs(d + box(`door_left_${i + 1}a`).z[0]) < 0.12, `doorway ${i + 1}`));
  const trucks = ['truck_front', 'truck_rear'].map((name) => -middle(box(name).z));
  trucks.forEach((at, i) => assert.ok(Math.abs(middle(ride.axlesBehindNoseM.slice(2 * i, 2 * i + 2)) - at) < 0.02, `truck ${i + 1} at ${at}`));
  assert.ok(Math.abs(middle(box('headlight_left').y) - look.headlightHeightM) < 0.02);
  assert.ok(Math.abs(middle(box('marker_bar').y) - look.markerLamp.at[1]) < 0.01);
  assert.ok(Math.abs(box('coupler_rear').z[0] + car.leadPitchM) < 0.01, 'its length');
  const wiper = box('wiper');
  for (const [x, y] of [car.wiper.pivot, car.wiper.parked]) assert.ok(x > wiper.x[0] - 0.05 && x < wiper.x[1] + 0.05 && y > wiper.y[0] - 0.05 && y < wiper.y[1] + 0.05, `${x} ${y}`);
  const lastDoorway = -box('door_left_1a').z[1]; // of the car at the back, which is turned round
  assert.ok(car.backOffM < lastDoorway && car.backOffM > lastDoorway - 0.2, `a back ${car.backOffM} m off the platform, its last doorway ${lastDoorway} m from it`);
});
