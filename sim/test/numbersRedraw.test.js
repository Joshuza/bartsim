// Car numbers come back after a lost graphics context: their pixels are made again whenever three.js sends them once
// more (src/textures.js dropPixelsOnceSent redraw, src/carNumbers.js).
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { dropPixelsOnceSent } from '../src/textures.js';

test('a texture that can redraw gets its pixels made again each time three.js reads them, and keeps none meanwhile', () => {
  // Arrange
  let drawn = 0;
  const texture = new THREE.DataTexture(new Uint8Array(4 * 8 * 2), 8, 2);
  dropPixelsOnceSent(texture, () => {
    drawn += 1;
    return new Uint8Array(4 * 8 * 2).fill(7);
  });

  // Act: sent once, then sent again as after a restored context
  texture.onUpdate(texture);
  const again = texture.image.data;
  const readAgain = texture.image.data; // three.js may read them more than once in one upload
  texture.onUpdate(texture);

  // Assert
  assert.equal(texture.image.width, 8);
  assert.equal(texture.image.height, 2);
  assert.equal(again.length, 64);
  assert.equal(again[0], 7);
  assert.equal(readAgain, again, 'the same pixels for the rest of the upload');
  assert.equal(drawn, 1, 'drawn once, when first read');
  assert.equal(Object.getOwnPropertyDescriptor(texture.image, 'data').get !== undefined, true, 'not kept as a value');
});

test('the car numbers are dropped with a way to draw them again', () => {
  const numbers = readFileSync(new URL('../src/carNumbers.js', import.meta.url), 'utf8');
  assert.match(numbers, /dropPixelsOnceSent\(map, \(\) => digitPixels\(width, height, text, letters, colour, fill, scale, look\)\)/);
});
