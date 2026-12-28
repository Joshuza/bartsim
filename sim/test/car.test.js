// The cars themselves: measured from their models, put on the track, numbered, and the trains on
// the other track as the rest of the game sees them (src/car.js, carNumbers.js, otherTrains.js).
// The models here are plain boxes of the right size, so this runs without the built files.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { CAR } from '../src/config.js';
import { createTrack } from '../src/track.js';

// scene.js, which the cars are loaded with, asks the browser for these as soon as it is read.
globalThis.window ??= { location: { search: '' } };
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const { measureCar, placeOnTrack, poseCar } = await import('../src/car.js');
const { numberCar } = await import('../src/carNumbers.js');
const { createOtherTrains } = await import('../src/otherTrains.js');
const { tailMarker } = await import('../src/trainSigns.js');

const near = (a, b, tolerance, what) => assert.ok(Math.abs(a - b) <= tolerance, `${what}: ${a} is not within ${tolerance} of ${b}`);

/** A box from z0 to z1 with a name, as the car models name their trucks and couplers. */
function part(name, z0, z1) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, z1 - z0).translate(0, 0.5, (z0 + z1) / 2), new THREE.MeshStandardMaterial());
  mesh.name = name;
  return mesh;
}

/** A car as long as CAR.pitchM, its trucks evenly set in from its ends. */
function boxCar() {
  const car = new THREE.Group();
  const front = CAR.noseOverhangM;
  const back = front - CAR.pitchM;
  car.add(part('truck_front', front - 5, front - 3), part('truck_rear', back + 3, back + 5), part('coupler_front', front - 1, front), part('coupler_rear', back, back + 1));
  return car;
}

const straight = (lengthM, at) => Array.from({ length: lengthM / 2 + 1 }, (_, i) => at(i * 2));
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });

test('a car is measured by its trucks and couplers, however far off its model stands', () => {
  const car = boxCar();
  const spec = measureCar(car);
  near(spec.frontCouplerZ - spec.rearCouplerZ, CAR.pitchM, 1e-6, 'coupler to coupler');
  near(spec.frontTruckZ, CAR.noseOverhangM - 4, 1e-6, 'the front truck');
  car.position.set(100, 5, -40);
  const moved = measureCar(car);
  for (const key of Object.keys(spec)) near(moved[key], spec[key], 1e-6, key);
});

test('a car model without one of its trucks is refused by name', () => {
  const car = boxCar();
  car.remove(car.getObjectByName('truck_rear'));
  assert.throws(() => measureCar(car), /truck_rear/);
});

test('a car on the track stands at its place and points the way the train goes', () => {
  const track = createTrack({ points: straight(1000, (s) => [s, s, 0, 12]), stations: [station('A', 100), station('B', 700)], speed_limits: [] }); // due east, 12 m up
  const car = new THREE.Object3D();
  placeOnTrack(car, track, 400, CAR.headingSpanM);
  const forward = new THREE.Vector3(0, 0, 1).applyQuaternion(car.quaternion);
  near(car.position.x, 400, 0.01, 'east');
  near(car.position.y, 12, 0.01, 'height');
  near(forward.x, 1, 1e-3, 'facing east');
});

test('a car posed on a moving rig ends up in the same place as one posed in the scene, couplers swung', () => {
  const placed = { origin: [10, 2, -30], forward: [1, 0, 0], frontCouplerShiftM: 0.2, rearCouplerShiftM: 0 };
  const free = boxCar();
  const spec = measureCar(free);
  poseCar(free, placed, spec);
  const rig = new THREE.Group();
  rig.position.set(-7, 1, 3);
  rig.rotation.y = 0.8;
  const hung = boxCar();
  rig.add(hung);
  rig.updateMatrixWorld(true);
  poseCar(hung, placed, spec);
  for (const car of [free, hung]) {
    car.updateWorldMatrix(true, true);
    const at = car.getWorldPosition(new THREE.Vector3());
    near(at.distanceTo(new THREE.Vector3(10, 2, -30)), 0, 1e-6, 'the place');
    const coupler = car.getObjectByName('coupler_front');
    const face = new THREE.Vector3(0, 0, spec.frontCouplerZ).applyMatrix4(coupler.matrix);
    const pivot = new THREE.Vector3(0, 0, spec.frontPivotZ).applyMatrix4(coupler.matrix);
    near(face.x, 0.2, 1e-6, 'the coupler face moves sideways by what was asked');
    near(pivot.distanceTo(new THREE.Vector3(0, 0, spec.frontPivotZ)), 0, 1e-6, 'its inner end stays');
  }
});

test('a coupler whose node has an offset of its own, as in the web copies, swings from its place on the car', () => {
  const placed = { origin: [0, 0, 0], forward: [0, 0, 1], frontCouplerShiftM: 0.2, rearCouplerShiftM: -0.1 };
  const plain = boxCar();
  const offset = boxCar();
  for (const name of ['coupler_front', 'coupler_rear']) { // the same shape, kept round its own middle, smaller by half
    const node = offset.getObjectByName(name);
    const middle = new THREE.Box3().setFromObject(node).getCenter(new THREE.Vector3());
    node.geometry.translate(-middle.x, -middle.y, -middle.z).scale(2, 2, 2);
    node.position.copy(middle);
    node.scale.setScalar(0.5);
  }
  const spec = measureCar(plain);
  for (let frame = 0; frame < 3; frame++) for (const car of [plain, offset]) poseCar(car, placed, spec); // it must not creep
  for (const name of ['coupler_front', 'coupler_rear']) {
    const [want, got] = [plain, offset].map((car) => new THREE.Box3().setFromObject(car.getObjectByName(name)));
    near(got.min.distanceTo(want.min) + got.max.distanceTo(want.max), 0, 1e-6, name);
  }
});

test('every car gets a number of its own, in the range of the cars BART has', () => {
  const numbers = (kind, count) => Array.from({ length: count }, () => numberCar(new THREE.Group(), kind));
  for (const [kind, low, high] of [['d', 3001, 3310], ['e', 4001, 4760]]) {
    const given = numbers(kind, high - low + 1);
    assert.equal(new Set(given).size, given.length, `no ${kind.toUpperCase()} car number twice`);
    assert.ok(given.every((n) => n >= low && n <= high));
  }
});

test('the red lamps at the tail of one train leave the amber ones of the others alone', () => {
  const amber = new THREE.MeshStandardMaterial({ color: '#ffb000', emissive: '#ffb000' });
  const [front, tail] = [0, 1].map(() => {
    const bar = part('marker_bar', 0, 1);
    bar.material = amber;
    return new THREE.Group().add(bar);
  });
  tailMarker(tail);
  assert.equal(front.children[0].material.color.getHexString(), 'ffb000');
  const red = tail.children[0].material.color;
  assert.ok(red.r > 4 * red.g, 'the tail is red');
  tailMarker(new THREE.Group()); // a model without the lamps is left as it is
  const box = part('marker_bar', 0, 1);
  box.material = Object.assign(amber.clone(), { name: 'legacy_emit_marker' });
  const legacyTail = new THREE.Group().add(box);
  tailMarker(legacyTail);
  assert.equal(legacyTail.children[0].material.emissiveIntensity, 0, "a legacy train's is out at the tail");
});

test('a tail marker made while the fronts glare in the dark is as bright as the model has it', () => {
  const amber = new THREE.MeshStandardMaterial({ color: '#ffb000', emissive: '#ffb000', emissiveIntensity: 25 });
  amber.userData.lampLevel = 5; // trainLights.js brightened it five times
  const bar = part('marker_bar', 0, 1);
  bar.material = amber;
  const tail = new THREE.Group().add(bar);
  tailMarker(tail);
  assert.equal(tail.children[0].material.emissiveIntensity, 5);
  assert.equal(amber.emissiveIntensity, 25, 'the fronts keep their glare');
});

// --- The trains on the other track ---

const LENGTH = 4000;

/**
 * A 4 km line with a player's track and the other one 10 m beside it, `below` metres lower, and one train of `cars`
 * from Balboa Park at 15:00, which joins or leaves the line where `ends` says if `trip` names one of them.
 */
function otherTrains(cars, enabled = () => true, { below = 0, trip = {}, ends = {} } = {}) {
  const mainTrack = createTrack({ points: straight(LENGTH, (s) => [s, 0, s, 0]), stations: [station('Glen Park', 300), station('Balboa Park', 3400)], speed_limits: [] });
  const otherData = {
    points: straight(LENGTH, (s) => [s, -10, LENGTH - s, -below, LENGTH - s]),
    stations: [station('Balboa Park', LENGTH - 3614), station('Glen Park', LENGTH - 514)],
  };
  const leaves = 15 * 3600;
  const timetable = { stations: ['Balboa Park', 'Glen Park'], ends, trips: [{ id: 'one', line: 'Yellow-S', destination: 'SFO Airport', cars, times: [[leaves - 20, leaves], [leaves + 180, leaves + 200]], ...trip }] };
  const scene = new THREE.Scene();
  const copies = [];
  const copy = () => {
    const car = boxCar();
    car.add(part('marker_bar', 0, 1));
    copies.push(car);
    return car;
  };
  const spec = measureCar(boxCar());
  const templates = { copyCabCar: copy, copyMiddleCar: copy, cabClips: [], middleClips: [], cabCarSpec: spec, middleSpec: spec, car: CAR, signsFor: () => ({ materials: {}, say() {} }) };
  return { mainTrack, copies, trains: createOtherTrains(scene, () => templates, mainTrack, otherData, timetable, { enabled, startS: () => leaves }) };
}

/** Run the other trains for `seconds` with the player standing at s, calling see() each half second. */
function watch(trains, s, seconds, see) {
  for (let clock = 0; clock <= seconds; clock += 0.5) {
    trains.update({ waitedS: 0, clock, train: { s, v: 0 } }, new THREE.Vector3());
    see(trains.nearby[0] ?? null, clock);
  }
}

test('a train on the other track comes closer, passes and goes away, as its sound is told', () => {
  const { trains } = otherTrains(8);
  const seen = [];
  watch(trains, 2000, 600, (train) => train && seen.push({ gap: train.gapM, closing: train.closingMps, v: train.speedMps }));
  assert.ok(seen.length > 20, 'it was heard');
  const beside = seen.findIndex(({ gap }) => gap === 0);
  assert.ok(beside > 0 && beside < seen.length - 1, 'it came, was beside the player, and left');
  assert.ok(seen.slice(0, beside).every(({ closing, v }) => closing >= 0 && Math.abs(closing - v) < 1e-9), 'closing on the way in');
  const after = seen.slice(seen.findLastIndex(({ gap }) => gap === 0) + 1);
  assert.ok(after.length && after.every(({ closing }) => closing <= 0), 'opening on the way out');
});

test('while the tab is hidden the sound still hears a train come and go, and nothing is moved in the scene', async () => {
  const { trains, copies } = otherTrains(8);
  const seen = [];
  for (let clock = 0; clock <= 600; clock += 1) {
    trains.follow({ waitedS: 0, clock, train: { s: 2000, v: 0 } });
    seen.push(trains.nearby.length);
  }
  assert.ok(seen.includes(1), 'it came by');
  assert.equal(seen.at(-1), 0, 'and went');
  assert.equal(copies.length, 0);
  const game = await (await import('node:fs/promises')).readFile(new URL('../src/game.js', import.meta.url), 'utf8');
  const hidden = game.slice(game.indexOf('if (!document.hidden) return;'), game.indexOf('HIDDEN_TICK_MS);'));
  assert.match(hidden, /run\.timeOfDayS = [^]*otherTrains\?\.follow\(run\);[^]*sound\.update\(/, 'game.js moves them on before its sound');
});

test('only as many cars are drawn as the train has, coupled in one line', () => {
  const { trains, copies } = otherTrains(6);
  let most = 0;
  watch(trains, 2000, 600, () => {
    const shown = copies.filter((car) => car.visible);
    most = Math.max(most, shown.length);
    const along = shown.map((car) => car.position.z).sort((a, b) => a - b);
    // The last car is turned round, so its own origin is at its far end: only the cars between are evenly spaced.
    for (let i = 2; i < along.length - 1; i++) assert.ok(along[i] - along[i - 1] < 2 * CAR.pitchM + 0.1, 'no gap in the train');
  });
  assert.equal(most, 6);
});

// A train coming into or leaving the reach the cars are drawn in (700 m ahead of the player, 350 m behind) must not be
// cut there car by car, or its end car shows without an end.
test('a train comes into and leaves view whole, never cut at the edge of the reach it is drawn in', () => {
  const { trains, copies } = otherTrains(6);
  const counts = new Set();
  watch(trains, 2000, 600, () => counts.add(copies.filter((car) => car.visible).length));
  assert.deepEqual([...counts].sort((a, b) => a - b), [0, 6]);
});

test('a train at the platform names its station, and says where it is going next once it moves', () => {
  const { trains } = otherTrains(8);
  const stood = new Set();
  const next = new Set();
  watch(trains, 3500, 600, (train) => {
    if (!train) return;
    if (train.standing) {
      stood.add(train.stationName);
      assert.ok(train.standLeftS >= 0 && train.nextStop === null);
    } else if (train.nextStop) {
      next.add(train.nextStop.name);
      assert.ok(train.nextStop.toStopM > 0);
    }
  });
  assert.deepEqual([...stood], ['Balboa Park']);
  assert.deepEqual([...next], ['Balboa Park', 'Glen Park'], 'first the station it comes into, then the one after');
});

test('with the other trains switched off nothing is drawn, heard or on the signs', () => {
  let on = true;
  const { trains, copies } = otherTrains(8, () => on);
  watch(trains, 3500, 5, () => {});
  on = false;
  trains.update({ waitedS: 0, clock: 5.5, train: { s: 3500, v: 0 } }, new THREE.Vector3());
  assert.equal(trains.nearby.length, 0);
  assert.ok(copies.every((car) => !car.visible));
  assert.deepEqual(trains.arrivals('Glen Park', 3), []);
  assert.equal(trains.nextArrival('Glen Park'), null);
});

test('the signs name the line without its direction, and the wait falls as the train comes', () => {
  const { trains } = otherTrains(8);
  const waits = [];
  watch(trains, 400, 100, () => {
    const [first] = trains.arrivals('Glen Park', 1);
    if (first) waits.push(first);
  });
  assert.equal(waits[0].line, 'Yellow');
  assert.equal(waits[0].destination, 'SFO Airport');
  assert.ok(waits.at(-1).inS < waits[0].inS - 50);
});

test('the other trains are made one car a frame, each readied, so none is built as it comes into view', async () => {
  const { trains, copies } = otherTrains(8);
  const readied = [];
  const perFrame = [];
  globalThis.requestAnimationFrame = (next) => (perFrame.push(copies.length), setTimeout(next));
  const lens = [];
  await trains.makeReady(async (car) => {
    readied.push(car);
    lens.push('LAMP_LENS' in (car.getObjectByName('marker_bar').material.defines ?? {}));
  });
  delete globalThis.requestAnimationFrame;
  const made = copies.length;
  assert.ok(perFrame.every((count, i) => count - (perFrame[i - 1] ?? 0) <= 1), 'at most one car a frame; a train\'s signs take one of their own');
  assert.deepEqual(readied, copies);
  assert.ok(lens[0], "the front car's lamps are lamps before their shaders are built, not as they come near");
  assert.ok(made > 0 && copies.every((car) => !car.visible), 'made, and out of sight');
  let passed = false;
  watch(trains, 2000, 600, (train) => (passed ||= Boolean(train)));
  assert.ok(passed, 'a train came by');
  assert.equal(copies.length, made, 'no car was built on the way');
});

test('with the other trains turned off none are made', async () => {
  const { trains, copies } = otherTrains(8, () => false);
  await trains.makeReady(async () => {});
  assert.equal(copies.length, 0);
});

test('a train that comes before its spare is made is still whole', async () => {
  const { trains, copies } = otherTrains(8);
  let frames = 0;
  globalThis.requestAnimationFrame = (next) => {
    if (++frames === 3) watch(trains, 2000, 600, () => {}); // a whole pass in the middle of the first spare
    setTimeout(next);
  };
  await trains.makeReady(async () => {});
  delete globalThis.requestAnimationFrame;
  const most = { cars: 0 };
  watch(trains, 2000, 600, () => (most.cars = Math.max(most.cars, copies.filter((car) => car.visible).length)));
  assert.equal(most.cars, 8);
});

test('a train turns off the line car by car at its junction, and is gone behind it', () => {
  const junction = 1500; // of the player's track, well past Glen Park the way the train goes
  const { trains, copies } = otherTrains(8, undefined, { trip: { leave: 'junction', times: [[54000, 54000]] }, ends: { junction } });
  const counts = [];
  watch(trains, 1600, 600, () => counts.push(copies.filter((car) => car.visible).length));
  const whole = counts.lastIndexOf(8);
  assert.ok(whole > 0, 'all of it came by');
  const leaving = counts.slice(whole);
  assert.ok(leaving.every((n, i) => i === 0 || (n <= leaving[i - 1] && leaving[i - 1] - n <= 1)), `cars left in view: ${leaving}`);
  assert.equal(leaving.at(-1), 0);
  for (const { sMainFront } of trains.nearby) assert.fail(`still heard at ${sMainFront}`);
});

test('a train on the floor below is not heard and lets no one out beside the player (12th and 19th Street)', () => {
  const { trains, copies } = otherTrains(8, undefined, { below: 5.5 });
  let drawn = false;
  watch(trains, 2000, 600, (train) => {
    assert.equal(train, null);
    drawn ||= copies.some((car) => car.visible);
  });
  assert.ok(drawn, 'it did run past');
  assert.equal(trains.nextArrival('Glen Park'), null, 'and the platform does not call it');
});
