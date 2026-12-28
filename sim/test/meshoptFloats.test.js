// scripts/meshoptFloats.mjs puts the float texture coordinates and instance places that meshopt leaves alone on fine
// grids. A tiny model made here goes through gltf-transform's meshopt packing, as in the optimizer, then through
// packFloatViews, and is read back the way a loader reads it.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Document, Logger, NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshGPUInstancing } from '@gltf-transform/extensions';
import { meshopt } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
import { STEPS, packFloatViews, topExponent } from '../scripts/meshoptFloats.mjs';

const GLB_BIN = '@glb.bin'; // gltf-transform's name for a GLB's binary chunk
const VERTICES = 200;
const INSTANCES = 50;
const PICTURE = Uint8Array.from({ length: 64 }, (_, i) => i * 3); // stands in for a picture's bytes

/** A strip of ground with a tiling texture (coordinates up to 75) and 50 copies of it, packed as the optimizer packs. */
async function tinyModel(io) {
  const document = new Document().setLogger(new Logger(Logger.Verbosity.ERROR));
  const buffer = document.createBuffer();
  const floats = (length, value) => Float32Array.from({ length }, (_, i) => value(i));
  const accessor = (type, array) => document.createAccessor().setType(type).setArray(array).setBuffer(buffer);
  const position = accessor('VEC3', floats(VERTICES * 3, (i) => [Math.floor(i / 6) * 0.5, i % 2, Math.sin(i)][i % 3]));
  const uv = accessor('VEC2', floats(VERTICES * 2, (i) => (i % 2 ? (i % 4) * 0.875 : i * 0.3731)));
  const indices = accessor('SCALAR', Uint16Array.from({ length: (VERTICES - 2) * 3 }, (_, i) => Math.floor(i / 3) + (i % 3)));
  const prim = document.createPrimitive().setAttribute('POSITION', position).setAttribute('TEXCOORD_0', uv).setIndices(indices)
    .setMaterial(document.createMaterial().setBaseColorTexture(document.createTexture().setMimeType('image/png').setImage(PICTURE)));
  const turn = (i) => (i * 0.7) % Math.PI;
  const copies = document.createExtension(EXTMeshGPUInstancing).createInstancedMesh()
    .setAttribute('TRANSLATION', accessor('VEC3', floats(INSTANCES * 3, (i) => [1000 + i * 1.1, 2.5, -2000 + i * 2.37][i % 3])))
    .setAttribute('ROTATION', accessor('VEC4', floats(INSTANCES * 4, (i) => [0, Math.sin(turn(i >> 2) / 2), 0, Math.cos(turn(i >> 2) / 2)][i % 4])))
    .setAttribute('SCALE', accessor('VEC3', floats(INSTANCES * 3, (i) => 1 + (i % 7) * 0.013)));
  const node = document.createNode().setMesh(document.createMesh().addPrimitive(prim)).setExtension('EXT_mesh_gpu_instancing', copies);
  document.createScene().addChild(node);
  await document.transform(meshopt({ encoder: MeshoptEncoder, level: 'high', quantizePosition: 16, quantizeTexcoord: 16 }));
  return io.binaryToJSON(await io.writeBinary(document));
}

/** Every array the first primitive and the instanced node hold, by name, as read back. */
async function arraysOf(io, json, bin) {
  const root = (await io.readJSON({ json: structuredClone(json), resources: { [GLB_BIN]: bin } })).getRoot();
  const prim = root.listMeshes()[0].listPrimitives()[0];
  const copies = root.listNodes().find((node) => node.getMesh()).getExtension('EXT_mesh_gpu_instancing');
  const attributes = Object.fromEntries(['TRANSLATION', 'ROTATION', 'SCALE'].map((name) => [name, copies.getAttribute(name).getArray()]));
  return { POSITION: prim.getAttribute('POSITION').getArray(), TEXCOORD_0: prim.getAttribute('TEXCOORD_0').getArray(), indices: prim.getIndices().getArray(), ...attributes };
}

const largestDifference = (a, b) => a.reduce((most, v, i) => Math.max(most, Math.abs(v - b[i])), 0);

/** The bytes a view keeps in the binary chunk, meshopt-packed or not. */
function viewBytes({ json, bin }, index) {
  const holder = json.bufferViews[index].extensions?.EXT_meshopt_compression ?? json.bufferViews[index];
  return bin.subarray(holder.byteOffset ?? 0, (holder.byteOffset ?? 0) + holder.byteLength);
}

async function meshoptIO() {
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  return new NodeIO().setLogger(new Logger(Logger.Verbosity.ERROR)).registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
}

test('topExponent is the power of two just above the largest number', () => {
  assert.equal(topExponent(new Float32Array([0.75, -0.5])), 0);
  assert.equal(topExponent(new Float32Array([1, 3000])), 12);
  assert.equal(topExponent(new Float32Array([0, -0])), 0);
  assert.equal(topExponent(new Float32Array([1e-40])), 0, 'a denormal counts as under 1');
  assert.equal(topExponent(new Float32Array([1, Number.NaN])), null);
  assert.equal(topExponent(new Float32Array([Number.POSITIVE_INFINITY])), null);
});

test('float texture coordinates and instances land on their grids, and everything else stays as it was', async () => {
  const io = await meshoptIO();
  const { json, resources } = await tinyModel(io);
  const bin = resources[GLB_BIN];
  const packed = packFloatViews({ json, bin });

  assert.equal(packed.views, 4, 'the texture coordinates and the three instance attributes');
  assert.ok(packed.bin.length < bin.length, 'the binary chunk got smaller');
  assert.equal(packed.json.buffers[0].byteLength, packed.bin.length);
  for (const view of packed.json.bufferViews) {
    const holder = view.extensions?.EXT_meshopt_compression ?? view;
    assert.equal((holder.byteOffset ?? 0) % 4, 0, 'every view starts on four bytes');
    assert.ok((holder.byteOffset ?? 0) + holder.byteLength <= packed.bin.length, 'every view lies inside the chunk');
  }

  const before = await arraysOf(io, json, bin);
  const after = await arraysOf(io, packed.json, packed.bin);
  assert.deepEqual(after.POSITION, before.POSITION);
  assert.deepEqual(after.indices, before.indices);
  const kinds = { TEXCOORD_0: 'texcoord', TRANSLATION: 'translation', ROTATION: 'rotation', SCALE: 'scale' };
  for (const [name, kind] of Object.entries(kinds)) {
    assert.ok(before[name] instanceof Float32Array && after[name] instanceof Float32Array, `${name} is read as floats`);
    assert.ok(largestDifference(after[name], before[name]) <= 2 ** (STEPS[kind] - 1), `${name} moved at most half a step`);
  }
  assert.ok(largestDifference(after.TEXCOORD_0, before.TEXCOORD_0) > 0, 'the texture coordinates were rounded');

  assert.deepEqual(viewBytes(packed, packed.json.images[0].bufferView), PICTURE, 'the picture moved with its bytes');
  assert.equal(packFloatViews(packed).views, 0, 'a packed copy is not packed twice');
});

test('texture coordinates that are also read as something else stay as they are', async () => {
  const { json, resources } = await tinyModel(await meshoptIO());
  const bin = resources[GLB_BIN];
  const shared = structuredClone(json);
  const prim = shared.meshes[0].primitives[0];
  // A custom attribute (glTF 2.0 names those with a leading _), read before the texture coordinates.
  prim.attributes = { _AGAIN: prim.attributes.TEXCOORD_0, ...prim.attributes };
  const { attributes } = prim;
  const view = shared.accessors[attributes.TEXCOORD_0].bufferView;
  const packed = packFloatViews({ json: shared, bin });
  assert.equal(packed.views, 3, 'only the three instance attributes');
  assert.equal(packed.json.bufferViews[view].extensions.EXT_meshopt_compression.filter ?? 'NONE', 'NONE');
  assert.deepEqual(viewBytes(packed, view), viewBytes({ json: shared, bin }, view));
});
