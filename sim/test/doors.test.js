// The train's doors (src/doors.js): which side opens, when the player's doors are open, and
// that the open and close clips move a leaf out and back.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { STOP } from '../src/config.js';
import { carSide, createCarDoors, doorsWanted, platformSideAt, platformSides, setSaloonReach } from '../src/doors.js';

test('at a reversal the platform is on the other side once the train has turned round', () => {
  const sfo = { platform_side: 'left', reverse: { fold_s: 100 } }; // one island, met going into the stub
  assert.equal(platformSideAt(sfo, 90), 'left'); // standing at the stop, still facing the bumper
  assert.equal(platformSideAt(sfo, 250), 'right'); // turned round: the same island, now on the right
  assert.equal(platformSideAt({ platform_side: 'both', reverse: { fold_s: 100 } }, 250), 'both');
  assert.equal(platformSideAt({ platform_side: 'right' }, 250), 'right'); // no reversal, nothing flips
  assert.equal(platformSideAt(undefined, 0), undefined);
});

test('a turned car opens the side opposite to a forward car', () => {
  assert.equal(carSide('left', false), 'left');
  assert.equal(carSide('left', true), 'right');
  assert.equal(carSide('right', false), 'right');
  assert.equal(carSide('right', true), 'left');
  assert.equal(carSide('both', false), 'both'); // SFO, an island each side of the track
  assert.equal(carSide('both', true), 'both');
});

test('the leaves stay open through the closing announcement and shut with the chime', () => {
  assert.equal(doorsWanted({ phase: 'running', doors: 'closed' }), false);
  assert.equal(doorsWanted({ phase: 'running', doors: 'opening' }), false); // asked for, but the train has only just stopped
  assert.equal(doorsWanted({ phase: 'dwell', doors: 'opening' }), true);
  assert.equal(doorsWanted({ phase: 'dwell', doors: 'open' }), true);
  assert.equal(doorsWanted({ phase: 'dwell', doors: 'closing' }), true);
  assert.equal(doorsWanted({ phase: 'doors_closing', doors: 'closing' }), false);
  assert.equal(doorsWanted({ phase: 'dwell' }), true); // a run without run.doors
});

test('the leaves open at the last stop of a trip, and stay shut when the train ran through it', () => {
  assert.equal(doorsWanted({ phase: 'finished', doors: 'open' }), true);
  assert.equal(doorsWanted({ phase: 'finished', doors: 'closed' }), false);
});

test('open and close clips move a leaf out and back, and a jump lands at the end', () => {
  const car = new THREE.Object3D();
  const leaf = new THREE.Object3D();
  leaf.name = 'door_left_1a';
  car.add(leaf);
  const track = (values) => new THREE.VectorKeyframeTrack('door_left_1a.position', [0, 3], values);
  const clips = [
    new THREE.AnimationClip('door_open_left', 3, [track([0, 0, 0, 0.04, 0, 0.8])]),
    new THREE.AnimationClip('door_close_left', 3, [track([0.04, 0, 0.8, 0, 0, 0])]),
  ];
  const doors = createCarDoors(car, clips);
  const camera = new THREE.Vector3();
  doors.set(true, 'left');
  doors.update(STOP.lampLeadS, camera);
  assert.ok(leaf.position.length() < 1e-6, 'the lamps come first, the leaves still shut');
  doors.update(STOP.leavesOpenS / 2, camera);
  assert.ok(Math.abs(leaf.position.z - 0.4) < 1e-6, 'halfway open');
  doors.update(STOP.leavesOpenS / 2, camera);
  assert.ok(Math.abs(leaf.position.z - 0.8) < 1e-6, 'open');
  doors.set(false, 'left');
  doors.update(STOP.doorsShutS, camera);
  assert.ok(leaf.position.length() < 1e-6, 'shut');
  doors.set(true, 'left', true);
  assert.ok(Math.abs(leaf.position.z - 0.8) < 1e-6, 'a jump lands open');
  doors.set(false, 'right'); // shutting the other side: the open left leaves go straight to rest
  assert.ok(leaf.position.length() < 1e-6, 'back at rest');
});

test('the leaves move in the measured times even when the clip holds still at its ends', () => {
  // As in fotf_d_car.glb: the open clip moves the leaf from 0.33 to 2.75 s of its 3 s, the close clip from 0.25 to 2.29 s.
  const car = new THREE.Object3D();
  const leaf = new THREE.Object3D();
  leaf.name = 'door_left_1a';
  car.add(leaf);
  const slide = (from, to, t0, t1) => [new THREE.NumberKeyframeTrack('door_left_1a.position[z]', [0, t0, t1, 3], [from, from, to, to])];
  const clips = [
    new THREE.AnimationClip('door_open_left', 3, slide(0, 0.8, 0.33, 2.75)),
    new THREE.AnimationClip('door_close_left', 3, slide(0.8, 0, 0.25, 2.29)),
  ];
  const doors = createCarDoors(car, clips);
  const camera = new THREE.Vector3();
  const near = (value, wanted, what) => assert.ok(Math.abs(value - wanted) < 1e-3, `${what}: ${value} against ${wanted}`);
  doors.set(true, 'left');
  doors.update(STOP.lampLeadS + 0.1, camera);
  near(leaf.position.z, (0.8 * 0.1) / STOP.leavesOpenS, 'the leaves start as the lamps lead ends');
  doors.update(STOP.leavesOpenS - 0.1, camera);
  near(leaf.position.z, 0.8, 'fully open STOP.leavesOpenS later');
  doors.set(false, 'left');
  doors.update(STOP.doorsShutS / 2, camera);
  near(leaf.position.z, 0.4, 'halfway shut halfway through');
  doors.update(STOP.doorsShutS / 2 - 0.05, camera);
  assert.ok(leaf.position.z > 0.005, 'not shut before STOP.doorsShutS');
  doors.update(0.05, camera);
  near(leaf.position.z, 0, 'the leaves meet STOP.doorsShutS after the chime');
});

test("a side's door lamps light while its doors are not shut, on this car copy only", () => {
  const unlit = new THREE.MeshStandardMaterial({ name: 'fotf_door_lamp_left' });
  const lamp = () => {
    const group = new THREE.Group();
    group.name = 'door_lamps_left';
    group.add(new THREE.Mesh(new THREE.BufferGeometry(), unlit));
    return group;
  };
  const car = new THREE.Object3D();
  const other = new THREE.Object3D(); // a copy sharing the same material
  car.add(lamp());
  other.add(lamp());
  const mesh = (root) => root.getObjectByName('door_lamps_left').children[0];
  const clips = ['door_open_left', 'door_close_left', 'door_open_right'].map((n) => new THREE.AnimationClip(n, 3, []));
  const doors = createCarDoors(car, clips);
  createCarDoors(other, clips);
  doors.set(true, 'left');
  assert.ok(mesh(car).material.emissiveIntensity > 0 && mesh(car).material.emissive.getHex() !== 0, 'lit while open');
  assert.equal(mesh(other).material, unlit, 'the other copy stays unlit');
  assert.equal(unlit.emissive.getHex(), 0, 'the shared material is untouched');
  doors.set(false, 'left');
  assert.notEqual(mesh(car).material, unlit, 'still lit while the leaves close');
  doors.update(STOP.doorsShutS - 0.1, new THREE.Vector3());
  assert.notEqual(mesh(car).material, unlit, 'lit until the leaves meet');
  doors.update(0.2, new THREE.Vector3());
  assert.equal(mesh(car).material, unlit, 'out once the leaves have met');
  doors.set(true, 'left', true);
  doors.set(false, 'left');
  doors.set(false, 'left', true); // back in view part way through the close
  assert.equal(mesh(car).material, unlit, 'a car back in view mid-close shows its doors shut, lamps out');
  doors.set(true, 'left', true);
  doors.set(true, 'right'); // opening the other side shuts this one
  assert.equal(mesh(car).material, unlit);
});

test('between two platforms the leaves of both sides open and shut together (SFO)', () => {
  const car = new THREE.Object3D();
  const leaves = ['left', 'right'].map((side) => {
    const leaf = new THREE.Object3D();
    leaf.name = `door_${side}_1a`;
    car.add(leaf);
    return leaf;
  });
  const slide = (side, from, to) => [new THREE.NumberKeyframeTrack(`door_${side}_1a.position[z]`, [0, 3], [from, to])];
  const clips = ['left', 'right'].flatMap((side) => [
    new THREE.AnimationClip(`door_open_${side}`, 3, slide(side, 0, 0.8)),
    new THREE.AnimationClip(`door_close_${side}`, 3, slide(side, 0.8, 0)),
  ]);
  const doors = createCarDoors(car, clips);
  const at = () => leaves.map((leaf) => Number(leaf.position.z.toFixed(3)));
  const camera = new THREE.Vector3();
  doors.set(true, 'both');
  doors.update(STOP.lampLeadS + STOP.leavesOpenS / 2, camera);
  assert.deepEqual(at(), [0.4, 0.4]);
  doors.update(2, camera);
  assert.deepEqual(at(), [0.8, 0.8]);
  assert.equal(car.userData.doorsAtRest, false);
  doors.set(false, 'both');
  doors.update(STOP.doorsShutS / 2, camera);
  assert.deepEqual(at(), [0.4, 0.4]);
  doors.update(2, camera);
  assert.deepEqual(at(), [0, 0]);
  assert.equal(car.userData.doorsAtRest, true);
  doors.set(true, 'both', true);
  assert.deepEqual(at(), [0.8, 0.8], 'a jump lands open');
  doors.set(true, 'right');
  assert.deepEqual(at(), [0, 0.8], 'the side with no platform any more goes to rest');
});

test('on High a saloon 200 m off is drawn, on the lower levels only within 60 m', () => {
  const car = new THREE.Object3D();
  const saloon = new THREE.Object3D();
  saloon.name = 'saloon';
  car.add(saloon);
  car.position.set(0, 0, 200);
  car.updateMatrixWorld();
  const doors = createCarDoors(car, []);
  const camera = new THREE.Vector3();
  try {
    setSaloonReach('high');
    doors.update(0, camera);
    assert.equal(saloon.visible, true);
    setSaloonReach('performance');
    doors.update(0, camera);
    assert.equal(saloon.visible, false);
    car.position.set(0, 0, 50);
    car.updateMatrixWorld();
    doors.update(0, camera);
    assert.equal(saloon.visible, true);
  } finally {
    setSaloonReach('balanced');
  }
});

test('a train that turns round at SFO keeps its doors open: the platform changes hands at the same station only then', () => {
  const sides = platformSides({ stations: [{ platform_side: 'left', reverse: { fold_s: 100 } }, { platform_side: 'right' }] });
  const at = (target, s) => sides({ target, train: { s } });
  assert.deepEqual(at(1, 90), { platform: 'left', turned: false });
  assert.deepEqual(at(1, 110), { platform: 'right', turned: true });
  assert.deepEqual(at(1, 110), { platform: 'right', turned: false });
  assert.deepEqual(at(2, 500), { platform: 'right', turned: false });
  assert.deepEqual(platformSides({ stations: [{ platform_side: 'left' }] })({ target: 1, train: { s: 0 } }), { platform: 'left', turned: false });
});
