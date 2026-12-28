// Painting a car's number reads its canvas back. A canvas kept on the graphics card made each read wait for it, and a
// new array a pixel made the copy slow: as the other trains were made, just after the opening move, the frames held up
// to 267 ms (getImageData 376 ms and drawDigits 207 ms in 8 s).
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';

const W = 3;
const H = 2;
const contexts = [];

/** A 2D canvas that remembers how it was asked for and hands back pixels with a varied alpha. */
globalThis.document = {
  createElement: () => {
    const canvas = { width: 0, height: 0 };
    canvas.getContext = (kind, options) => {
      const g = {
        options, measureText: () => ({ width: 10 }), save() {}, restore() {}, translate() {}, scale() {}, fillText() {},
        getImageData: (x, y, w, h) => ({ data: Uint8ClampedArray.from({ length: w * h * 4 }, (_, i) => (i % 4 === 3 ? (i * 7) % 256 : 0)) }),
      };
      contexts.push(g);
      return g;
    };
    return canvas;
  },
};
const { numberCar } = await import('../src/carNumbers.js');

test('a number is painted on a canvas kept for reading, one flat colour with the digits in its alpha', () => {
  const car = new THREE.Group();
  const panel = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial());
  panel.name = 'roof_number_panel';
  panel.userData.numberSize = { width: W, height: H };
  car.add(panel);
  numberCar(car, 'd');
  assert.equal(contexts.at(-1).options?.willReadFrequently, true);
  const { data, width, height } = panel.material.map.image;
  assert.equal(width * height, W * H * 4); // SCALE 2 on each side
  const flat = new THREE.Color('#141414').getRGB({}, THREE.SRGBColorSpace);
  for (let i = 0; i < data.length; i += 4) {
    assert.deepEqual([...data.subarray(i, i + 3)], [flat.r, flat.g, flat.b].map((c) => Math.round(c * 255)));
    assert.equal(data[i + 3], ((i + 3) * 7) % 256);
  }
});
