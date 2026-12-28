// The people past SFO's platforms (src/hallPeople.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { HALL_PEOPLE, MAKE_WITHIN_M, SHOW_WITHIN_M, createHallPeople } from '../src/hallPeople.js';
import { HALL, hallPoint } from '../src/sfoHall.js';

/** A hall whose people are plain objects, and what was asked for. */
function hall(enabled = () => true) {
  const scene = new THREE.Scene();
  const posed = [];
  const sitter = (name) => {
    const obj = new THREE.Object3D();
    return { obj, mixer: { setTime() {}, update: (dt) => posed.push([name, dt]) }, seconds: 5, moved() {} };
  };
  return { scene, posed, hall: createHallPeople(scene, sitter, enabled) };
}
const cameraAt = (s, toward) => {
  const camera = new THREE.PerspectiveCamera();
  camera.position.copy(hallPoint(s, 0));
  camera.lookAt(hallPoint(toward, 0));
  camera.updateMatrixWorld();
  return camera;
};

test('the hall lies where the track says', () => {
  // rows of s, east, north, up; the line starts at the buffers, just short of the hall, dead straight
  const { points } = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url)));
  const world = ([, east, north, up]) => new THREE.Vector3(east, up, -north);
  for (const row of [points[0], points[5]]) {
    const off = hallPoint(row[0], 0).sub(world(row));
    assert.ok(Math.hypot(off.x, off.z) < 0.05, `${off.x.toFixed(3)}, ${off.z.toFixed(3)} m off the track's middle`);
    assert.ok(Math.abs(off.y - 1.07) < 0.01, `the floor ${off.y.toFixed(3)} m over the rail`);
  }
});

test('left of the track is left of someone who looks along it', () => {
  const left = hallPoint(HALL.s0, 1).sub(hallPoint(HALL.s0, 0));
  const ahead = hallPoint(HALL.s0 + 1, 0).sub(hallPoint(HALL.s0, 0));
  assert.ok(new THREE.Vector3(0, 1, 0).cross(ahead).dot(left) > 0.99);
});

test('nobody is made until the camera is near, and then one a frame', () => {
  const { scene, hall: it } = hall();
  it.update(cameraAt(-15664 + MAKE_WITHIN_M + 5, -15664), 0);
  assert.equal(scene.children.length, 0);
  for (let frame = 1; frame <= 3; frame++) {
    it.update(cameraAt(-15640, -15664), frame / 60);
    assert.equal(scene.children.length, frame);
  }
  for (let frame = 4; frame < 30; frame++) it.update(cameraAt(-15640, -15664), frame / 60);
  assert.equal(scene.children.length, HALL_PEOPLE.length);
});

test('far off, switched off or behind the camera they cost nothing', () => {
  let on = true;
  const { posed, hall: it } = hall(() => on);
  for (let frame = 0; frame < 30; frame++) it.update(cameraAt(-15640, -15664), frame / 60);
  assert.ok(posed.length > 0 && it.people.every((one) => one.obj.visible));
  posed.length = 0;
  it.update(cameraAt(-15640, -15500), 2);
  assert.equal(posed.length, 0, 'looking the other way');
  it.update(cameraAt(-15664 + SHOW_WITHIN_M + 5, -15664), 3);
  assert.ok(it.people.every((one) => !one.obj.visible), 'too far to see');
  on = false;
  it.update(cameraAt(-15640, -15664), 4);
  assert.ok(it.people.every((one) => !one.obj.visible), 'people switched off');
  assert.equal(posed.length, 0);
});

test('nobody stands in the way of the open doors', () => {
  // build_station_sfo_concourse.py OPEN_BAYS, BAY_WIDE and DOORS: two bays, 2.5 m each side of the middle and 4.1 m wide
  for (const { name, s, l } of HALL_PEOPLE) {
    assert.ok(Math.abs(s + 15671.5) > 4 || Math.abs(Math.abs(l) - 2.5) > 2.05 + 0.5, name);
  }
});

test('no rider stands idle in the fare gates or their way in and out', () => {
  // sfo_gates.py GATES_S and BANKS: the lanes run through the line at s -15660, 2.1 to 7.9 m each side of the middle
  for (const { name, s, l } of HALL_PEOPLE) {
    assert.ok(Math.abs(s + 15660) > 3 || Math.abs(l) < 2.1 || Math.abs(l) > 7.9, name);
  }
});
