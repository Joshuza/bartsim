// Every spot along the line looks at the train the same way, so E in Trackside does not go to the next spot. It goes round
// clearly different angles where the train is: the train coming, beside it, from behind it, and from across the tracks where there is room.
// Run with: node --test test/tracksideAngles.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import './cameraStage.js'; // stands in for the browser
import { AUDIO, MODELS, TRAIN, setCars } from '../src/config.js';
import { nearestTrackS } from '../src/outsideView.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { createAngles } from '../src/views/angles.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const RED = ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json'];
const OPEN_AIR = [24000, 33500, 40000]; // forward arclength: Oakland, Albany and Richmond
const TUNNEL = 15000; // the Transbay Tube
const HZ = 30;
const deg = THREE.MathUtils.radToDeg;

async function ride(name) {
  const { createCameras } = await import('../src/cameras.js');
  const { json } = await import('../scripts/room-round.mjs');
  const data = await loadChained(`/sf/${name}`, json);
  const track = createTrack(data);
  const clock = { t: 0 };
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, track, sectionsAlong(await json(AUDIO.sectionsUrl), data), data, { now: () => clock.t, calm: () => false });
  const frame = (s, n = 1) => {
    for (let i = 0; i < n; i++) (clock.t += 1 / HZ, cameras.update(s));
  };
  return { track, cameras, canvas, frame };
}

/** Which way the camera looks, and how far the nearest part of the train is. */
function picture({ cameras, track }, front) {
  const { camera } = cameras;
  const at = nearestTrackS(track, camera.position, cameras.s, 60);
  const near = new THREE.Vector3(...track.at(Math.max(Math.min(at, front), front - TRAIN.lengthM)));
  return { way: camera.getWorldDirection(new THREE.Vector3()), m: camera.position.distanceTo(near), eye: camera.position.clone(), at };
}

/** Press E until it comes round, and list what is wrong. */
function goRound(set, front, where) {
  const { cameras, frame } = set;
  const bad = [];
  cameras.show('cab');
  frame(front, 3);
  cameras.show('trackside');
  frame(front, HZ);
  let before = picture(set, front);
  const first = before;
  let presses = 0;
  if (cameras.spot === null) return { bad: [`${where}: one angle only`], presses };
  do {
    cameras.nextSpot();
    frame(front, HZ);
    const now = picture(set, front);
    presses += 1;
    const turned = deg(now.way.angleTo(before.way));
    const share = now.m / before.m;
    if (turned < 40 && share > 0.5 && share < 2) bad.push(`${where}, press ${presses}: turned ${turned.toFixed(0)} degrees, ${before.m.toFixed(0)} m to ${now.m.toFixed(0)} m`);
    if (now.at - front > MODELS.showAheadM || front - now.at > cameras.keptM) bad.push(`${where}, press ${presses}: stands where nothing is drawn`);
    before = now;
  } while (presses < 5 && before.eye.distanceTo(first.eye) > 0.01);
  if (presses === 5) bad.push(`${where}: never came round to the first angle`);
  return { bad, presses };
}

test('E goes round clearly different angles at every stop and between them', { skip: !haveAssets && 'no models' }, async () => {
  const bad = [];
  let presses = 0;
  for (const cars of [3, 8, 10]) {
    setCars(cars);
    for (const name of RED) {
      const set = await ride(name);
      const { track } = set;
      const stops = track.stations.map((station) => [track.stopPoint(station), station.name]);
      const own = (m) => (track.modelDir > 0 ? m : nearestTrackS(track, new THREE.Vector3(...forward.at(m)), track.length - (m - track.modelS(track.length)), 400));
      forward ??= track;
      const between = [...OPEN_AIR, TUNNEL].map((m) => [own(m), `at ${m}`]);
      for (const [front, where] of [...stops, ...between]) {
        const round = goRound(set, front, `${name} ${cars} cars, ${where}`);
        bad.push(...round.bad);
        presses += round.presses;
      }
    }
  }
  setCars(8);
  assert.deepEqual(bad, []);
  assert.ok(presses > 2 * 2 * 28 * 2, `${presses} presses`);
});
let forward = null; // the line toward Richmond, to find the same places on the other track

test('the chosen angle stays as the train drives on, in the drawn world and without staying dark', { skip: !haveAssets && 'no models' }, async () => {
  const bad = [];
  for (const cars of [3, 8, 10]) {
    setCars(cars);
    for (const name of RED) {
      const set = await ride(name);
      const { cameras, canvas, frame, track } = set;
      const { standing } = createAngles(track); // a stop may have no place for the angle: another one is shown there
      const marks = track.stations.map((station) => track.stopPoint(station));
      for (const [presses, angle] of [[1, 'beside'], [2, 'behind']]) for (let i = 1; i + 1 < marks.length; i++) {
        if (!standing(angle, marks[i], TRAIN.lengthM)) continue;
        const where = `${name} ${cars} cars, ${angle} from ${track.stations[i].name}`;
        cameras.show('trackside');
        frame(marks[i], 5);
        for (let k = 0; k < presses; k++) (cameras.nextSpot(), frame(marks[i], HZ));
        let [dark, longest, changes, last] = [0, 0, 0, cameras.s];
        const end = marks[i + 1];
        for (let s = marks[i]; s < end; s += Math.min(25, Math.sqrt(2 * 0.9 * (Math.min(s - marks[i], end - s) + 1))) / HZ) {
          frame(s);
          dark = Number(canvas.style.opacity || 1) < 0.3 ? dark + 1 : 0;
          longest = Math.max(longest, dark);
          if (Math.abs(cameras.s - last) > 5) changes += 1;
          last = cameras.s;
          if (s - cameras.s > cameras.keptM + 2 || cameras.s - s > MODELS.showAheadM) { bad.push(`${where}: ${(s - cameras.s).toFixed(0)} m behind the front, out of the drawn world`); break; }
        }
        if (longest / HZ > 0.3) bad.push(`${where}: dark for ${(longest / HZ).toFixed(2)} s`);
        // 3 cars are past a place sooner: 71 changes from El Cerrito Del Norte to Richmond, and 74 before
        if (changes > (end - marks[i]) / (cars === 3 ? 50 : 60) + 3) bad.push(`${where}: ${changes} changes of place`);
        frame(end, HZ * 2);
        const stands = cameras.s - end;
        const right = angle === 'beside' ? stands < -10 && stands > 10 - TRAIN.lengthM : stands < -TRAIN.lengthM && stands > -TRAIN.lengthM - 50;
        if (!right && standing(angle, end, TRAIN.lengthM)) bad.push(`${where}: at the next stop the camera is ${stands.toFixed(0)} m from the front`);
      }
    }
  }
  setCars(8);
  assert.deepEqual(bad, []);
});

test('where there is one angle only, E does nothing and has no name', async () => {
  const { createTracksideView } = await import('../src/views/trackside.js');
  const { createTrackPoints } = await import('../src/views/trackPoints.js');
  const points = [];
  for (let s = 0; s <= 2000; s += 2) points.push([s, s, 0, 0]);
  const track = createTrack({ points, stations: [{ name: 'A', s_center: 107, s_platform_start: 0, s_platform_end: 213 }, { name: 'B', s_center: 1890, s_platform_start: 1787, s_platform_end: 2000 }] });
  const spots = [{ s: 700, from: 700, at: [0, 3, 3], platform: false }, { s: 1200, from: 1200, at: [0, 3, 3], platform: false }];
  const view = createTracksideView(createTrackPoints(track), spots);
  const camera = new THREE.PerspectiveCamera();
  view.place({ s: 500 });
  view.start();
  view.pose(camera, { s: 500 });
  const before = camera.position.clone();
  assert.equal(view.spot, null);
  view.again();
  view.pose(camera, { s: 500 });
  assert.ok(camera.position.distanceTo(before) < 1e-9);
});
