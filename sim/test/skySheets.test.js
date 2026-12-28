import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { skySheetsFromBelow } from '../src/skySheets.js';

const RAIL = -4; // the rail's height in the world
const at = (overRail) => {
  const camera = new THREE.PerspectiveCamera();
  camera.position.y = RAIL + overRail;
  camera.updateMatrixWorld();
  return camera;
};
const sheet = (name) => {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(10, 10).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ name }));
  mesh.position.y = 17.8;
  const root = new THREE.Group().add(mesh);
  root.position.y = RAIL;
  skySheetsFromBelow(root);
  return (overRail) => {
    mesh.onBeforeRender(null, null, at(overRail));
    return mesh.geometry.drawRange.count > 0;
  };
};

test('the sheet of sky is drawn for the platform and the cab', () => {
  const drawn = sheet('stn_sb_sky');
  assert.ok(drawn(2.6));
  assert.ok(drawn(3.7));
});

test('it is not drawn from the street, nor from above the roof', () => {
  const drawn = sheet('stn_sb_sky');
  assert.ok(!drawn(10.2));
  assert.ok(!drawn(30));
});

test('it comes back when the camera goes down again', () => {
  const drawn = sheet('stn_sb_sky');
  drawn(30);
  assert.ok(drawn(2.6));
});

test('other station surfaces are left alone', () => {
  assert.ok(sheet('stn_sb_hall_roof')(30));
});
