// Tests for the copying of a cube picture's sides (src/cubeSides.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { createCubeSides } from '../src/cubeSides.js';

test('every station and window copies its sides with one shader, kept, as a new one held a frame for 57 ms at each station', () => {
  const drawn = [];
  const renderer = {
    getRenderTarget: () => null,
    setRenderTarget() {},
    render: (mesh) => drawn.push({ material: mesh.material, picture: mesh.material.uniforms.flat_side.value }),
  };
  let thrownAway = 0;
  const pictures = [];
  for (let station = 0; station < 2; station += 1) {
    const sides = createCubeSides(8);
    sides.copyTo(renderer, new THREE.WebGLCubeRenderTarget(8), 0);
    drawn.at(-1).material.addEventListener('dispose', () => { thrownAway += 1; });
    pictures.push(sides.flat.texture);
    sides.dispose();
  }
  assert.equal(drawn[0].material, drawn[1].material);
  assert.equal(thrownAway, 0);
  assert.deepEqual(drawn.map((d) => d.picture), pictures, 'each copies its own picture');
});
