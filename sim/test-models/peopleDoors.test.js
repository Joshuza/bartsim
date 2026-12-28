// The way through the train's doors is clear: nobody waits in the path of a door or right beside the
// train, and people getting off walk round the others. The real src/people.js runs one stop of the train.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { CAR, TRAIN } from '../src/config.js';
import { DOOR_CLEAR_M } from '../src/peopleFlow.js';
import { isLineFree } from '../src/peopleFloor.js';
import { doorOffsets, inDoorPath } from '../src/peoplePlacement.js';
import { outsideStands } from '../src/views/places.js';
import { createRun } from '../src/run.js';
import { floorOf, onStraightTrack, peopleAt, redStation, routeOf } from './peopleStage.js';

const FROM_EDGE_M = 0.85; // the middle of somebody waiting is at least this far from the platform edge
const BODIES_MEET_M = 0.25; // two people whose middles are this close stand in each other

for (const name of ['Embarcadero', 'Montgomery Street', '24th Street / Mission', 'Downtown Berkeley']) {
  test(`${name}: the doors stay clear and nobody walks through anybody`, async () => {
    const { platform } = floorOf(name);
    const stop = redStation(name).s_center + (CAR.count * CAR.pitchM) / 2;
    const near = doorOffsets(CAR.count).map((d) => stop - d);
    const { people, frame } = await peopleAt(name);
    const boarded = new Set();
    let off = 0;
    for (let i = 0; i < 45 * 30; i++) {
      frame(i / 30);
      const everyone = people.where();
      const floor = Math.min(...everyone.filter((p) => p.state === 'waiting').map((p) => p.u));
      const there = everyone.filter((p) => p.side === 'near' && Math.abs(p.u - floor) < 0.1); // not those on the stairs
      for (const p of there) {
        const out = p.l - platform.edge;
        if (p.state === 'boarding') boarded.add(p.id);
        // a runner's head rises over the doorway's lintel, so the last steps in are walked
        if (p.state === 'boarding') assert.ok(!p.clip?.endsWith('_run'), `second ${i / 30}: somebody runs through a door`);
        if (p.state === 'waiting' || p.state === 'queued') assert.ok(out > FROM_EDGE_M, `second ${i / 30}: somebody waits ${out.toFixed(2)} m from the train`);
        // the doors open at second 20; whoever stood in the way has made way three seconds later
        if (p.state === 'waiting' && i > 23 * 30) assert.ok(!inDoorPath(platform, { near, far: [] }, p.s, p.l), `second ${i / 30}: somebody waits in front of a door`);
        if (p.state !== 'alighting' || out < 0 || out > 4) continue;
        off += 1;
        for (const o of there) {
          if (o === p || o.state === 'boarding') continue;
          assert.ok(Math.hypot(p.s - o.s, p.l - o.l) > BODIES_MEET_M, `second ${i / 30}: somebody getting off walks through one who is ${o.state}`);
        }
      }
    }
    assert.ok(off > 100 && boarded.size > 5, `the stop was too quiet to tell: ${off} frames of people getting off, ${boarded.size} boarded`);
  });
}

// Someone who comes onto the platform while a train stands there with its doors open decides at once, and if it is their
// train they go for its nearest door: in the menu film a rider walked on past the open doors to a waiting spot first.
test('nobody who arrives while the doors are open and then boards walks past an open door of that train first', async () => {
  let followed = 0;
  for (const name of ['Embarcadero', 'Montgomery Street', 'Powell Street', '24th Street / Mission']) {
    const stop = redStation(name).s_center + (CAR.count * CAR.pitchM) / 2;
    // the doors people use: not one beside where the Outside view stands (people.js underLens)
    const stands = outsideStands(name).flatMap(([inM, , frontOnly]) => (frontOnly ? [stop - inM] : [stop - inM, stop - TRAIN.lengthM + inM]));
    const doors = doorOffsets(CAR.count).map((d) => stop - d).filter((door) => stands.every((s) => Math.abs(s - door) >= 2.5));
    const { floor, edge } = floorOf(name).platform;
    const { people, frame } = await peopleAt(name);
    const walks = new Map(); // id: the places of someone who came onto the floor during the stop, until they board
    for (let i = 0; i < 45 * 30; i++) {
      const t = i / 30;
      frame(t);
      const everyone = people.where();
      const floor = Math.min(...everyone.filter((p) => p.state === 'waiting').map((p) => p.u));
      for (const p of everyone) {
        if (p.side !== 'near' || Math.abs(p.u - floor) > 0.1) continue;
        if (p.state === 'arriving' && t > 20.5 && !walks.has(p.id)) walks.set(p.id, { places: [], boards: false });
        const walk = walks.get(p.id);
        if (!walk || walk.boards) continue;
        if (p.state === 'boarding' || p.state === 'queued') walk.boards = true;
        else if (p.state === 'arriving' || p.state === 'queueing') walk.places.push({ s: p.s, l: p.l });
      }
    }
    for (const [id, { places, boards }] of walks) {
      if (!boards || places.length < 2) continue;
      followed += 1;
      // a door is passed where the walk crosses it in sight of it: not behind a wall or a stair (Montgomery)
      const inSight = (a, door) => isLineFree(floor, a, { s: door, l: edge + 1 });
      // and goes on past it: more than half its clear width out on one side of the middle, then more than that out on
      // the other. Within half the clear width a rider is still in front of the door, rounding the end of a bench, a
      // stair or a line beside it
      const passes = (door) => {
        let side = 0;
        for (const a of places) {
          const off = a.s - door;
          if (Math.abs(off) <= DOOR_CLEAR_M / 2) continue;
          if (side && Math.sign(off) !== side && inSight(a, door)) return true;
          side = Math.sign(off);
        }
        return false;
      };
      const passed = doors.filter(passes);
      assert.deepEqual(passed, [], `${name}: person ${id} walked past the open door at s ${passed[0]?.toFixed(1)} before boarding (from s ${places[0].s.toFixed(1)})`);
    }
  }
  assert.ok(followed >= 3, `only ${followed} riders arrived during a stop and boarded: too few to tell`);
});

// A trip starts at its platform with the doors open. The station wakes in that same frame and places its crowd
// over the next ones, after the doors have opened: those riders must still get on.
test('a trip that starts at a platform with the doors open: the riders waiting there get on', async () => {
  const station = redStation('Embarcadero');
  const { track, people } = await onStraightTrack(station);
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: track.stopPoint(station), v: 0 }, phase: 'dwell', doors: 'open' };
  const boarded = new Set();
  for (let i = 0; i < 25 * 30; i++) {
    run.clock = i / 30;
    people.update(run, [], camera);
    for (const p of people.where()) if (p.state === 'boarding') boarded.add(p.id);
  }
  assert.ok(boarded.size > 5, `${boarded.size} got on in 25 s`);
});

// A trip from SFO starts with the train already turned round (run.js turnRound), its doors past the fold, while the
// platform's people stand in the frame of the way in: there too the riders waiting get on.
test('a trip that starts at SFO, turned round with the doors open: the riders waiting there get on', async () => {
  const route = routeOf('north');
  const stations = route.stations.slice(route.stations.findIndex((st) => st.reverse));
  const run = createRun({ ...route, stations }, { operation: 'semi' });
  const { people } = await onStraightTrack(stations[0], { stations, stopPoint: route.stopPoint });
  const camera = new THREE.PerspectiveCamera();
  const boarded = new Set();
  for (let i = 0; i < 25 * 30; i++) {
    run.clock = i / 30;
    people.update(run, [], camera);
    for (const p of people.where()) if (p.state === 'boarding') boarded.add(p.id);
  }
  assert.ok(boarded.size > 5, `${boarded.size} got on in 25 s`);
});

test('passengers keep clear of where Trackside waits for a train that turned round at SFO: past its arriving rear', () => {
  const fromFront = TRAIN.lengthM + 20; // 20 m past the front it leaves with, which came in as its rear
  assert.ok(outsideStands('San Francisco International Airport').some(([inM, l, frontOnly]) => frontOnly && Math.abs(inM - fromFront) < 1e-9 && l === 2.3));
  const turning = outsideStands('Embarcadero').filter(([inM]) => inM > TRAIN.lengthM);
  assert.deepEqual(turning, [], 'no such spot where no train turns round');
});

test('nobody waits or lines up for a door where the Outside or Trackside view stands on a platform, and walkers go round it', async () => {
  assert.ok(outsideStands('Embarcadero').some(([inM, l, frontOnly]) => frontOnly && inM === -12 && l === 2.7), 'Trackside\'s spot past the front at Embarcadero');
  for (const name of ['Powell Street', 'Embarcadero', '24th Street / Mission', 'Montgomery Street', 'MacArthur']) {
    const station = redStation(name);
    const front = station.s_center + (CAR.count * CAR.pitchM) / 2; // the stage's stopPoint
    const stands = outsideStands(name).flatMap(([inM, l, frontOnly]) => (frontOnly ? [front - inM] : [front - inM, front - TRAIN.lengthM + inM]).map((s) => ({ s, l })));
    const { people, frame } = await peopleAt(name);
    let nearest = Infinity;
    let walker = Infinity;
    for (let i = 0; i < 60 * 70; i += 3) {
      frame(i / 60);
      for (const p of people.where()) for (const stand of stands) {
        const d = Math.hypot(p.s - stand.s, p.l - stand.l);
        if (p.state === 'waiting' || p.state === 'queued') nearest = Math.min(nearest, d); // a door's queue stood at the lens
        else if (p.state !== 'boarding') walker = Math.min(walker, d);
      }
    }
    assert.ok(nearest >= 1.2, `${name}: someone waits or stands in a door's queue ${nearest.toFixed(2)} m from the Outside view's stand`);
    assert.ok(walker >= 0.6, `${name}: someone walks ${walker.toFixed(2)} m from the Outside view's stand`);
  }
});

test('the people say whether somebody gets on or off, for the action line: at rush hour and at a quiet stop', async () => {
  for (const [name, time] of [['Embarcadero', '17:30'], ['El Cerrito Plaza', '23:00']]) {
    const { people, frame } = await peopleAt(name, 'south', time);
    for (let i = 0; i < 45 * 30; i++) {
      frame(i / 30);
      const going = people.where().some((p) => p.side === 'near' && ['queueing', 'queued', 'boarding'].includes(p.state));
      if (i < 19 * 30) assert.equal(people.boarding, false, `${name}, second ${i / 30}: before the doors open`);
      else if (going) assert.equal(people.boarding, true, `${name}, second ${i / 30}: somebody is on the way in`);
    }
    assert.equal(people.boarding, name === 'Embarcadero', `${name}: at the end of the stop`);
  }
});
