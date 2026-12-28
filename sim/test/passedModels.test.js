// A model whose place the train has left before it came in is let go of when it comes: at 40 times speed they
// piled up by the hundred, each with its decoded pictures. One that is near again by then is kept.
import { test } from 'node:test';
import assert from 'node:assert/strict';

globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
globalThis.window ??= { location: { search: '' } };
globalThis.ImageBitmap ??= class { constructor(side) { Object.assign(this, { width: side, height: side }); } close() {} };
const THREE = await import('three');
const { NOT_WANTED } = await import('../src/scene.js');
const { createModels } = await import('../src/models.js');
const { halvePictures } = await import('../src/textures.js');

const settle = async () => { for (let i = 0; i < 8; i++) await new Promise((resolve) => setImmediate(resolve)); };
const FAR = 30_000;

/** Models over a loader whose answers the test gives. */
function line(...entries) {
  const scene = new THREE.Scene();
  const loads = []; // { url, isWanted, resolve, reject }
  const closed = [];
  const disposed = [];
  const errors = [];
  const load = (url, onProgress, sliceMs, isWanted) => new Promise((resolve, reject) => loads.push({ url, isWanted, resolve, reject }));
  const models = createModels(scene, entries.map(([url, s0, more]) => ({ url, kind: 'tunnel', s0, s1: s0 + 250, ...more })), (entry, error) => errors.push(error), undefined, undefined, load);
  const arrive = async (i) => {
    const map = new THREE.Texture({ width: 4, height: 4, close: () => closed.push(loads[i].url) });
    const geometry = new THREE.BufferGeometry();
    geometry.addEventListener('dispose', () => disposed.push(loads[i].url));
    loads[i].resolve(new THREE.Group().add(new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ map }))));
    await settle();
  };
  return { scene, loads, closed, disposed, errors, models, arrive, asked: () => loads.map(({ url }) => url) };
}

test('a file the train has passed is dropped when it comes, its pictures closed, and asked for again on the way back', async () => {
  const { scene, loads, closed, disposed, errors, models, arrive, asked } = line(['a.glb', 0]);
  models.update(0);
  assert.equal(loads[0].isWanted(), true);
  models.update(FAR);
  assert.equal(loads[0].isWanted(), false, 'the loader can stop before it decodes');
  await arrive(0);
  assert.deepEqual(closed, ['/a.glb']);
  assert.deepEqual(disposed, ['/a.glb'], 'or the list of moving escalator steps keeps its station in memory');
  assert.equal(scene.children.length, 0);
  assert.equal(models.loaded, 0);
  assert.deepEqual(errors, []);
  models.update(FAR);
  assert.equal(loads.length, 1, 'not while it is far');
  models.update(0);
  assert.deepEqual(asked(), ['/a.glb', '/a.glb']);
  await arrive(1);
  assert.equal(scene.children.length, 1);
});

test('a file that is near again before it comes is kept, and asked for once', async () => {
  const { scene, loads, closed, models, arrive } = line(['a.glb', 0]);
  models.update(0);
  models.update(FAR);
  models.update(0);
  await arrive(0);
  assert.equal(loads.length, 1);
  assert.equal(scene.children.length, 1);
  assert.deepEqual(closed, [], 'its pictures stay open until it is on the graphics card');
  assert.equal(models.loaded, 1);
});

test('a loader that gives a passed file up is no fault: nothing is reported, and it is asked for at once when near', async () => {
  const { loads, errors, models } = line(['a.glb', 0]);
  models.update(0);
  models.update(FAR);
  loads[0].reject(NOT_WANTED);
  await settle();
  assert.deepEqual(errors, []);
  models.update(0);
  assert.equal(loads.length, 2);
});

test('where the line turns back, a file near the other leg is kept while it loads', async () => {
  const { scene, loads, models, arrive } = line(['a.glb', 0]);
  models.update(0);
  models.update(FAR, 100); // the train is far on in the trip, and at 100 on the ground
  assert.equal(loads[0].isWanted(), true);
  await arrive(0);
  assert.equal(scene.children.length, 1);
  assert.equal(loads.length, 1);
});

test('back at the start of the trip, what was on its way there is kept and what was on its way further on is dropped', async () => {
  const { scene, loads, models, arrive, asked } = line(['start.glb', 0], ['later.glb', FAR]);
  models.update(0, null, 1, true);
  models.update(FAR);
  assert.deepEqual(asked(), ['/start.glb', '/later.glb']);
  models.update(0);
  await arrive(1);
  assert.equal(scene.children.length, 0, 'later.glb');
  await arrive(0);
  assert.equal(scene.children.length, 1, 'start.glb');
  assert.equal(loads.length, 2);
});

test('after a restore of a lost graphics context the load it replaced closes its pictures and leaves the new one alone', async () => {
  const { scene, loads, closed, models, arrive } = line(['a.glb', 0]);
  models.update(0);
  models.fetchAgain();
  models.update(0);
  assert.equal(loads.length, 2);
  assert.equal(loads[0].isWanted(), false);
  await arrive(0);
  assert.deepEqual(closed, ['/a.glb']);
  assert.equal(scene.children.length, 0);
  await arrive(1);
  assert.equal(scene.children.length, 1);
});

test('a file of the far world passed while it loads is dropped too', async () => {
  const { scene, models, arrive } = line(['far.glb', 0, { kind: 'terrain', part: 'inner' }]);
  models.update(0);
  models.update(FAR * 2);
  await arrive(0);
  assert.equal(scene.children.length, 0);
});

test('pictures of a model nobody wants any more are not made smaller', async () => {
  const picture = new ImageBitmap(2048);
  Object.assign(picture, { width: 2048, height: 2048 });
  const map = new THREE.Texture(picture);
  const root = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ map }));
  const smaller = [];
  globalThis.createImageBitmap = async () => (smaller.push(1), new ImageBitmap(1024));
  await halvePictures(root, 1024, () => false);
  assert.equal(smaller.length, 0);
  await halvePictures(root, 1024);
  assert.equal(smaller.length, 1, 'and one that is wanted is');
});
