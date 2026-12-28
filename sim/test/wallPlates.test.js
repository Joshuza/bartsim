// Tests for the name plates that take the light of the wall they hang on (src/wallPlates.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { lightPlatesAsWall } from '../src/wallPlates.js';

/** A wall in the plane x = 0 facing +x, 10 m along z and 4 m high, whose light map runs 0..1 along z and up y. */
function wall(lightMap) {
  const geometry = new THREE.PlaneGeometry(10, 4).rotateY(Math.PI / 2).translate(0, 2, 5);
  const p = geometry.attributes.position;
  geometry.setAttribute('uv1', new THREE.Float32BufferAttribute([...Array(p.count)].flatMap((_, i) => [p.getZ(i) / 10, p.getY(i) / 4]), 2));
  const material = new THREE.MeshStandardMaterial({ name: 'stn_plain_1.s00000_s00100', lightMap, lightMapIntensity: 7 });
  material.defines = { DECODE_LIGHT_MAP: '' };
  material.userData.baked_light = 2;
  return new THREE.Mesh(geometry, material);
}

/** A plate 1 m wide, 0.5 m high and 2 cm thick on that wall, its middle at z, y. */
function plate(z, y) {
  const geometry = new THREE.BoxGeometry(0.02, 0.5, 1).translate(0.01, y, z);
  geometry.deleteAttribute('uv');
  const material = new THREE.MeshStandardMaterial({ name: 'stn_name_plate', color: 0xcccccc, emissive: 0x3d3d3d });
  return new THREE.Mesh(geometry, material);
}

test('a plate takes its wall light map, read at one point just below the plate', async () => {
  const lightMap = new THREE.Texture();
  const root = new THREE.Group();
  const lit = new THREE.Group();
  const board = plate(3, 2);
  lit.add(wall(lightMap), board);
  root.add(lit);
  const before = board.material;

  assert.equal(await lightPlatesAsWall(root), 1);

  const m = board.material;
  assert.notEqual(m, before, 'plates of other walls share the material, so each plate mesh gets its own');
  assert.equal(m.lightMap, lightMap);
  assert.equal(m.lightMapIntensity, 7);
  assert.equal(m.userData.baked_light, 2);
  assert.ok('DECODE_LIGHT_MAP' in m.defines);
  assert.deepEqual(m.emissive.toArray(), [0, 0, 0], 'the glow that stood in for the missing light goes');
  assert.equal(m.name, 'stn_name_plate');
  const p = board.geometry.attributes.position, uv1 = board.geometry.attributes.uv1;
  for (let i = 0; i < p.count; i++) {
    assert.ok(Math.abs(uv1.getX(i) - 0.3) < 1e-4, `vertex ${i} reads under the plate's middle`);
    assert.ok(Math.abs(uv1.getY(i) - (1.75 - 0.15) / 4) < 1e-4, `vertex ${i} reads 15 cm under the plate`);
  }
});

test('a plate with no light-mapped wall behind it keeps its own light', async () => {
  const root = new THREE.Group();
  const board = plate(3, 2);
  const material = board.material;
  root.add(board);
  assert.equal(await lightPlatesAsWall(root), 0);
  assert.equal(board.material, material);
  assert.equal(board.geometry.attributes.uv1, undefined);
});

test('other materials are left alone', async () => {
  const root = new THREE.Group();
  const sign = plate(3, 2);
  sign.material.name = 'stn_name_sign';
  root.add(wall(new THREE.Texture()), sign);
  assert.equal(await lightPlatesAsWall(root), 0);
  assert.equal(sign.material.lightMap, null);
});

test('a station of many plates is worked through a piece at a time, with frames drawn between', async () => {
  const root = new THREE.Group();
  const boards = Array.from({ length: 4 }, () => {
    const piece = new THREE.Group();
    const board = plate(3, 2);
    root.add(piece.add(wall(new THREE.Texture()), board));
    return board;
  });
  const lit = () => boards.filter((board) => board.material.lightMap).length;
  const seen = []; // how many were lit at each frame it waited for
  globalThis.requestAnimationFrame = (draw) => { seen.push(lit()); setImmediate(draw); };
  try {
    assert.equal(await lightPlatesAsWall(root, 0), 4);
  } finally {
    delete globalThis.requestAnimationFrame;
  }
  for (const n of [1, 2, 3]) assert.ok(seen.includes(n), `no frame was drawn with ${n} of the 4 plates lit`);
});
