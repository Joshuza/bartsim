// Every model file holds the numbers it says it holds. A tree file with 8 normals written for 12 corners stopped
// the whole model from loading. Run this after every install of a .glb; it reads only the head of each file:
//   cd sim && node --test test-models/glbFits.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { closeSync, fstatSync, openSync, readdirSync, readSync } from 'node:fs';

const ASSETS = new URL('../../assets/', import.meta.url).pathname;
const BYTES = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
const NUMBERS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16 };
const PACKED = 'EXT_meshopt_compression';

/** The description at the head of a .glb, and how many bytes of data follow it. */
function readHead(path) {
  const file = openSync(path, 'r');
  try {
    const start = Buffer.alloc(20);
    readSync(file, start, 0, 20, 0);
    const text = Buffer.alloc(start.readUInt32LE(12));
    readSync(file, text, 0, text.length, 20);
    return { gltf: JSON.parse(text), data: Math.max(0, fstatSync(file).size - 28 - text.length) };
  } finally { closeSync(file); }
}

/** What is wrong with a model, in words. A packed view (.web.glb) gives its unpacked length, so it is checked the same way. */
function faults({ accessors = [], bufferViews = [], meshes = [] }, data) {
  const found = [];
  accessors.forEach((a, i) => {
    if (a.bufferView === undefined) return;
    const view = bufferViews[a.bufferView];
    const each = BYTES[a.componentType] * NUMBERS[a.type];
    const end = (a.byteOffset ?? 0) + (view.byteStride ?? each) * (a.count - 1) + each;
    if (end > view.byteLength) found.push(`accessor ${i} needs ${end} bytes, its view has ${view.byteLength}`);
  });
  bufferViews.forEach((view, i) => {
    const packed = view.extensions?.[PACKED];
    const { byteOffset = 0, byteLength } = packed ?? view;
    if (byteOffset + byteLength > data) found.push(`view ${i} ends at ${byteOffset + byteLength}, the file has ${data} bytes of data`);
    if (packed && packed.count * packed.byteStride > view.byteLength) found.push(`view ${i} unpacks to more than its length`);
  });
  for (const { name, primitives } of meshes) for (const { attributes } of primitives) {
    const counts = new Set(Object.values(attributes).map((i) => accessors[i].count));
    if (counts.size > 1) found.push(`${name}: corners and their normals, colours or uvs differ in number (${[...counts].join(', ')})`);
  }
  return found;
}

test('the check finds normals written for too few corners, and a file cut short', () => {
  const corners = { componentType: 5126, type: 'VEC3', count: 12 };
  const model = (normals) => ({
    accessors: [{ ...corners, bufferView: 0 }, { ...corners, bufferView: 1 }],
    bufferViews: [{ byteLength: 144 }, { byteOffset: 144, byteLength: normals * 12 }],
  });
  assert.deepEqual(faults(model(12), 288), []);
  assert.equal(faults(model(8), 240).length, 1);
  assert.equal(faults(model(12), 200).length, 1);
});

test('every model file, raw and web copy, holds all the numbers it says it holds', () => {
  const files = readdirSync(ASSETS, { recursive: true }).filter((name) => name.endsWith('.glb'));
  assert.ok(files.length > 1000, `only ${files.length} models found`);
  const bad = files.flatMap((name) => {
    try {
      const { gltf, data } = readHead(ASSETS + name);
      const found = faults(gltf, data);
      return found.length ? [`${name}: ${found[0]}`] : [];
    } catch (error) { return error.code === 'ENOENT' ? [] : [`${name}: ${error.message}`]; } // gone since the list was made
  });
  assert.deepEqual(bad, []);
});
