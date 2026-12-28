// The choice of train: what the address, another tab and a second train on the
// line may change, and which cars stand where once the train has changed ends.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { CAR, consistLength, setCars, setTrain } from '../src/config.js';
import { keepTrying } from '../src/nextFrame.js';
import { createTrack } from '../src/track.js';
import { numbersOf, setLeads, trainOfTrip, TRAINS } from '../src/trains.js';
import { addressSettings, defaultSettings, withSetting } from '../src/ui/settings.js';
import { restartQuery } from '../src/ui/trip.js';

globalThis.window ??= { location: { search: '' } }; // scene.js asks the browser for these as soon as it is read
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const { CAB_LAMPS, changedEnds, darkLamps, measureCar, otherEnd } = await import('../src/car.js');
const { createOtherTrains, renumber } = await import('../src/otherTrains.js');

const SRC = new URL('../src/', import.meta.url);

test('a train picked over the one in the address stays picked when another setting changes', () => {
  const address = addressSettings({ train: 'legacy', limits: true });
  assert.equal(address.over(defaultSettings()).train, 'legacy');
  address.playerPicked('train');
  let settings = address.over(withSetting(defaultSettings(), 'train', 'fotf'));
  assert.equal(settings.train, 'fotf');
  address.playerPicked('weather');
  settings = address.over(withSetting(settings, 'weather', 'rain'));
  assert.deepEqual([settings.train, settings.weather, settings.limits], ['fotf', 'rain', true], 'and the rest of the address still holds');
});

test('no code calls an array method that browsers the game otherwise runs in do not have', () => {
  const files = readdirSync(SRC, { recursive: true }).filter((file) => file.endsWith('.js'));
  const newer = files.filter((file) => /\.(toReversed|toSorted|toSpliced)\(/.test(readFileSync(new URL(file, SRC), 'utf8')));
  assert.deepEqual(newer, []);
});

test('a restart drives the train that was running, whatever another tab has picked since', () => {
  setTrain('legacy');
  setCars(6);
  const query = new URLSearchParams(restartQuery({ line: 'red', direction: 'south', from: 'Ashby' }, '?train=fotf&cars=10'));
  setTrain('fotf');
  setCars(null);
  assert.deepEqual([query.get('train'), query.get('cars'), query.get('from')], ['legacy', '6', 'Ashby']);
  setTrain('legacy_c');
  assert.equal(new URLSearchParams(restartQuery({ line: 'red', direction: 'south', from: 'Ashby' }, '')).get('train'), 'legacy_c', 'with the cars that led it');
});

test('what the other trains need is asked for once they are wanted, again after a failure, and never twice', async () => {
  let wanted = false;
  let calls = 0;
  const failures = [];
  const ask = keepTrying(async () => { if (++calls === 1) throw new Error('offline'); }, () => wanted, 5, (error) => failures.push(error.message));
  await ask();
  assert.equal(calls, 0, 'not while they are switched off');
  wanted = true;
  await Promise.all([ask(), ask()]);
  assert.deepEqual([calls, failures], [1, ['offline']]);
  await new Promise((resolve) => setTimeout(resolve, 40));
  assert.equal(calls, 2, 'tried again by itself');
  await ask();
  assert.equal(calls, 2);
});

// --- The trains on the other track ---

const LENGTH = 4000;
const LEAVES = 15 * 3600;
const straight = (at) => Array.from({ length: LENGTH / 2 + 1 }, (_, i) => at(i * 2));
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });

function part(name, z0, z1) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, z1 - z0).translate(0, 0.5, (z0 + z1) / 2), new THREE.MeshStandardMaterial());
  mesh.name = name;
  return mesh;
}

function boxCar({ noseOverhangM: front, pitchM }) {
  const back = front - pitchM;
  return new THREE.Group().add(part('truck_front', front - 5, front - 3), part('truck_rear', back + 3, back + 5), part('coupler_front', front - 1, front), part('coupler_rear', back, back + 1));
}

/** One train of a kind, a new one unless told, on the other track beside a legacy player, with the models of the kinds in `loaded` there. */
function besideLegacy(t, loaded, runs = 'fotf') {
  setTrain('legacy');
  t.after(() => setTrain('fotf'));
  const track = createTrack({ points: straight((s) => [s, 0, s, 0]), stations: [station('Glen Park', 300), station('Balboa Park', 3400)], speed_limits: [] });
  const other = { points: straight((s) => [s, -10, LENGTH - s, 0, LENGTH - s]), stations: [station('Balboa Park', LENGTH - 3614), station('Glen Park', LENGTH - 514)] };
  const id = Array.from({ length: 50 }, (_, i) => `trip${i}`).find((trip) => trainOfTrip(trip, 'legacy') === runs);
  const timetable = { stations: ['Balboa Park', 'Glen Park'], ends: {}, trips: [{ id, line: 'Yellow-S', destination: 'SFO Airport', cars: 8, times: [[LEAVES - 20, LEAVES], [LEAVES + 180, LEAVES + 200]] }] };
  const copies = [];
  const templates = Object.fromEntries(['legacy', 'legacy_c', 'fotf'].map((kind) => {
    const copy = () => {
      const car = boxCar(TRAINS[kind].car);
      copies.push({ kind, car });
      return car;
    };
    const copyCabCar = () => copy().add(...CAB_LAMPS.map((name) => part(name, 0, 0.1)));
    const spec = measureCar(boxCar(TRAINS[kind].car));
    return [kind, { copyCabCar, copyMiddleCar: copy, cabClips: [], middleClips: [], cabCarSpec: spec, middleSpec: spec, car: TRAINS[kind].car, signsFor: () => ({ materials: {}, say() {} }) }];
  }));
  const trains = createOtherTrains(new THREE.Scene(), (kind) => (loaded.has(kind) ? templates[kind] : null), track, other, timetable, { enabled: () => true, startS: () => LEAVES });
  const at = (s, clock, cameraS = s) => {
    const camera = new THREE.PerspectiveCamera(60, 1.6, 0.1, 5000);
    camera.position.fromArray(track.at(cameraS, [0, 0, 0])).add(new THREE.Vector3(0, 5, 0));
    camera.lookAt(new THREE.Vector3().fromArray(trains.track.at(trains.track.stations[0].s_center, [0, 0, 0])));
    trains.update({ waitedS: 0, clock, train: { s, v: 0 } }, camera.position, camera);
    const drawn = new Set(copies.filter(({ car }) => car.visible).map(({ kind }) => kind));
    return { heard: trains.nearby[0], drawn: [...drawn] };
  };
  return { at, trains, copies };
}

test('a new train beside a legacy one is a new one or not there yet, never an old one', async (t) => {
  const loaded = new Set(['legacy']);
  const { at, trains } = besideLegacy(t, loaded);
  const is = ({ heard, drawn }, kind) => {
    assert.deepEqual(drawn, [kind]);
    assert.deepEqual([heard.model, heard.lengthM], [TRAINS[kind].car, consistLength(8, TRAINS[kind].car)]);
  };
  const notThere = { heard: undefined, drawn: [] };
  assert.deepEqual(at(3500, 5), notThere);
  loaded.add('fotf');
  assert.deepEqual(at(3500, 6), notThere, 'its cars are not made in the frame that needs them');
  globalThis.requestAnimationFrame = setImmediate;
  t.after(() => delete globalThis.requestAnimationFrame);
  await trains.makeReady(async () => {});
  assert.deepEqual(at(3500, 7), notThere, 'nor does it appear beside the cab once they are');
  assert.deepEqual(at(100, 8, 3500), notThere, 'nor beside a camera left standing there');
  at(100, 8); // the player is far away for a moment
  is(at(3500, 9), 'fotf');
});

test('a train that is not there for want of cars is on no map and no board, and none is announced', async (t) => {
  const loaded = new Set(['legacy']);
  const { at, trains } = besideLegacy(t, loaded);
  const told = () => [trains.running().length, trains.arrivals('Balboa Park', 3).length, Boolean(trains.nextArrival('Glen Park'))];
  at(100, 5);
  assert.deepEqual(told(), [1, 1, true], 'far off it may still come');
  at(100, 6, 3500);
  assert.deepEqual(told(), [0, 0, false], 'near the camera alone');
  at(100, 7);
  at(3500, 8);
  assert.deepEqual(told(), [0, 0, false]);
  loaded.add('fotf');
  globalThis.requestAnimationFrame = setImmediate;
  t.after(() => delete globalThis.requestAnimationFrame);
  await trains.makeReady(async () => {});
  at(3500, 9);
  assert.deepEqual(told(), [0, 0, false], 'its cars are in, and it is still away');
  at(100, 10);
  assert.deepEqual(told(), [1, 1, true]);
});

test('a train of the pool takes its new numbers a car a frame far off, and all at once when it is near', () => {
  const pooled = () => ({ numberedFor: 'before', toNumber: [], cars: Array.from({ length: 10 }, () => new THREE.Group()), templates: { car: TRAINS.fotf.car } });
  const numbered = ({ cars }) => cars.filter((car) => car.userData.carNumber).length;
  const far = pooled();
  renumber(far, 'trip');
  assert.equal(numbered(far), 1);
  renumber(far, 'trip', true);
  assert.equal(numbered(far), 10, 'the rest at once, should it come near first');
  const near = pooled();
  renumber(near, 'trip', true);
  assert.equal(numbered(near), 10);
});

// --- The lamps at a train's ends ---

const lampsLit = (car) => CAB_LAMPS.filter((name) => car.getObjectByName(name)?.visible);
const TAIL = ['taillight_left', 'taillight_right', 'marker_bar']; // the box over the door is red or out there (trainSigns.js tailMarker)

test('the last car of the player\'s train shows its red lamps whichever car leads, and still does after a change of ends', () => {
  for (const count of [3, 8, 10]) {
    const shown = Array.from({ length: count - 1 }, (_, k) => CAB_LAMPS.filter((name) => !darkLamps(k + 1, count).includes(name)));
    assert.deepEqual(shown, [...Array(count - 2).fill([]), TAIL], `${count} cars`);
    // The lamps belong to the models, and both end models keep their places: the player always drives the first.
    const cars = Array.from({ length: count }, (_, i) => ({ i, turned: i === count - 1 }));
    const after = changedEnds(cars);
    assert.deepEqual([after[0], after.at(-1)], [cars[0], cars.at(-1)]);
  }
});

test('a passing train has its headlights in front and its red lamps behind, led by A, C or new cars', async (t) => {
  globalThis.requestAnimationFrame = setImmediate;
  t.after(() => delete globalThis.requestAnimationFrame);
  for (const kind of ['legacy', 'legacy_c', 'fotf']) {
    const { at, trains, copies } = besideLegacy(t, new Set(['legacy', kind]), kind);
    await trains.makeReady(async () => {});
    at(100, 8); // the player is far away for a moment
    assert.deepEqual(at(3500, 9).drawn, [kind]);
    const lit = copies.filter(({ car }) => car.visible).map(({ car }) => lampsLit(car)).filter((names) => names.length);
    assert.deepEqual(lit, [['headlight_left', 'headlight_right', 'marker_bar'], TAIL], kind);
  }
});

// --- The player's cars ---

test('the cars keep their places and numbers when the driver changes ends at SFO', () => {
  const { car } = TRAINS.legacy;
  const stations = [{}, { reverse: { fold_s: 1000 } }, {}];
  for (const direction of ['north', 'south']) assert.deepEqual([900, 1100].map((s) => setLeads(stations, s, direction)), [false, true], direction);
  assert.deepEqual(['north', 'south'].map((direction) => setLeads([{}, {}], 500, direction)), [true, false], 'a trip that does not pass SFO');
  for (const count of [3, 8, 10]) {
    const into = numbersOf(car, count, false);
    assert.deepEqual([...into].reverse(), numbersOf(car, count, true), `${count} cars`);
    assert.ok([into[0], into.at(-1)].every((number) => number < 1300), 'an A car at each end');
  }
  assert.equal(numbersOf(car, 10, true)[0], 1272, 'which led the last train north');

  const train = ['cab', 'p', 'q', 'r', 'tail'].map((name, i) => ({ name, turned: i === 1 || i === 4 }));
  const after = changedEnds(train);
  assert.deepEqual(after.map(({ name, turned }) => `${name} ${turned}`), ['cab false', 'r true', 'q true', 'p false', 'tail true']);
  assert.deepEqual(changedEnds(after), train, 'and back');

  // The riders: the last car's are found in the first one, and the others' where they were. The list goes on with other trains.
  const cars = ['cab', 'p', 'q', 'tail', 'another train'];
  assert.deepEqual(cars.map((name) => otherEnd(cars, 4, name)), ['tail', 'p', 'q', 'cab', 'another train']);
});
