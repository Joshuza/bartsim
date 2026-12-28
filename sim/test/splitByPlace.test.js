// Big meshes are cut into parts by place, and between them the parts hold exactly what the mesh held.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { splitByPlace } from '../src/splitByPlace.js';
import { castsShadow } from '../src/sunShadows.js';

const limits = { triangles: 100, spreadM: 50 };
const inScene = (mesh) => {
  const root = new THREE.Group();
  mesh.name = 'ground';
  mesh.userData = { s0: 0, s1: 500 };
  mesh.position.set(3, 4, 5);
  root.add(mesh);
  return root;
};
/** Every triangle as a string of its world corners, sorted. */
function trianglesOf(root) {
  const all = [];
  const p = new THREE.Vector3();
  const at = new THREE.Matrix4();
  root.updateWorldMatrix(true, true);
  for (const mesh of root.children) {
    const { index, attributes } = mesh.geometry;
    for (let copy = 0; copy < (mesh.count ?? 1); copy++) {
      mesh.isInstancedMesh ? mesh.getMatrixAt(copy, at) : at.identity();
      for (let i = 0; i < index.count; i += 3) {
        all.push([0, 1, 2].map((k) => p.fromBufferAttribute(attributes.position, index.getX(i + k)).applyMatrix4(at).applyMatrix4(mesh.matrixWorld).toArray().map((v) => v.toFixed(2)).join()).join(' '));
      }
    }
  }
  return all.sort();
}

test('a long mesh becomes parts with the same triangles, each with bounds of its own', async () => {
  const root = inScene(new THREE.Mesh(new THREE.PlaneGeometry(1000, 100, 100, 10).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial()));
  const before = trianglesOf(root);
  await splitByPlace(root, Infinity, limits);
  assert.ok(root.children.length > 8);
  assert.deepEqual(trianglesOf(root), before);
  assert.equal(root.children.filter((part) => !part.userData.prepared).length, 1, 'one part is drawn ahead for them all');
  for (const part of root.children) {
    assert.ok(part.geometry.boundingSphere.radius < 100);
    assert.equal(part.name, 'ground');
    assert.deepEqual(part.matrixWorld.elements.slice(12, 15), [3, 4, 5]); // in its place without being updated
    assert.equal(part.userData.s1, 500); // models.js shows it by these
    const { index, attributes, boundingSphere } = part.geometry;
    for (const i of index.array) assert.ok(boundingSphere.center.distanceTo(new THREE.Vector3().fromBufferAttribute(attributes.position, i)) < boundingSphere.radius + 1e-3);
  }
  assert.equal(new Set(root.children.map((part) => part.geometry.attributes.position)).size, 1, 'the points are shared');
});

test('copies of a tree are shared out between parts', async () => {
  const wood = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial(), 400);
  for (let i = 0; i < 400; i++) wood.setMatrixAt(i, new THREE.Matrix4().makeTranslation(i * 10, 0, (i * 7) % 30));
  const root = inScene(wood);
  const before = trianglesOf(root);
  await splitByPlace(root, Infinity, limits);
  assert.ok(root.children.length > 20);
  assert.deepEqual(trianglesOf(root), before);
});

test('the parts cast the sun\'s shadow with the depth material of the mesh they were cut from', async () => {
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1000, 100, 100, 10).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: new THREE.Texture() }));
  const boxes = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial(), 400);
  for (let i = 0; i < 400; i++) boxes.setMatrixAt(i, new THREE.Matrix4().makeTranslation(i * 10, 0, 0));
  for (const mesh of [ground, boxes]) {
    castsShadow(mesh);
    const root = inScene(mesh);
    await splitByPlace(root, Infinity, limits);
    assert.ok(root.children.length > 8);
    for (const part of root.children) {
      assert.equal(part.castShadow, true);
      assert.ok(part.customDepthMaterial, 'without it three.js builds another shader, in the frame that first draws the part');
      assert.equal(part.customDepthMaterial, mesh.customDepthMaterial);
    }
  }
});

test('small, see-through and many-material meshes are left as they are', async () => {
  const plane = new THREE.PlaneGeometry(1000, 100, 100, 10);
  for (const mesh of [
    new THREE.Mesh(new THREE.PlaneGeometry(1000, 100), new THREE.MeshBasicMaterial()),
    new THREE.Mesh(plane, new THREE.MeshBasicMaterial({ transparent: true })),
    new THREE.Mesh(plane, [new THREE.MeshBasicMaterial()]),
  ]) {
    const root = inScene(mesh);
    await splitByPlace(root, Infinity, limits);
    assert.deepEqual(root.children, [mesh]);
  }
});

test('in a hidden tab, which draws no frames, the cutting still goes on', async () => {
  globalThis.document = { hidden: true };
  globalThis.requestAnimationFrame = () => assert.fail('a hidden tab never calls back');
  try {
    const root = inScene(new THREE.Mesh(new THREE.PlaneGeometry(1000, 100, 100, 10).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial()));
    await splitByPlace(root, 0, limits);
    assert.ok(root.children.length > 8);
  } finally {
    delete globalThis.document;
    delete globalThis.requestAnimationFrame;
  }
});

test('a big mesh is worked through in small steps, even one that stays whole, so frames are drawn meanwhile', async () => {
  const triangles = 180_000;
  const root = inScene(new THREE.Mesh(new THREE.PlaneGeometry(40, 40, 300, 300).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial()));
  let frames = 0;
  globalThis.requestAnimationFrame = (callback) => setImmediate(() => callback((frames += 1)));
  try {
    await splitByPlace(root, 0, { triangles: 100, spreadM: 50 }); // no time allowed in a frame: each look at the clock waits for the next one
  } finally {
    delete globalThis.requestAnimationFrame;
  }
  assert.equal(root.children.length, 1);
  const loops = 3; // its places, the list of its triangles and its extent each go through every triangle
  assert.ok(frames >= (loops * triangles) / 4096 - loops, `${frames} frames`);
});
