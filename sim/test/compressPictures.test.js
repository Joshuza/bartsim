// compressPictures.js with a stand-in worker and renderer: which pictures it packs, and that a picture several models
// share is packed once and sent as one Source. The packing itself is tested in astc.test.js
// and bc7.test.js.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';

class FakeBitmap {
  constructor(width, height) {
    Object.assign(this, { width, height, closed: false });
  }
  close() {
    this.closed = true;
  }
}
let jobs = 0;
class FakeWorker {
  postMessage({ job, bitmap }) {
    jobs += 1;
    const levels = [{ data: new Uint8Array(16), width: bitmap.width, height: bitmap.height }];
    queueMicrotask(() => this.onmessage({ data: { job, levels } }));
  }
  terminate() {}
}
Object.assign(globalThis, { ImageBitmap: FakeBitmap, Worker: FakeWorker, location: { search: '?pack=1' } });
const { compressPictures, packPicturesFor } = await import('../src/compressPictures.js');

const gpu = (...names) => ({ extensions: { has: (name) => names.includes(name) } });
/** A model of one mesh whose light map is a picture of the given size. */
function model(width, height) {
  const lightMap = new THREE.Texture(new FakeBitmap(width, height));
  return new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ lightMap }));
}

test('on BC7, a picture whose sides are not multiples of 4 stays plain, as WebGL would draw it black', async () => {
  packPicturesFor(gpu('EXT_texture_compression_bptc'));
  const strip = model(1280, 427);
  const wall = model(1024, 1024);
  await compressPictures(strip, '/sf/stations/powell.glb', () => undefined);
  await compressPictures(wall, '/sf/stations/powell.glb', () => undefined);
  assert.equal(strip.material.lightMap.isCompressedTexture, undefined);
  assert.equal(wall.material.lightMap.format, THREE.RGBA_BPTC_Format);
});

test('a picture two models share is packed once, and both read one Source', async () => {
  packPicturesFor(gpu('WEBGL_compressed_texture_astc'));
  const [a, b] = [model(1024, 2048), model(1024, 2048)];
  const before = jobs;
  const uri = () => '/textures/shared_trial.avif';
  await Promise.all([compressPictures(a, '/sf/tunnels/x.glb', uri), compressPictures(b, '/sf/tunnels/y.glb', uri)]);
  assert.equal(jobs - before, 1);
  assert.equal(a.material.lightMap.format, THREE.RGBA_ASTC_4x4_Format);
  assert.equal(a.material.lightMap.source, b.material.lightMap.source);
});

test('two own pictures of one model each keep their own blocks', async () => {
  packPicturesFor(gpu('WEBGL_compressed_texture_astc'));
  const [a, b] = [model(2048, 2048), model(2048, 2048)];
  await compressPictures(new THREE.Group().add(a, b), '/sf/stations/powell.glb', () => undefined);
  assert.notEqual(a.material.lightMap.source, b.material.lightMap.source);
});

test('after a lost graphics context, models fetched again have blocks to send, own and shared', async () => {
  packPicturesFor(gpu('WEBGL_compressed_texture_astc'));
  const uriOf = { own: () => undefined, shared: () => '/textures/restored.avif' };
  for (const uri of Object.values(uriOf)) {
    const before = model(2048, 2048);
    await compressPictures(before, '/sf/stations/powell.glb', uri);
    before.material.lightMap.onUpdate?.(); // three.js has sent it
    const after = model(2048, 2048); // the restored page loads the file again (game.js, models.js fetchAgain)
    await compressPictures(after, '/sf/stations/powell.glb', uri);
    assert.equal(after.material.lightMap.mipmaps.length, 1);
    assert.ok(after.material.lightMap.mipmaps[0].data.length);
  }
});

test('without ?pack=1 every picture stays plain', async () => {
  globalThis.location.search = '';
  packPicturesFor(gpu('WEBGL_compressed_texture_astc'));
  const wall = model(2048, 2048);
  await compressPictures(wall, '/sf/stations/powell.glb', () => undefined);
  assert.equal(wall.material.lightMap.isCompressedTexture, undefined);
  globalThis.location.search = '?pack=1';
});
