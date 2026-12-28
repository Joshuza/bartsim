// Doors opened again at a stop, and people or a camera that lose their position: the real src/people.js
// runs a stop at Embarcadero. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { STOP } from '../src/config.js';
import { onward } from '../src/peopleFlow.js';
import { floorOf, isOverTrack, onStraightTrack, redStation } from './peopleStage.js';

const FPS = 30;

/** Embarcadero at 17:30 with the player's train standing at its stop, doors as given. */
async function stop(doors) {
  const station = redStation('Embarcadero');
  const { scene, track, people } = await onStraightTrack(station);
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: track.stopPoint(station), v: 0 }, phase: 'dwell', doors };
  let frame = 0;
  /** Run the people for some seconds; each(person) sees everyone every frame. */
  const play = (seconds, each = () => {}) => {
    for (const end = frame + seconds * FPS; frame < end; frame++) {
      run.clock = frame / FPS;
      people.update(run, [], camera);
      for (const p of people.where()) each(p);
    }
  };
  return { scene, people, run, camera, play };
}

// A hidden tab gets no frames while the ride goes on, and a slow one lets the people fall behind the clock: the next they
// know, the train they were getting on or off has gone.
test('nobody is left standing or walking over the track when their train has gone between two frames', async () => {
  const { platform } = floorOf('Embarcadero');
  let aboard = 0;
  for (const seconds of [6, 9, 12]) {
    const { run, people, camera, play } = await stop('open');
    const over = () => people.where().filter((p) => Math.abs(p.u - platform.top) < 0.05 && isOverTrack(platform, p.l));
    play(seconds);
    aboard += over().length;
    Object.assign(run, { phase: 'running', doors: 'closed' });
    Object.assign(run.train, { s: run.train.s + 120, v: 15 });
    for (let i = 0; i < 3 * FPS; i++) {
      run.clock = seconds + 40 + i / FPS;
      people.update(run, [], camera);
      assert.deepEqual(over().map((p) => p.state), [], `${seconds} s after the doors opened, frame ${i} after the train had gone`);
    }
  }
  assert.ok(aboard > 3, `only ${aboard} were in the doorways as the train left: too few to tell`);
});

test('nor when it was a train on the other track', async () => {
  const { platform } = floorOf('Embarcadero');
  const { run, people, camera } = await stop('closed');
  const front = redStation('Embarcadero').s_platform_start + 2;
  const far = { id: 'far1', stationName: 'Embarcadero', standing: true, stoodS: STOP.doorWaitS + 1, standLeftS: 60, cars: 10, sMainFront: front };
  const over = () => people.where().filter((p) => Math.abs(p.u - platform.top) < 0.05 && isOverTrack(platform, p.l)).length;
  for (let i = 0; i < 9 * FPS; i++) {
    run.clock = i / FPS;
    people.update(run, [far], camera);
  }
  assert.ok(over() > 0, 'somebody was in its doorways');
  run.clock += 40;
  people.update(run, [], camera);
  assert.equal(over(), 0, 'the train has gone, and they with it');
});

test('doors closed in Manual and opened again at the same stop take riders again, and nobody gets off twice', async () => {
  const { run, play } = await stop('open');
  const alighted = new Set();
  play(25, (p) => p.state === 'alighting' && alighted.add(p.id));
  assert.ok(alighted.size > 0, 'people got off at the first opening');
  run.doors = 'closed'; // shut, the train still standing at the stop
  play(3);
  run.doors = 'open';
  const boarded = new Set(), alightedAgain = new Set();
  play(20, (p) => {
    if (p.state === 'boarding') boarded.add(p.id);
    if (p.state === 'alighting' && !alighted.has(p.id)) alightedAgain.add(p.id);
  });
  assert.ok(boarded.size > 3, `${boarded.size} got on after the doors opened again`);
  assert.equal(alightedAgain.size, 0, 'the second opening brought nobody new off the train');
});

test('one person whose position is no longer a number is taken off the platform, and the rest go on', async () => {
  const { scene, people, play } = await stop('closed');
  play(4);
  const waiting = people.where().filter((p) => p.state === 'waiting');
  assert.ok(waiting.length > 2, 'people wait for the train');
  scene.getObjectById(waiting[0].id).position.x = NaN;
  const said = [];
  const error = console.error;
  console.error = (...args) => said.push(args);
  try {
    play(1);
  } finally {
    console.error = error;
  }
  const ids = new Set(people.where().map((p) => p.id));
  assert.ok(!ids.has(waiting[0].id), 'the one gone wrong is off the platform');
  assert.ok(waiting.slice(1).every((p) => ids.has(p.id)), 'everyone else is still there');
  assert.equal(said.length, 1, 'it is said once');
});

test('a camera at no number stops nobody and takes nobody away', async () => {
  const { people, camera, play } = await stop('closed');
  play(4);
  const before = people.where().length;
  camera.position.set(NaN, 0, 0);
  camera.updateMatrixWorld();
  const error = console.error;
  console.error = () => {};
  try {
    play(1);
  } finally {
    console.error = error;
  }
  assert.ok(people.where().length >= before, 'nobody was taken away');
});

test('a stair end straight above the point before it has no onward way, and nothing that is not a number', () => {
  assert.deepEqual(onward({ s: 1, l: 2, u: 0 }, { s: 1, l: 2, u: 1, mode: 'climb' }), []);
  const way = onward({ s: 0, l: 2, u: 0 }, { s: 5, l: 2, u: 3, mode: 'climb' });
  assert.ok(way.length > 0 && way.every((p) => [p.s, p.l, p.u].every(Number.isFinite)));
});

test('people stop walking to a train on the far track once it has left', async () => {
  const station = redStation('Glen Park');
  const { track, people } = await onStraightTrack(station);
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: track.stopPoint(station), v: 0 }, phase: 'dwell', doors: 'closed' };
  // a southbound train standing at the platform with its doors open, as otherTrains.js describes it
  const far = { id: 'far1', stationName: station.name, standing: true, stoodS: STOP.doorWaitS + 1, standLeftS: 60, cars: 10, sMainFront: station.s_platform_start + 2 };
  let frame = 0;
  const play = (seconds, trains, each = () => {}) => {
    for (const end = frame + seconds * FPS; frame < end; frame++) {
      run.clock = frame / FPS;
      people.update(run, trains, camera); // a new list every frame, as otherTrains.js makes it
      for (const p of people.where()) each(p);
    }
  };
  const toTrain = (p) => p.side === 'far' && ['queueing', 'queued', 'boarding'].includes(p.state);
  play(4, []);
  let going = 0;
  play(12, [far], (p) => { going += toTrain(p); });
  assert.ok(going > 0, 'people on the far side go to the open train');
  play(2, []); // it has left
  let after = 0;
  play(90, [], (p) => { after += toTrain(p); });
  assert.equal(after, 0, 'nobody walks to the train that left');
});
