import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { GRADES, SHAPES, partsOf } from '../src/trafficPlacement.js';

globalThis.window ??= { location: { search: '' } }; // traffic.js reaches scene.js, which reads the page's address
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
const { createCopies, lookFrom } = await import('../src/traffic.js');

/** A stand-in for the road vehicles' model file: one small box for every part, grade and the shade. */
function fakeRoot() {
  const root = new THREE.Group();
  const add = (name) => root.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1)), { name }));
  for (const parts of SHAPES.map(partsOf)) for (const { model } of parts) for (const { name } of GRADES) add(`${model}_${name}`);
  add('shade');
  return root;
}

const camera = new THREE.PerspectiveCamera(); // at the origin, looking toward -z
camera.updateMatrixWorld();
const at = (z) => new THREE.Matrix4().makeTranslation(0, 0, z);
const far = (copies) => copies.group.getObjectByName(`${partsOf(SHAPES[0])[0].model}_far`);

test('far cars beyond the near shadow maps are drawn but left out of the maps', () => {
  const copies = createCopies(fakeRoot(), () => 150);
  lookFrom(camera);
  copies.clear();
  copies.add(0, 0, 400, at(-400), new THREE.Color(), 1, 0, 0, Infinity);
  copies.add(0, 0, 100, at(-100), new THREE.Color(), 1, 0, 0, Infinity);
  copies.show();
  const mesh = far(copies);
  assert.equal(mesh.count, 2);
  assert.equal(mesh.castShadow, true);
  mesh.onBeforeShadow();
  assert.equal(mesh.count, 1, 'the maps draw only the car within reach');
  assert.ok(Math.abs(mesh.instanceMatrix.array[14] + 100) < 1, 'and it stands first');
  mesh.onAfterShadow();
  assert.equal(mesh.count, 2);
});

test('with every far car beyond reach the far copies cast nothing', () => {
  const copies = createCopies(fakeRoot(), () => 150);
  lookFrom(camera);
  copies.clear();
  copies.add(0, 0, 400, at(-400), new THREE.Color(), 1, 0, 0, Infinity);
  copies.show();
  assert.equal(far(copies).count, 1);
  assert.equal(far(copies).castShadow, false);
});

test('a copy drawn into the maps before the first show draws none', () => {
  const mesh = far(createCopies(fakeRoot(), () => 150));
  mesh.onBeforeShadow();
  assert.equal(mesh.count, 0);
});
