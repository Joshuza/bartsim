// Boarders walked straight through the people standing in the car: from the doorway to the aisle in one straight
// line, whoever stood there, at Embarcadero at 17:30 in both fleets. Now each leg into the car ends short of the first
// rider in the way, and from there they stand, or walk on only to a place they reach without walking through anyone.
// Here the car's riders (riders.js) are stood in for by a packed car of the real choices (riderChoice.js): four riders
// round the pole in every doorway, as in the Fleet of the Future's places (assets/people/standing.json), and the aisle
// full. A boarder whose middle comes within PASS_TEST_M of a rider's walked through them.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { CAR } from '../src/config.js';
import { doorOffsets } from '../src/peoplePlacement.js';
import { STAND_CLEAR_M, clearIn, reachIn, standingPlace, takeInto } from '../src/riderChoice.js';
import { floorOf, onStraightTrack, routeOf } from './peopleStage.js';

const FPS = 20;
const [OPENS_S, SHUTS_S, END_S] = [20, 45, 60];
const NAME = 'Embarcadero';
const PASS_TEST_M = 0.3; // middle to middle, in plan: closer than this two bodies stand inside each other
const POLE = [[0.39, -0.29], [-0.26, -0.38], [-0.39, 0.29], [0.26, 0.38]]; // round a doorway's pole, FotF (standing.json)
const AISLE_EVERY_M = 0.75;

/** A car of riders standing on the world's floor (the stage's track runs along -z), in the shape riders.js keeps. */
function packedCar(doorsZ, middleX, [z0, z1]) {
  const at = (x, z) => ({ at: new THREE.Matrix4().makeTranslation(x, 0, z), kind: '', person: 0 });
  const riders = doorsZ.flatMap((z) => POLE.map(([dx, dz]) => at(middleX + dx, z + dz)));
  for (let z = z0, i = 0; z < z1; z += AISLE_EVERY_M, i++) {
    if (doorsZ.every((d) => Math.abs(d - z) > 1)) riders.push(at(middleX + (i % 2 ? 0.12 : -0.12), z));
  }
  return { riders, shown: riders.length, since: new Set() };
}

test('boarders walk round the riders standing in a packed car, never through them', async () => {
  const station = routeOf('north').stations.find((st) => st.name === NAME);
  const { scene, track, people } = await onStraightTrack(station, routeOf('north'), '17:30');
  const at = track.stations.indexOf(station) + 1;
  const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000); // high over the station: every boarder is in sight
  camera.position.set(0, 60, -station.s_center);
  camera.lookAt(0, 0, -station.s_center);
  camera.updateMatrixWorld();
  const stop = track.stopPoint(station);
  const doorsZ = doorOffsets(CAR.count).map((d) => -(stop - d));
  const middleX = -(floorOf(NAME).platform.track ?? 0); // the near track's middle line, the car's
  const car = packedCar(doorsZ, middleX, [Math.min(...doorsZ) - 3, Math.max(...doorsZ) + 3]);
  const inCar = (p) => Math.abs(p.x - middleX) < 1.3;
  const asked = { here: 0, walkOn: 0, crowded: 0, stopped: 0, full: 0, tookOn: 0 };
  people.handOverTo({
    standingFor(name, point, eye, held = []) {
      if (!inCar(point)) return null;
      const fits = (x, z) => held.every((h) => Math.hypot(h.x - x, h.z - z) >= STAND_CLEAR_M);
      const { to, crowded } = standingPlace(car, point.x, point.z, fits, () => true);
      if (crowded) asked.crowded++;
      if (to === 'here') { asked.here++; return { clip: 'idle', to, crowded }; }
      asked.walkOn++;
      const where = to.place === undefined ? new THREE.Vector3(point.x, point.y, to.z) : new THREE.Vector3().setFromMatrixPosition(car.riders[to.place].at).setY(point.y);
      return { clip: 'idle', to: where, crowded };
    },
    takeOn(obj, name, crowded) {
      const p = new THREE.Vector3().setFromMatrixPosition(obj.matrixWorld);
      if (!inCar(p) || (!crowded && !clearIn(car, p.x, p.z))) return false;
      takeInto(car, { at: new THREE.Matrix4().makeTranslation(p.x, 0, p.z), kind: '', person: 0 });
      asked.tookOn++;
      return true;
    },
    leaverAt: () => null,
    wayFor(from, to, held = []) {
      if (!inCar(to)) return null;
      const k = reachIn(car, from.x, from.z, to.x, to.z, held);
      if (k === 1) return null;
      const stopAt = from.clone().lerp(to, k);
      if (!inCar(stopAt)) { asked.full++; return { at: to.clone(), full: true }; }
      asked.stopped++;
      return { at: stopAt, full: false };
    },
  });
  const run = { clock: 0, target: at, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  const through = new Map(); // boarder: how close they came to a rider, when under PASS_TEST_M
  const boarders = new Set();
  for (let f = 0; f <= END_S * FPS; f++) {
    const t = f / FPS;
    const open = t >= OPENS_S && t < SHUTS_S;
    Object.assign(run, { clock: t, target: at, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
    run.train.s = stop - Math.max(0, OPENS_S - t) * 5;
    people.update(run, [], camera);
    for (const q of people.where()) {
      if (q.station !== NAME || q.state !== 'boarding') continue;
      const p = scene.getObjectById(q.id).position;
      if (!inCar(p)) continue;
      boarders.add(q.id);
      for (let r = 0; r < car.shown; r++) {
        const e = car.riders[r].at.elements;
        const d = Math.hypot(e[12] - p.x, e[14] - p.z);
        if (d < PASS_TEST_M && d < (through.get(q.id)?.d ?? Infinity)) through.set(q.id, { d: +d.toFixed(2), t: +t.toFixed(2) });
      }
    }
  }
  assert.ok(boarders.size > 10 && asked.tookOn > 10, `saw too little: ${boarders.size} boarders, ${JSON.stringify(asked)}`);
  assert.deepEqual([...through], [], `${through.size} of ${boarders.size} boarders walked through a rider; ${JSON.stringify(asked)}`);
});

/**
 * A car that is empty until a boarder is halfway through the doorway, where it turns full (wayFor), from `fullFrom` s
 * on, the doors shutting at `shuts` s. Whoever it turns full for must not walk back out past the platform's edge or
 * through shut doors.
 */
async function doorwayFills(fullFrom, shuts = SHUTS_S) {
  const station = routeOf('north').stations.find((st) => st.name === NAME);
  const { scene, track, people } = await onStraightTrack(station, routeOf('north'), '17:30');
  const at = track.stations.indexOf(station) + 1;
  const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
  camera.position.set(0, 60, -station.s_center);
  camera.lookAt(0, 0, -station.s_center);
  camera.updateMatrixWorld();
  const stop = track.stopPoint(station);
  const { platform } = floorOf(NAME);
  const middleX = -(platform.track ?? 0);
  const inCar = (p) => Math.abs(p.x - middleX) < 1.3;
  const pastEdge = (l) => platform.edge - l; // the near side; l is -x on the stage
  const empty = { riders: [], shown: 0, since: new Set() };
  let clock = 0;
  const fullFor = new Set();
  people.handOverTo({
    standingFor: (name, point) => (inCar(point) ? { clip: 'idle', to: 'here' } : null),
    takeOn(obj) {
      const p = new THREE.Vector3().setFromMatrixPosition(obj.matrixWorld);
      if (!inCar(p)) return false;
      takeInto(empty, { at: new THREE.Matrix4().makeTranslation(p.x, 0, p.z), kind: '', person: 0 });
      empty.shown = 0; // stays empty: only the doorway is full
      return true;
    },
    leaverAt: () => null,
    wayFor(from, to) {
      if (clock < fullFrom || inCar(from) || pastEdge(-from.x) < 0.2 || !inCar(to)) return null;
      const q = people.where().find((o) => scene.getObjectById(o.id)?.position === from);
      if (q) fullFor.add(q.id);
      const k = (Math.abs(from.x - middleX) - 1.25) / (Math.abs(from.x - middleX) - Math.abs(to.x - middleX));
      return { at: from.clone().lerp(to, Math.min(1, Math.max(0, k))), full: true };
    },
  });
  const run = { clock: 0, target: at, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  const out = [];
  let was = new Map();
  for (let f = 0; f <= END_S * FPS; f++) {
    const t = (clock = f / FPS);
    const open = t >= OPENS_S && t < shuts;
    Object.assign(run, { clock: t, target: at, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
    run.train.s = stop - Math.max(0, OPENS_S - t) * 5;
    people.update(run, [], camera);
    const now = new Map(people.where().filter((q) => q.station === NAME).map((q) => [q.id, q]));
    for (const [id, q] of now) {
      const before = was.get(id);
      if (!fullFor.has(id) || before?.state !== 'boarding' || q.state === 'boarding') continue;
      if (q.state === 'arriving' && (pastEdge(before.l) > 0 || t >= shuts)) out.push(`${id} back out at ${t.toFixed(2)} s, ${pastEdge(before.l).toFixed(2)} m past the edge`);
    }
    was = now;
  }
  return { out, full: fullFor.size };
}

test('one the doorway turns full for halfway through it, doors open, steps into the car and does not walk back out', async () => {
  const { out, full } = await doorwayFills(OPENS_S);
  assert.ok(full > 3, `the doorway turned full for only ${full}`);
  assert.deepEqual(out, []);
});

test('one the doorway turns full for after the doors shut does not walk back out through them', async () => {
  const { out, full } = await doorwayFills(OPENS_S + 6, OPENS_S + 6); // shut while they still stream in
  assert.ok(full > 0, 'nobody was in a doorway when the doors shut');
  assert.deepEqual(out, []);
});
