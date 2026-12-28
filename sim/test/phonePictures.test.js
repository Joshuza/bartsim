// The Phone level's smaller pictures: the trains' largest, the people's and the painted signs. A computer's stay whole.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';

class FakeBitmap {
  constructor(width, height) {
    Object.assign(this, { width, height, closed: false });
  }
  close() {
    this.closed = true;
  }
}
const painted = []; // the canvases drawn on
const pen = (canvas) => new Proxy({ canvas }, { get: (t, key) => t[key] ?? (key === 'getImageData' ? (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }) : () => ({ width: 10, addColorStop() {} })), set: () => true });
Object.assign(globalThis, {
  ImageBitmap: FakeBitmap,
  ImageData: class {},
  createImageBitmap: async (_, { resizeWidth, resizeHeight }) => new FakeBitmap(resizeWidth, resizeHeight),
  document: { createElement: () => { const canvas = { getContext: () => pen(canvas) }; painted.push(canvas); return canvas; } },
  fetch: async () => new Response('{}', { status: 404 }),
});
console.warn = () => {}; // the map that does not load here
const { LEVELS } = await import('../src/qualityLevels.js');
const { halvePictures } = await import('../src/textures.js');

/** The size a picture of a model has at a level, as scene.js readGltf calls halvePictures. */
async function kept(level, file, width, height) {
  const picture = new FakeBitmap(width, height);
  const mesh = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ map: new THREE.Texture(picture) }));
  await halvePictures(mesh, file === 'train' ? LEVELS[level].trainHalfFromPx : LEVELS[level].halfFromPx);
  await halvePictures(mesh, LEVELS[level].mostPx);
  const { image } = mesh.material.map;
  assert.equal(picture.closed, image !== picture, 'the whole one is let go once a smaller one stands in for it');
  return [image.width, image.height];
}

test("on a phone the trains' and people's largest pictures are at most 1152 px, and the cab's own stays whole", async () => {
  assert.deepEqual(await kept('phone', 'train', 4192, 1064), [1048, 266]); // the livery
  assert.deepEqual(await kept('phone', 'train', 1536, 2304), [768, 1152]); // the signs
  assert.deepEqual(await kept('phone', 'train', 768, 768), [768, 768]); // the cab
  assert.deepEqual(await kept('phone', 'people', 4096, 4096), [1024, 1024]);
});

test('no computer level touches the trains, or halves any picture twice', async () => {
  for (const level of Object.keys(LEVELS).filter((id) => id !== 'phone')) {
    assert.deepEqual(await kept(level, 'train', 4192, 1064), [4192, 1064], level);
    assert.ok((await kept(level, 'people', 4096, 4096))[0] >= 2048, level);
    assert.equal(LEVELS[level].paintShare, 1, level);
  }
});

test("on a phone another train's signs are painted at half size and the player's own whole", async () => {
  const { setDetail } = await import('../src/qualityLevels.js');
  const { createTrainSigns } = await import('../src/trainSigns.js');
  const sizes = (level) => {
    setDetail(level);
    painted.length = 0;
    const signs = createTrainSigns([], { line: 'Red', destination: 'Richmond' }, [{ name: 'Ashby' }, { name: 'Richmond' }]);
    signs.forTrain({ line: 'Red-S', destination: 'Millbrae', standing: false, stationName: null, nextStop: null });
    return painted.map(({ width }) => width).filter((width) => width === 1024 || width === 512 * LEVELS[level].paintShare * 2);
  };
  assert.deepEqual(sizes('phone').filter((w) => w === 1024).length, 1);
  assert.deepEqual(sizes('high').filter((w) => w === 1024).length, 2);
});
