// A painted sign must be decoded from sRGB once: by the model's shader, not by the GPU as well.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { decodeColourInShader, paintedTexture, smallerCopies } from '../src/textures.js';

test('a painted picture swapped into a model material is decoded once, in the shader', () => {
  const material = new THREE.MeshStandardMaterial({ emissiveMap: new THREE.Texture() });
  material.emissiveMap.colorSpace = THREE.SRGBColorSpace;
  decodeColourInShader(new THREE.Mesh(new THREE.BufferGeometry(), material));
  material.emissiveMap = paintedTexture({ width: 4, height: 4 });
  assert.ok('DECODE_VIDEO_TEXTURE_EMISSIVE' in material.defines);
  assert.equal(material.emissiveMap.colorSpace, THREE.NoColorSpace);
});

test('thin bright letters on black keep their light in the smaller copies', () => {
  const [width, height] = [512, 90];
  const data = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < width * height; i++) data.set(i % 8 === 0 ? [255, 159, 28, 255] : [0, 0, 0, 255], i * 4);
  const copies = smallerCopies({ data, width, height });
  assert.deepEqual(copies.slice(0, 4).map((c) => [c.width, c.height]), [[256, 45], [128, 22], [64, 11], [32, 5]]);
  assert.deepEqual([copies.at(-1).width, copies.at(-1).height], [1, 1]);
  const light = new THREE.Color().setRGB(copies[3].data[0] / 255, 0, 0, THREE.SRGBColorSpace).r;
  assert.ok(Math.abs(light - 1 / 8) < 0.01, `an eighth of the picture is lit, the copy shows ${light}`);
  assert.equal(copies[3].data[3], 255);
});
