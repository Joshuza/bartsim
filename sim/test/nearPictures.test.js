// A picture laid tens of thousands of widths from zero breaks up, as a graphics card's float has no finer steps there.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Document, TextureInfo } from '@gltf-transform/core';
import { nearPictures } from '../scripts/nearPictures.mjs';

/** Two triangles that share no corner, their pictures at u 73730 and v -167. */
function floor({ wrap = TextureInfo.WrapMode.REPEAT, shift = 73730 } = {}) {
  const doc = new Document();
  const material = doc.createMaterial('floor').setBaseColorTexture(doc.createTexture('tiles'));
  material.getBaseColorTextureInfo().setWrapS(wrap).setWrapT(wrap);
  const uv = doc.createAccessor().setType('VEC2').setArray(new Float32Array([shift, 0, shift + 1.5, 0, shift, 2, 0.25, -900, 1.25, -900, 0.25, -899]));
  const prim = doc.createPrimitive().setMaterial(material).setAttribute('TEXCOORD_0', uv)
    .setIndices(doc.createAccessor().setType('SCALAR').setArray(new Uint16Array([0, 1, 2, 3, 4, 5])));
  doc.createMesh().addPrimitive(prim);
  return { doc, prim, before: [...uv.getArray()] };
}
const uvOf = (prim) => [...prim.getAttribute('TEXCOORD_0').getArray()];

test('each piece of a surface moves near zero by whole pictures, so it looks the same', () => {
  const { doc, prim, before } = floor();
  nearPictures()(doc);
  const after = uvOf(prim);
  assert.ok(after.every((v) => Math.abs(v) < 4), `${after}`);
  for (const piece of [[0, 1, 2], [3, 4, 5]]) {
    for (const axis of [0, 1]) {
      const moved = new Set(piece.map((i) => before[2 * i + axis] - after[2 * i + axis]));
      assert.equal(moved.size, 1, 'a piece moves as one');
      assert.ok(Number.isInteger([...moved][0]), 'by whole pictures');
    }
  }
});

test('a mirrored picture moves by an even number, a picture that does not repeat stays', () => {
  const mirrored = floor({ wrap: TextureInfo.WrapMode.MIRRORED_REPEAT, shift: 73731 });
  nearPictures()(mirrored.doc);
  assert.equal((mirrored.before[0] - uvOf(mirrored.prim)[0]) % 2, 0);
  assert.ok(uvOf(mirrored.prim)[0] < 4);
  const clamped = floor({ wrap: TextureInfo.WrapMode.CLAMP_TO_EDGE });
  nearPictures()(clamped.doc);
  assert.deepEqual(uvOf(clamped.prim), clamped.before);
});

test('two surfaces that share their numbers do not move each other', () => {
  const { doc, prim, before } = floor();
  const other = doc.createPrimitive().setAttribute('TEXCOORD_0', prim.getAttribute('TEXCOORD_0')); // no picture on it
  doc.getRoot().listMeshes()[0].addPrimitive(other);
  nearPictures()(doc);
  assert.deepEqual(uvOf(other), before);
});
