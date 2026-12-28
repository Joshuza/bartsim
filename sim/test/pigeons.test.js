// How the station pigeons move (src/pigeons.js), on a stand-in bird of one triangle.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { createPigeons, headBob } from '../src/pigeons.js';

function flockOfOne() {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0.1, 0, 0, 0, 0.1, 0], 3));
  for (const name of ['uv', 'uv1']) geometry.setAttribute(name, new THREE.Float32BufferAttribute([0, 1, 0, 1, 0, 1], 2));
  const root = new THREE.Group().add(new THREE.Mesh(geometry));
  const pigeons = createPigeons(root, { value: new THREE.Vector3(0, 1, 0) }, { fill: 0.2, overhead: 0.6 }, 1);
  pigeons.fill([{ kind: 'pigeon', matrix: new THREE.Matrix4(), walk: [0, 1, 0.6, 0.6] }]);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
  camera.position.set(0, 1.5, -4);
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  return { pigeons, camera };
}

const train = (speedMps) => ({ frontPosition: [3, 0, 40], rearPosition: [3, 0, -120], speedMps });

test('a walking pigeon holds its head still in space, then thrusts it ahead', () => {
  const step = 0.055;
  const inSpace = (f) => headBob(f) + f * step; // the body walks on under the head
  assert.ok(Math.abs(inSpace(0) - inSpace(0.6)) < 1e-9);
  assert.ok(Math.abs(headBob(0) - headBob(1)) < 1e-9, 'one bob per step, ending where it began');
});

test('a pigeon flutters off when a train runs past, and stays put by a train that stands', () => {
  const still = flockOfOne();
  still.pigeons.update(still.camera, new THREE.Vector3(), 1 / 60, train(0), null, null);
  assert.notEqual(still.pigeons.where()[0].state, 'flutter');
  const { pigeons, camera } = flockOfOne();
  pigeons.update(camera, new THREE.Vector3(), 1 / 60, train(12), null, null);
  assert.equal(pigeons.where()[0].state, 'flutter');
  for (let i = 0; i < 60; i++) pigeons.update(camera, new THREE.Vector3(), 1 / 60, train(12), null, null);
  assert.ok(Math.abs(pigeons.where()[0].at) > 0.5, 'it lands at the far end of its stretch');
});

test('the pigeons stand still while the run is paused, as the people do', async () => {
  const game = await (await import('node:fs/promises')).readFile(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.match(game, /stationDressing\.update\(cameras\.camera, advancedS \? frameS : 0, /);
});
