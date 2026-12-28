// The views that stand or sit still (src/views/): where they stand, what they see, and the places measured ahead of time.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { existsSync } from 'node:fs';
import { Euler, Object3D, Triangle, Vector3 } from 'three';
import { eachTriangle, readGlb } from '../scripts/clearance.mjs';
import { ASSETS, json } from '../scripts/room-round.mjs';
import { CAR, setTrain, TRAIN } from '../src/config.js';
import { createTrack, loadChained } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { createPassengerView } from '../src/views/passenger.js';
import { createPlaces } from '../src/views/places.js';
import { PLACES } from '../src/views/placesTable.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { createTracksideView } from '../src/views/trackside.js';
import { open, stage } from './cameraStage.js';

const D_CAR = new URL('../../assets/train/fotf_d_car.glb', import.meta.url);
const CAR_FILE = existsSync(D_CAR) ? D_CAR : null;
const LEGACY_CAR = process.env.LEGACY_A_CAR ?? new URL('../../assets/train/legacy_a_car.glb', import.meta.url); // a trial car by its path
const LEGACY_C_CAR = new URL('../../assets/train/legacy_c_car.glb', import.meta.url);
const LENGTH_M = 4000;
const platform = (name, s, side = 'left') => ({ name, s_center: s, s_platform_start: s - 106, s_platform_end: s + 106, platform_side: side });
const NONE = { stops: {}, spots: [] };

/** A straight line with two stops on the way, and its places from a table. */
function line(north) {
  const points = [];
  for (let s = 0; s <= LENGTH_M; s += 2) points.push([s, s, 0, 0]);
  const data = { points, stations: [platform('A', 106), platform('Left', 1000), platform('Right', 2500, 'right'), platform('B', LENGTH_M - 106)] };
  const track = createTrack(data);
  return { track, places: createPlaces(track, data, { north: { ...NONE, ...north }, south: NONE }) };
}

// It also came down at every underground stop. There Outside has a place of its own now.
test('the default angle comes down at the stops the table lists, on the platform side', () => {
  const { track, places } = line({ stops: { Left: { hidden: [-90, -20], angle: [-30, 4, 2.6] } } });
  const left = track.stopPoint(track.stations[1]);
  const right = track.stopPoint(track.stations[2]);
  assert.equal(places.under(left - 140).share, 0);
  assert.deepEqual(places.under(left - 28), { share: 1, angle: [-30, 4, 2.6] });
  assert.equal(places.under(left + 65).share, 0, 'and up again past where the front of the longest train stands');
  assert.equal(places.under(right - 28).share, 0, 'elsewhere the usual angle stays');
  let last = 0;
  for (let s = left - 140; s < left - 28; s += 0.5) {
    const now = places.under(s).share;
    assert.ok(now >= last && now - last < 0.03, `at ${s}`);
    last = now;
  }
});

// Beside SFO the AirTrain's guideway and Highway 101 run over the track for 370 m, and the usual angle went through the guideway.
test('Outside stays low from under SFO\'s roof until it is past the guideway and the freeway, in both directions', { skip: !existsSync(new URL('sf/centerline_red_millbrae.json', ASSETS)) && 'no centerlines' }, async () => {
  for (const { centerlineUrl } of LINES.find((line) => line.id === 'red').directions) {
    const data = await loadChained(centerlineUrl, json);
    const track = createTrack(data);
    const places = createPlaces(track, data);
    const seen = [];
    for (let s = track.start; s < track.length; s += 5) {
      const m = track.modelS(s);
      if (m > -15390 && m < -15035) seen.push(places.under(s));
      if (m > -16258 && m < -15910) assert.equal(places.under(s).share, 1, `low on the side of Millbrae at ${m}`);
      if (m > -5100 && m < -4900) assert.equal(places.under(s).share, 1, `low under Colma's roof at ${m}`);
      if (m > -14985 && m < -14500) assert.equal(places.under(s).share, 0, `the usual angle again at ${m}`);
    }
    assert.ok(seen.length > 60, `${seen.length} places`);
    for (const { share, angle } of seen) assert.deepEqual([share, angle], [1, seen[0].angle]);
  }
});

test('underground Outside stands on the platform, never between the train and the wall across from it', () => {
  const { track, places } = line({});
  for (const [i, left] of [[1, 1], [2, -1]]) {
    const { mark, front, rear } = places.stands[i];
    assert.equal(mark, track.stopPoint(track.stations[i]));
    for (const { back, nearest, farthest } of [front, rear]) for (let m = nearest; m <= farthest; m += 1) {
      assert.ok(back(m)[1] * left > 1.6 + 1, `${back(m)}`);
      assert.ok(Math.abs(Math.abs(back(m)[0]) - m) < 1e-9, 'as far back as it is asked for');
    }
    assert.ok(front.from === mark && front.back(0)[0] < 0 && rear.from < mark && rear.back(0)[0] > 0, 'beside the train, looking at its end');
  }
});

test('there is a spot on every platform past where the train stops, and none beside the track just before one', () => {
  const { track, places } = line({ spots: [[500, 2, 3], [1000, 2, 3], [1300, -4, 3]], stops: { Left: { spot: [2.5, 2.7] } } });
  assert.deepEqual(places.spots.map(({ s, platform }) => platform || s), [true, 500, true, 1300, true, true]);
  const spot = places.spots[2];
  assert.ok(spot.s > track.stopPoint(track.stations[1]));
  assert.deepEqual(spot.at.slice(1), [2.5, 2.7]);
  assert.ok(places.spots[4].at[1] < 0, 'on the right where the platform is');
});

test('a platform spot can stand nearer to the mark, and a train that turns round has its own for the way out', () => {
  const points = [];
  for (let s = 0; s <= LENGTH_M; s += 2) points.push([s, s, 0, 0]);
  const turning = { ...platform('Turn', 1000), reverse: { fold_s: 1150 } };
  const data = { points, stations: [platform('A', 106), turning, platform('B', LENGTH_M - 106)] };
  const track = createTrack(data);
  const spotsFor = (row) => createPlaces(track, data, { north: { stops: { Turn: row }, spots: [] }, south: NONE }).spots.slice(1, 3).map(({ at }) => at);
  assert.deepEqual(spotsFor({ spot: [2.7, 2.75, 8], leaving: [3.8, 2.75, 16] }), [[8, 2.7, 2.75], [16, -3.8, 2.75]]);
  // At a stub the front stops 10 m short of the platform's end (STOP.stubStopM): 12 m past it would stand off the platform.
  assert.deepEqual(spotsFor({ spot: [2.7, 2.75] }), [[8.5, 2.7, 2.75], [12, -2.7, 2.75]]);
});

/** Ride past the spots and note each one the view moves to. */
function ridePast(from, to) {
  const { track, places } = line({ spots: [[300, 2, 3], [600, 2, 3], [1300, -4, 3], [1600, -4, 3], [2100, 2, 3]] });
  const view = createTracksideView(createTrackPoints(track), places.spots);
  const camera = new Object3D();
  const seen = [];
  view.place({ s: from });
  view.start();
  for (let s = from; s <= to; s += 1) {
    view.place({ s });
    view.due()?.();
    view.pose(camera, { s });
    const x = Math.round(camera.position.x);
    if (seen.at(-1)?.x !== x) seen.push({ x, s });
  }
  return { seen, view, camera, places, track };
}

test('Trackside waits for the train at each spot in turn, and moves on once it has passed', () => {
  const { seen, places } = ridePast(400, 2400);
  const spots = places.spots.map(({ s }) => Math.round(s));
  assert.deepEqual(seen.map(({ x }) => x), spots.filter((s) => s > 460 && s <= 2650), 'every spot once, in order');
  for (let i = 1; i < seen.length; i++) assert.ok(seen[i].s > seen[i - 1].x, 'not before the front is past the last one');
});

test('Trackside keeps the train close: it stays while the cars go by and uses a long lens while they are far off', () => {
  const { seen, view, camera } = ridePast(400, 2400);
  const gaps = seen.slice(1).map(({ s }, i) => s - seen[i].x);
  assert.ok(Math.max(...gaps) > TRAIN.lengthM - 20, `the last car is by where there is room: ${gaps}`);
  for (const gap of gaps) assert.ok(gap > 59 && gap < 200, `${gap} m past the spot when it leaves`);
  for (let i = 1; i < seen.length; i++) assert.ok(seen[i].x - seen[i].s > 59, 'the train is not on top of it at once');
  const spot = seen.at(-1).x;
  const heightAt = (m) => { // of a 3.2 m high front this far off, as a share of the picture at the usual 80 degrees
    view.place({ s: spot - m });
    view.pose(camera, { s: spot - m });
    return (3.2 * view.zoom) / (2 * m * Math.tan((40 * Math.PI) / 180));
  };
  const [far, near] = [heightAt(140), heightAt(60)];
  assert.ok(far > 0.07 && near > 1.4 * far, `${far} and ${near}`);
  heightAt(5);
  assert.equal(view.zoom, 1.3, 'no long lens with the train alongside');
});

test('in a tunnel Trackside looks down the track while the train is still round the bend', () => {
  const R = 300;
  const points = [];
  for (let s = 0; s <= 1200; s += 2) points.push([s, R * Math.sin(s / R), R * (1 - Math.cos(s / R)), 0]);
  const track = createTrack({ points, stations: [platform('A', 106), platform('B', 1094)] });
  const spots = [{ s: 800, from: 800, at: [0, 2.2, 2.4], platform: false }];
  const trackPoints = createTrackPoints(track);
  const offAxis = (openness, front) => { // degrees between the view and the track where the camera stands
    const view = createTracksideView(trackPoints, spots, { openness: () => openness });
    const camera = new Object3D();
    view.place({ s: front });
    view.start();
    view.pose(camera, { s: front });
    trackPoints.frameAt(800, new Vector3());
    const back = trackPoints.tangent.clone().negate();
    return { angle: (camera.getWorldDirection(new Vector3()).negate().angleTo(back) * 180) / Math.PI, zoom: view.zoom };
  };
  // An Object3D looks along +Z where a camera looks along -Z, so both are measured the same way round.
  const turned = ({ angle }) => Math.min(angle, 180 - angle);
  assert.ok(turned(offAxis(1, 450)) > 25, 'in the open it looks straight at the train');
  assert.ok(turned(offAxis(0, 450)) < 12, 'in the tunnel it looks along the bore');
  assert.ok(offAxis(0, 450).zoom < offAxis(1, 450).zoom, 'and the lens is set for what it sees');
  assert.equal(offAxis(0, 770).zoom, offAxis(1, 770).zoom, 'a train in sight is watched as ever');
  const straight = line({});
  const platformSpot = [{ s: 900, from: 900, at: [12, 3.2, 2.75], platform: true }];
  const [hall, open] = [0, 1].map((openness) => {
    const view = createTracksideView(createTrackPoints(straight.track), platformSpot, { openness: () => openness });
    view.place({ s: 600 });
    view.start();
    view.pose(new Object3D(), { s: 600 });
    return view.zoom;
  });
  assert.equal(hall, open, 'from a platform on straight track the whole tunnel is in sight');
});

test('chosen in a tunnel with the train round the bend from the next spot, Trackside takes a nearer place that sees it', () => {
  const R = 300;
  const points = [];
  for (let s = 0; s <= 1200; s += 2) points.push([s, R * Math.sin(s / R), R * (1 - Math.cos(s / R)), 0]);
  const track = createTrack({ points, stations: [platform('A', 106), platform('B', 1094)] });
  const at = (s, sees) => ({ s, from: s, at: [0, 2.2, 2.4], platform: false, sees });
  const spots = [at(800), at(1000)];
  const nearer = [at(540, 100), at(580, 100), at(640, 100)];
  const trackPoints = createTrackPoints(track);
  const standsAt = (...fronts) => { // where the camera is as the train's front comes to each of these, from the choice of the view on
    const view = createTracksideView(trackPoints, spots, { openness: () => 0 }, undefined, [], nearer);
    view.place({ s: fronts[0] });
    view.start();
    return fronts.map((s) => {
      view.place({ s });
      view.due()?.();
      return view.pose(new Object3D(), { s });
    });
  };
  assert.deepEqual(standsAt(500, 570, 630), [580, 580, 580], 'near enough to see it, and it stays while the train goes by');
  assert.deepEqual(standsAt(500, 705), [580, 800], 'then on to the next spot');
  assert.deepEqual(standsAt(740), [800], 'a spot that sees the train soon enough is taken as ever');
  assert.deepEqual(standsAt(200), [540], 'with none that sees it yet, the place it will be seen from first');
});

test('a train standing at a platform is watched from that platform', () => {
  const { track } = line({});
  const mark = track.stopPoint(track.stations[1]);
  const { seen, camera } = ridePast(mark, mark);
  assert.ok(seen[0].x > mark && seen[0].x < mark + 40);
  const ahead = camera.getWorldDirection(new Vector3()); // an Object3D looks along +Z, a camera along -Z
  assert.ok(Math.abs(ahead.x) > 0.8, 'it looks along the platform');
});

test('a passenger sits in the first car as it is drawn, and after a change of ends in the same car at the rear', () => {
  const car = (x, yaw) => {
    const saloon = new Object3D();
    saloon.position.set(x, 1, 0);
    saloon.setRotationFromEuler(new Euler(0, yaw, 0));
    return saloon;
  };
  const saloons = Array.from({ length: CAR.count + 3 }, (_, i) => car(-21 * i, i === CAR.count - 1 ? -Math.PI / 2 : Math.PI / 2)); // other trains' cars come after
  const view = createPassengerView();
  const camera = new Object3D();
  view.pose(camera, { s: 0, rig: saloons[0] });
  view.settle(camera, saloons);
  const inCar = (i) => saloons[i].worldToLocal(camera.position.clone());
  const seat = inCar(0);
  assert.ok(Math.abs(seat.x) < 1.6 && seat.z < 0 && seat.z > -21, `${seat.toArray()}`);
  view.turnRound();
  view.settle(camera, saloons);
  assert.ok(inCar(CAR.count - 1).distanceTo(seat) < 1e-6);
});

/** The passenger view's places in turn, in the car's frame, for the next platform on this side. */
function places(side, atRear = false) {
  const saloon = new Object3D();
  const view = createPassengerView(() => side);
  const camera = new Object3D();
  if (atRear) view.turnRound();
  view.start();
  const seen = [];
  for (;;) {
    view.pose(camera, { s: 0, rig: saloon });
    view.settle(camera, Array(CAR.count).fill(saloon));
    if (seen[0]?.eye.distanceTo(camera.position) < 1e-6) return seen;
    seen.push({ spot: view.spot, eye: camera.position.clone(), looks: camera.getWorldDirection(new Vector3()) });
    view.again();
  }
}
const FLOOR_M = 0.99;

for (const [train, file] of [['fotf', D_CAR], ['legacy', LEGACY_CAR], ['legacy_c', LEGACY_C_CAR]]) test(`every seat of the ${train} passenger view is one of the car model's, with the eye where a sitting adult's is`, { skip: !existsSync(file) }, (t) => {
  setTrain(train);
  t.after(() => setTrain('fotf'));
  const model = readGlb(file);
  const row = model.json.nodes.find((n) => n.name === 'saloon').extras.riders;
  const heads = Array.from({ length: row.length / 4 }, (_, i) => {
    const [x, floor, z, turn] = row.slice(4 * i, 4 * i + 4);
    return { turn, at: new Vector3(x + 0.25 * Math.sin(turn), floor + 1.2, z + 0.25 * Math.cos(turn)) };
  });
  const triangles = [];
  eachTriangle(model, (...corners) => triangles.push(corners.slice(0, 3)), { instanced: true });
  const nearest = (eye) => Math.min(...triangles.filter(([a]) => Math.abs(a[2] - eye.z) < 1).map(([a, b, c]) => {
    const on = new Triangle(new Vector3(...a), new Vector3(...b), new Vector3(...c)).closestPointToPoint(eye, new Vector3());
    return on.distanceTo(eye);
  }));
  for (const [side, atRear] of [['left', false], ['right', false], ['left', true], ['right', true]]) {
    const all = places(side, atRear);
    const standing = all.filter(({ eye }) => eye.y > FLOOR_M + 1.4);
    assert.equal(all.length, 6);
    assert.equal(all.at(-1), standing[0], 'standing comes last');
    assert.deepEqual(all.map(({ spot }) => spot), ['Next seat', 'Next seat', 'Next seat', 'Next seat', 'Stand up', 'Sit down']);
    assert.equal(standing.length, 1);
    assert.ok(Math.abs(standing[0].eye.y - FLOOR_M - 1.6) < 0.05);
    for (const { eye, looks } of all) {
      assert.ok(nearest(eye) > 0.2, `${side} ${eye.toArray().map((v) => v.toFixed(2))}: ${nearest(eye).toFixed(2)} m to something`);
      if (eye === standing[0].eye) continue;
      const seat = heads.find(({ at }) => at.distanceTo(eye) < 0.01);
      assert.ok(seat, `${eye.toArray()} is no seat`);
      assert.ok(looks.x * Math.sin(seat.turn) + looks.z * Math.cos(seat.turn) > 0.7, 'it looks the way the seat faces, turned a little');
    }
  }
});

test('the first seat is at a window on the side of the next platform and faces the way the train goes', () => {
  for (const [side, atRear] of [['left', false], ['right', false], ['left', true], ['right', true]]) {
    const [{ eye, looks }, other] = places(side, atRear);
    const ahead = atRear ? -1 : 1; // the last car is turned round
    const left = side === 'left' ? ahead : -ahead;
    assert.ok(eye.x * left > 1.1 && looks.x * left > 0.05 && looks.z * ahead > 0.95, `${side} ${atRear}: ${eye.toArray()} looks ${looks.toArray()}`);
    assert.ok(other.eye.x * left < -1.1 && other.looks.z * ahead > 0.6, 'the second one at the window across');
  }
});

test('a view that stands still turns with a drag and keeps its turn while the train goes by', () => {
  const set = stage(open(1400), [platform('Mid', 700)]);
  const { cameras } = set;
  cameras.show('trackside');
  set.frames(1, 640);
  const before = cameras.camera.quaternion.clone();
  cameras.look(200, 0);
  set.frames(1, 640);
  assert.ok(cameras.camera.quaternion.angleTo(before) > 0.2);
});

test('no long stretch is without a spot beside the track', () => {
  // Southbound the spots were once 1500 m apart in the bore, so the view looked at a place the game had not drawn yet
  // (MODELS.showAheadM). About 900 m is left at 19th Street, where the platform spot lies between, and once
  // before 19th Street southbound, where the spot between looks into a bank. The last spot in the open there stands before
  // the wall at the tunnel mouth, not behind it; in the bore after it nearPlaces.js and tunnelPlaces.js have places.
  const LONGER = { 22587: 955 };
  for (const { spots } of [PLACES.north, PLACES.south]) {
    const at = spots.map(([m]) => m).sort((p, q) => p - q);
    for (let i = 1; i < at.length; i++) assert.ok(at[i] - at[i - 1] <= (LONGER[at[i - 1]] ?? 910), `${at[i] - at[i - 1]} m from ${at[i - 1]}`);
  }
});

test('the measured table is whole: every row is used, and every number in it is a place to stand', () => {
  for (const { stops, spots } of [PLACES.north, PLACES.south]) {
    for (const [m, l, h] of spots) assert.ok(Number.isFinite(m) && Math.abs(l) >= 1.75 && h >= 1.6 && h < 8, `${m}`);
    for (const { hidden, spot, angle } of Object.values(stops)) {
      if (hidden) assert.ok(hidden[0] < hidden[1]);
      for (const [l, h] of [spot, angle?.slice(1)].filter(Boolean)) assert.ok(l > 1.6 && h > 2);
    }
  }
});
