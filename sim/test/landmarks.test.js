// The landmarks stand in for the plain buildings on their own outlines, and show the level their distance calls for.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { createLandmarks, leaveRoom, standsOn } from '../src/landmarks.js';

const L_SHAPE = [[0, 0], [20, 0], [20, 10], [10, 10], [10, 20], [0, 20]];

test('a point counts as on an outline inside it or close to its edge', () => {
  assert.ok(standsOn(L_SHAPE, 5, 15, 1));
  assert.ok(standsOn(L_SHAPE, 20.5, 5, 1));
  assert.ok(!standsOn(L_SHAPE, 15, 15, 1));
  assert.ok(!standsOn(L_SHAPE, 25, 5, 1));
});

/** One mesh of two 4 m boxes, at these places (x east, y north), with a node scale as the optimized copies have. */
function twoBuildings(material, ...at) {
  const root = new THREE.Group();
  const parts = at.map(([x, y]) => new THREE.BoxGeometry(2, 2, 2).translate(x / 2, 1, -y / 2));
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(parts.flatMap((p) => [...p.attributes.position.array])), 3));
  geometry.setIndex(parts.flatMap((p, n) => [...p.index.array].map((i) => i + n * 24)));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ name: material }));
  mesh.scale.setScalar(2);
  root.add(mesh);
  return root;
}
const triangles = (root) => root.children[0].geometry.index.count / 3;

test('the plain building on a landmark goes and its neighbour stays', async () => {
  const make = leaveRoom([{ hide: [L_SHAPE] }]);
  assert.equal(triangles(await make(twoBuildings('oa_facade_house', [5, 5], [40, 5]), Infinity)), 12);
  assert.equal(triangles(await make(twoBuildings('oa_facade_house', [15, 15], [40, 5]), Infinity)), 24, 'in the dent of the L: another building');
  assert.equal(triangles(await make(twoBuildings('red_ground_near_s-1000', [5, 5], [40, 5]), Infinity)), 24, 'the ground is never cut');
});

/** One mesh of boxes, each [west, south, width, depth]. The four sides and the roof share no vertices, only places. */
function boxes(...plans) {
  const parts = plans.map(([x, y, w, d]) => new THREE.BoxGeometry(w, 6, d).translate(x + w / 2, 3, -y - d / 2));
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(parts.flatMap((p) => [...p.attributes.position.array])), 3));
  geometry.setIndex(parts.flatMap((p, n) => [...p.index.array].map((i) => i + n * 24)));
  return new THREE.Group().add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ name: 'far_city' })));
}

test('a box goes whole or stays whole', async () => {
  const left = async (...plans) => triangles(await leaveRoom([{ hide: [L_SHAPE] }])(boxes(...plans), Infinity));
  assert.equal(await left([0, 0, 20, 20]), 0, 'the box round the L, though it reaches outside it');
  assert.equal(await left([20, 0, 15, 10]), 12, 'a neighbour wall to wall');
  assert.equal(await left([19.5, 0, 15, 10]), 12, 'one that reaches half a metre in');
  assert.equal(await left([11, 11, 8, 8]), 12, 'one in the dent of the L');
  assert.equal(await left([0, 0, 20, 20], [20.5, 0, 15, 10], [300, 0, 10, 10]), 24, 'each box is judged by itself');
});

test('the work is spread over frames, and nothing is lost between them', async () => {
  let frames = 0;
  globalThis.requestAnimationFrame = (then) => setImmediate(() => { frames += 1; then(); });
  try {
    const root = await leaveRoom([{ hide: [L_SHAPE] }])(boxes([0, 0, 20, 20], [20.5, 0, 15, 10]), 0);
    assert.equal(triangles(root), 12);
    assert.ok(frames > 1);
  } finally {
    delete globalThis.requestAnimationFrame;
  }
});

test('an older mesh named in the list goes whole', async () => {
  assert.equal(triangles(await leaveRoom([{ hideMeshes: ['red_ground_wall_crane'] }])(twoBuildings('red_ground_wall_crane', [500, 5], [40, 5]), Infinity)), 0);
});

test('a landmark shows its far level, then its near one, and nothing underground', async () => {
  const entry = { near: 'near.glb', far: 'far.glb', at: [1000, 0, 5], radius: 50, nearM: 300, showM: 5000 };
  const asked = [];
  const scene = new THREE.Scene();
  const landmarks = createLandmarks(scene, [entry], async (url) => {
    asked.push(url);
    const root = new THREE.Group();
    root.add(new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ name: 'lm_matte' })));
    return root;
  });
  const look = async (x, open = true) => {
    landmarks.update({ x, y: 0, z: 0 }, open);
    await landmarks.settled();
    landmarks.update({ x, y: 0, z: 0 }, open);
    const { near, far } = landmarks.places[0];
    return [near?.root?.visible ?? false, far?.root?.visible ?? false];
  };
  assert.deepEqual(await look(0, false), [false, false]);
  assert.deepEqual(asked, [], 'nothing is fetched underground');
  assert.deepEqual(await look(-4500), [false, false], 'too far, though already fetched');
  assert.deepEqual(await look(0), [false, true]);
  assert.deepEqual(asked, ['/far.glb']);
  assert.deepEqual(await look(800), [true, false]);
  assert.deepEqual(await look(630), [true, false], 'it holds on a little past its range');
  assert.deepEqual(await look(0), [false, true]);
  assert.deepEqual(await look(800, false), [false, false]);
  const [a, b] = scene.children.map((root) => root.children[0].material);
  assert.equal(a, b, 'the levels share their materials');
});

test('a landmark is fetched in a tunnel when open air comes soon, and shows only once it can be seen', async () => {
  const asked = [];
  const load = async (url) => (asked.push(url), new THREE.Group());
  const landmarks = createLandmarks(new THREE.Scene(), [{ far: 'far.glb', at: [1000, 0, 5], radius: 50, nearM: 300, showM: 5000 }], load);
  landmarks.update({ x: 0, y: 0, z: 0 }, false, true);
  await landmarks.settled();
  landmarks.update({ x: 0, y: 0, z: 0 }, false, true);
  assert.deepEqual(asked, ['/far.glb']);
  assert.equal(landmarks.places[0].far.root.visible, false);
  landmarks.update({ x: 0, y: 0, z: 0 }, true);
  assert.equal(landmarks.places[0].far.root.visible, true);
});

test('a landmark the server refused once is asked for again a little later', async (context) => {
  context.mock.timers.enable({ apis: ['setTimeout'] });
  context.mock.method(console, 'error', () => {});
  let asked = 0;
  const load = async () => {
    asked += 1;
    if (asked === 1) throw new Error('503');
    return new THREE.Group();
  };
  const landmarks = createLandmarks(new THREE.Scene(), [{ far: 'far.glb', at: [1000, 0, 5], radius: 50, nearM: 300, showM: 5000 }], load);
  const look = async () => {
    landmarks.update({ x: 0, y: 0, z: 0 }, true);
    await landmarks.settled();
  };
  await look();
  await look();
  assert.equal(asked, 1, 'not on every frame');
  context.mock.timers.tick(5_000);
  await look();
  assert.equal(asked, 2);
  assert.ok(landmarks.places[0].far.root);
});
