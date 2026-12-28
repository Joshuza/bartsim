// The trains on the other track: how long a passing train stays in view, whose stop
// marks and door times it keeps, and what becomes of a spare train (src/otherTrains.js, otherTrainsSchedule.js).
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { ATC, CAR, consistLength, setTrain, TRAIN } from '../src/config.js';
import { createOtherTrack, createSchedule, doorsOpenAt } from '../src/otherTrainsSchedule.js';
import { createTrack } from '../src/track.js';
import { trainOfTrip, TRAINS } from '../src/trains.js';

globalThis.window ??= { location: { search: '' } }; // scene.js asks the browser for these as soon as it is read
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const { measureCar } = await import('../src/car.js');
const { createOtherTrains } = await import('../src/otherTrains.js');

const LENGTH = 4000;
const LEAVES = 15 * 3600;
const straight = (at) => Array.from({ length: LENGTH / 2 + 1 }, (_, i) => at(i * 2));
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });
const mainTrack = () => createTrack({ points: straight((s) => [s, 0, s, 0]), stations: [station('Glen Park', 300), station('Balboa Park', 3400)], speed_limits: [] });
const OTHER = { points: straight((s) => [s, -10, LENGTH - s, 0, LENGTH - s]), stations: [station('Balboa Park', LENGTH - 3614), station('Glen Park', LENGTH - 514)] };
const trip = (id, laterS = 0) => ({ id, line: 'Yellow-S', destination: 'SFO Airport', cars: 8, times: [[LEAVES - 20 + laterS, LEAVES + laterS], [LEAVES + 180 + laterS, LEAVES + 200 + laterS]] });
const timetable = (...trips) => ({ stations: ['Balboa Park', 'Glen Park'], ends: {}, trips });

function part(name, z0, z1) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, z1 - z0).translate(0, 0.5, (z0 + z1) / 2), new THREE.MeshStandardMaterial());
  mesh.name = name;
  return mesh;
}

function boxCar() {
  const front = CAR.noseOverhangM;
  const back = front - CAR.pitchM;
  return new THREE.Group().add(part('truck_front', front - 5, front - 3), part('truck_rear', back + 3, back + 5), part('coupler_front', front - 1, front), part('coupler_rear', back, back + 1));
}

function otherTrains(...trips) {
  const scene = new THREE.Scene();
  const copies = [];
  const copy = () => {
    const car = boxCar();
    copies.push(car);
    return car;
  };
  const spec = measureCar(boxCar());
  const templates = { copyCabCar: copy, copyMiddleCar: copy, cabClips: [], middleClips: [], cabCarSpec: spec, middleSpec: spec, car: CAR, signsFor: () => ({ materials: {}, say() {} }) };
  const track = mainTrack();
  const trains = createOtherTrains(scene, () => templates, track, OTHER, timetable(...trips), { enabled: () => true, startS: () => LEAVES });
  return { scene, copies, track, trains };
}

test('the other trains bring no light of their own into a scene whose models are readied', () => {
  const scene = new THREE.Scene();
  createOtherTrains(scene, () => null, mainTrack(), OTHER, timetable(), { enabled: () => true, startS: () => LEAVES }, undefined, null, { update() {} });
  let count = 0;
  scene.traverse((o) => (count += Boolean(o.isLight)));
  assert.equal(count, 0);
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.ok(game.indexOf('createTrainLights(scene)') < game.indexOf('createModels('), 'made before any model is loaded');
});

test('a train that has passed is drawn for as long as the camera sees it, and only then', () => {
  const PLAYER_S = 2500;
  /** Whether it is drawn with its near end so far behind the player, seen from the player's front toward s = `toward`. */
  const passes = (toward) => {
    const { copies, track, trains } = otherTrains(trip('one'));
    const camera = new THREE.PerspectiveCamera(60, 1.6, 0.1, 5000);
    camera.position.fromArray(track.at(PLAYER_S)).setY(3);
    camera.lookAt(new THREE.Vector3().fromArray(track.at(toward)));
    const rows = [];
    for (let clock = 0; clock < 200; clock += 0.5) {
      trains.update({ waitedS: 0, clock, train: { s: PLAYER_S, v: 0 } }, camera.position, camera);
      const [where] = trains.schedule.running(LEAVES + clock);
      if (!where) continue;
      rows.push({ behindM: PLAYER_S - trains.sMainAt(where.s - where.train.lengthM), cars: copies.filter((car) => car.visible).length });
    }
    return rows.filter(({ behindM }) => behindM > 360);
  };
  const back = passes(0);
  assert.ok(back.filter(({ behindM }) => behindM < 690).length > 10);
  for (const { behindM, cars } of back) assert.equal(cars, behindM < 699 ? 8 : 0, `${behindM.toFixed(0)} m behind, looking back`);
  assert.ok(passes(LENGTH).every(({ cars }) => cars === 0), 'behind a camera that looks ahead nothing is drawn');
});

test('beside a legacy train a new one stops at its own mark and works its doors at its own times', (t) => {
  const own = () => OTHER.stations.map((st) => createTrack(OTHER).stopPoint(st, consistLength(8, TRAINS.fotf.car)));
  const marks = own(); // as the player's train is the new one
  setTrain('legacy');
  t.after(() => setTrain('fotf'));
  const id = Array.from({ length: 50 }, (_, i) => `trip${i}`).find((name) => trainOfTrip(name, 'legacy') === 'fotf');
  const { track } = createOtherTrack(OTHER, mainTrack());
  const [train] = createSchedule(timetable(trip(id)), track).trains;
  assert.deepEqual(train.stops.map(({ s }) => s), marks);

  const { fotf, legacy } = TRAINS;
  const between = (fotf.doors.doorCloseS + legacy.doors.doorCloseS) / 2;
  const open = (doorTimes) => doorsOpenAt({ standing: true, stoodS: 12, standLeftS: between, doorTimes });
  assert.deepEqual([open(fotf.doors), open(legacy.doors)], [false, true], 'the new train needs longer to close its doors');
  assert.equal(open(undefined), true, "without its own, the player's");
});

test('every train made for the other track is used, also when trains come by while the spares are made', async (t) => {
  const { scene, copies, trains } = otherTrains(...[0, 12, 24, 36].map((laterS, i) => trip(`t${i}`, laterS)));
  let frames = 0;
  globalThis.requestAnimationFrame = (next) => {
    if (++frames === 3) for (let clock = 0; clock < 250; clock += 0.5) trains.update({ waitedS: 0, clock, train: { s: 2000, v: 0 } }, new THREE.Vector3());
    setTimeout(next);
  };
  t.after(() => delete globalThis.requestAnimationFrame);
  await trains.makeReady(async () => {});
  assert.ok(copies.length >= 40);
  assert.ok(copies.every((car) => car.parent === scene), 'none was made and thrown away');
});

test('each kind of train drives by its own figures, whichever the player has', () => {
  const ids = Array.from({ length: 60 }, (_, i) => `t${i}`);
  const id = (family) => ids.find((x) => trainOfTrip(x, 'legacy').startsWith(family));
  const track = createOtherTrack(OTHER, mainTrack()).track;
  const legs = (player, trainId) => {
    setTrain(player);
    const figures = JSON.stringify([TRAIN, ATC]);
    const [{ phases }] = createSchedule(timetable(trip(trainId)), track).trains;
    assert.equal(JSON.stringify([TRAIN, ATC]), figures, "the player's own figures are untouched");
    return phases.filter((p) => p.leg).map((p) => p.leg);
  };
  try {
    assert.deepEqual(legs('legacy', id('fotf')), legs('fotf', id('fotf')), 'a new train drives as a new one beside a legacy player');
    assert.ok(legs('legacy', id('legacy'))[1].duration > legs('legacy', id('fotf'))[1].duration, 'and a legacy train takes longer to the next station');
  } finally {
    setTrain('fotf');
  }
});
