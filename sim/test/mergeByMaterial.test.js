// mergeByMaterial.js: a model's meshes of one material are drawn as one, and each frame only the pieces models.js shows.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BoxGeometry, BufferAttribute, Group, Mesh, MeshStandardMaterial, Vector3 } from 'three';
import { joinByMaterial, showJoined } from '../src/mergeByMaterial.js';

/** A box as glTF loads it: one list of triangles, without three.js's groups for its faces. */
const plainBox = () => {
  const g = new BoxGeometry();
  g.clearGroups();
  return g;
};

/** A model of `n` pieces along the line, 10 m each, with a brick box and a piece-only box in each. */
function model(n, brick = new MeshStandardMaterial({ name: 'brick' })) {
  const root = new Group();
  const pieces = [];
  for (let i = 0; i < n; i++) {
    const piece = new Group();
    Object.assign(piece.userData, { s0: i * 10, s1: i * 10 + 10 });
    piece.position.set(i * 10, 0, 0);
    const box = new Mesh(plainBox(), brick);
    box.position.set(1, 2, 3);
    piece.add(box, new Mesh(plainBox(), new MeshStandardMaterial({ name: `own ${i}` })));
    root.add(piece);
    pieces.push(piece);
  }
  return { root, pieces, brick };
}

const meshes = (root) => {
  const all = [];
  root.traverse((o) => o.isMesh && all.push(o));
  return all;
};

test('the meshes of one material in different pieces become one, the others stay', async () => {
  const { root, brick } = model(3);
  const joined = await joinByMaterial(root, new Set(), Infinity);
  assert.equal(joined.length, 1);
  assert.equal(meshes(root).length, 4); // three of their own and one of brick
  assert.equal(meshes(root).filter((m) => m.material === brick).length, 1);
});

test('the joined points stay where they were in the world', async () => {
  const { root, brick } = model(2);
  root.position.set(100, 5, -7);
  root.updateMatrixWorld(true);
  const before = [];
  for (const m of meshes(root).filter((o) => o.material === brick)) {
    const p = m.geometry.attributes.position;
    for (let k = 0; k < p.count; k++) before.push(new Vector3().fromBufferAttribute(p, k).applyMatrix4(m.matrixWorld));
  }
  await joinByMaterial(root, new Set(), Infinity);
  const one = meshes(root).find((o) => o.material === brick);
  const p = one.geometry.attributes.position;
  assert.equal(p.count, before.length);
  for (let k = 0; k < p.count; k++) assert.ok(new Vector3().fromBufferAttribute(p, k).applyMatrix4(one.matrixWorld).distanceTo(before[k]) < 1e-4);
});

test('each frame it draws only the pieces that are shown, a gap as a second stretch', async () => {
  const { root, pieces, brick } = model(3);
  const joined = await joinByMaterial(root, new Set(), Infinity);
  const box = 36; // corners of one box
  const stretches = () => meshes(root).filter((o) => o.material === brick && o.visible).map((o) => [o.geometry.drawRange.start, o.geometry.drawRange.count]);
  showJoined(joined);
  assert.deepEqual(stretches(), [[0, 3 * box]]);
  pieces[0].visible = false;
  showJoined(joined);
  assert.deepEqual(stretches(), [[box, 2 * box]]);
  pieces[0].visible = true;
  pieces[1].visible = false;
  showJoined(joined);
  assert.deepEqual(stretches(), [[0, box], [2 * box, box]]);
  for (const piece of pieces) piece.visible = false;
  showJoined(joined);
  assert.deepEqual(stretches(), []);
});

test('see-through meshes and kept meshes stay as they are', async () => {
  const glass = model(2, new MeshStandardMaterial({ transparent: true }));
  assert.equal((await joinByMaterial(glass.root, new Set(), Infinity)).length, 0);
  const kept = model(2);
  assert.equal((await joinByMaterial(kept.root, new Set(meshes(kept.root).filter((o) => o.material === kept.brick)), Infinity)).length, 0);
});

test('packed points in different frames are unpacked, joined, and stay where they were', async () => {
  const packed = model(2);
  for (const m of meshes(packed.root)) {
    const p = m.geometry.attributes.position;
    m.geometry.setAttribute('position', new BufferAttribute(Int16Array.from(p.array, (v) => Math.round(v * 32767)), 3, true));
  }
  packed.root.updateMatrixWorld(true);
  const before = [];
  for (const m of meshes(packed.root).filter((o) => o.material === packed.brick)) {
    const p = m.geometry.attributes.position;
    for (let k = 0; k < p.count; k++) before.push(new Vector3().fromBufferAttribute(p, k).applyMatrix4(m.matrixWorld));
  }
  assert.equal((await joinByMaterial(packed.root, new Set(), Infinity)).length, 1);
  const one = meshes(packed.root).find((o) => o.material === packed.brick);
  const p = one.geometry.attributes.position;
  assert.ok(p.array instanceof Float32Array);
  assert.equal(p.count, before.length);
  for (let k = 0; k < p.count; k++) assert.ok(new Vector3().fromBufferAttribute(p, k).applyMatrix4(one.matrixWorld).distanceTo(before[k]) < 1e-4);
});
