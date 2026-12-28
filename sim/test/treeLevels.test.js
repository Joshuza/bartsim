// Every tree takes a lighter model the farther off it stands, each on its own, and all the trees of one model are drawn together.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { CAB } from '../src/config.js';
import { findTrees, lensOf, showTreeLevels, LEVELS } from '../src/treeLevels.js';
import { BAND, isLeftOut, levelAndShare } from '../src/crossFade.js';
import { splitByPlace } from '../src/splitByPlace.js';

function copies(parent, tree, level, places, scale = 1) {
  const mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(2, 10, 2), new THREE.MeshBasicMaterial(), places.length);
  mesh.userData = { tree, aspect: 2.2, level };
  places.forEach(([x, z], i) => mesh.setMatrixAt(i, new THREE.Matrix4().makeScale(scale, scale, scale).setPosition(x, 0, z)));
  parent.add(mesh);
  return mesh;
}
/** Where the copies drawn with a shape stand, in metres east. Each drawer has a geometry of its own that shares the shape's points. */
function eastings(root, geometry) {
  const out = [];
  const at = new THREE.Matrix4();
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isInstancedMesh || !o.visible || o.geometry.attributes.position !== geometry.attributes.position) return;
    for (let i = 0; i < o.count; i++) {
      o.getMatrixAt(i, at);
      out.push(Math.round(new THREE.Vector3().setFromMatrixPosition(at.premultiply(o.matrixWorld)).x));
    }
  });
  return out.sort((a, b) => a - b);
}
const from = (x) => new THREE.Vector3(x, 0, 0);
const settle = (woods, x) => { for (let i = 0; i < 50; i++) showTreeLevels(woods, from(x)); };

test('each tree takes the model for its own distance, not its neighbours', () => {
  const root = new THREE.Group();
  const near = copies(root, 'oak', 0, [[0, 0], [150, 0], [900, 0]]).geometry;
  const far = copies(root, 'oak', 1, [[0, 0]], 0.001).geometry;
  const speck = copies(root, 'oak', 2, [[0, 0]], 0.001).geometry;
  const woods = findTrees(root);
  settle(woods, 0);
  assert.deepEqual([near, far, speck].map((g) => eastings(root, g)), [[0], [150], [900]]);
  settle(woods, 900);
  assert.deepEqual([near, far, speck].map((g) => eastings(root, g)), [[900], [], [0, 150]]);
});

test('trees placed as far models never turn into near ones, and are drawn with the others', () => {
  const root = new THREE.Group();
  const near = copies(root, 'pine', 0, [[0, 0]]).geometry;
  const far = copies(root, 'pine', 1, [[5, 0], [10, 0]]).geometry;
  settle(findTrees(root), 0);
  assert.deepEqual(eastings(root, near), [0]);
  assert.deepEqual(eastings(root, far), [5, 10]);
  let drawn = 0;
  root.traverse((o) => { drawn += o.isMesh && o.visible ? 1 : 0; });
  assert.equal(drawn, 2);
});

test('a file without the light models draws what it has, and a lone tree counts too', () => {
  const root = new THREE.Group();
  root.position.x = 1000;
  const near = copies(root, 'palm', 0, [[0, 0]]).geometry;
  const lone = new THREE.Mesh(near, new THREE.MeshBasicMaterial());
  lone.userData = { tree: 'palm', aspect: 2.2, level: 0 };
  lone.position.x = 40;
  root.add(lone);
  settle(findTrees(root), 5000);
  assert.deepEqual(eastings(root, near), [1000, 1040]);
});

test('trees stay in their own part of the model, which models.js shows and hides by place', () => {
  const root = new THREE.Group();
  const parts = [new THREE.Group(), new THREE.Group()];
  root.add(...parts);
  const { geometry } = copies(parts[0], 'oak', 0, [[0, 0]]);
  copies(parts[1], 'oak', 0, [[10, 0]]).geometry = geometry;
  settle(findTrees(root), 0);
  assert.deepEqual(parts.map((part) => eastings(part, geometry)), [[0], [10]]);
});

test('the model changes at the set distances, across a cross-fade either side of each', () => {
  const { farM, speckM } = LEVELS;
  const edges = [farM, speckM];
  const at = (m) => levelAndShare(m, edges);
  assert.deepEqual([farM * (1 - BAND) - 1, farM * (1 + BAND) + 1, speckM * (1 - BAND) - 1, speckM * (1 + BAND) + 1].map(at), [[0, 0], [1, 0], [1, 0], [2, 0]]);
  assert.deepEqual(at(farM), [0, 0.5]);
  assert.deepEqual(at(speckM), [1, 0.5]);
});

test('in a cross-fade every pixel is drawn by exactly one of the two models', () => {
  for (const share of [0.01, 0.3, 0.5, 0.97]) {
    for (let scatter = 0; scatter < 1; scatter += 0.01) {
      assert.equal(isLeftOut(-share, scatter) + isLeftOut(share, scatter), 1, `share ${share}, scatter ${scatter}`);
    }
  }
  for (let scatter = 0; scatter < 1; scatter += 0.01) assert.ok(!isLeftOut(0, scatter), 'a fade of 0 draws all of it');
});

test('a tree in the cross-fade is drawn by both models, each with its share, and by one again past it', () => {
  const root = new THREE.Group();
  const near = copies(root, 'oak', 0, [[LEVELS.farM, 0]]);
  copies(root, 'oak', 1, [[0, 0]], 0.001);
  const woods = findTrees(root);
  const fades = () => {
    const out = [];
    root.traverse((o) => o.isInstancedMesh && o.visible && out.push([o.geometry.attributes.position === near.geometry.attributes.position ? 'near' : 'far', o.count, Math.round(o.geometry.attributes.fade.array[0] * 100) / 100]));
    return out.sort();
  };
  settle(woods, 0);
  assert.deepEqual(fades(), [['far', 1, 0.5], ['near', 1, -0.5]]);
  settle(woods, -LEVELS.farM * BAND - 1);
  assert.deepEqual(fades(), [['far', 1, 0]]);
  settle(woods, LEVELS.farM * BAND + 1);
  assert.deepEqual(fades(), [['near', 1, 0]]);
});

test('a big wood that loads with its tile is still drawn once, after the tile is cut up by place', async () => {
  const root = new THREE.Group();
  const places = Array.from({ length: 2000 }, (_, i) => [i, 0]); // 2 km of trees: enough for splitByPlace.js to cut
  const near = copies(root, 'oak', 0, places).geometry;
  const speck = copies(root, 'oak', 2, [[0, 0]], 0.001).geometry;
  const woods = findTrees(root);
  await splitByPlace(root);
  settle(woods, 0);
  assert.equal(new Set([...eastings(root, near), ...eastings(root, speck)]).size, places.length); // those in the cross-fade by both
});

test('a mesh shown only near the train (s0 and s1 in its extras) hands that stretch on', () => {
  const root = new THREE.Group();
  const [a, b] = [copies(root, 'pine', 0, [[0, 0]]), copies(root, 'pine', 0, [[10, 0]])];
  Object.assign(a.userData, { s0: 0, s1: 250 });
  Object.assign(b.userData, { s0: 250, s1: 500 });
  const woods = findTrees(root);
  const drawers = root.children.filter((o) => o.isMesh);
  assert.deepEqual(drawers.map((o) => [o.userData.s0, o.userData.s1]), [[0, 250], [250, 500]]);
  for (const o of drawers) o.visible = false; // models.js: the train is far off
  settle(woods, 0);
  assert.ok(drawers.every((o) => !o.visible), 'looking at the trees again does not bring them back');
});

test('trees in a stretch that is not shown wait, and are put right when it is shown', () => {
  const root = new THREE.Group();
  for (const level of [0, 1, 2]) copies(root, 'oak', level, level ? [] : [[0, 0]]);
  const woods = findTrees(root);
  const near = () => woods[0].levels[0] === 0;
  root.visible = false; // models.js: the stretch is out of the trees' reach
  settle(woods, 0);
  assert.ok(!near(), 'no work while hidden');
  root.visible = true;
  settle(woods, 0);
  assert.ok(near());
});

test('a step within a cross-fade changes only the fades: no copy is moved and no bound worked out again', () => {
  const root = new THREE.Group();
  const near = copies(root, 'oak', 0, [[LEVELS.farM, 0], [LEVELS.farM + 4, 0], [500, 0]]);
  copies(root, 'oak', 1, [[0, 0]], 0.001);
  copies(root, 'oak', 2, [[0, 0]], 0.001);
  const woods = findTrees(root);
  const drawers = [];
  root.traverse((o) => o.isInstancedMesh && o.geometry.attributes.fade && drawers.push(o));
  const state = () => drawers.map((o) => [o.count, o.instanceMatrix.version, o.boundingSphere?.radius]);
  const fadesOf = () => drawers.map((o) => Array.from(o.geometry.attributes.fade.array.slice(0, o.count), (f) => Math.round(f * 1000) / 1000));
  settle(woods, 0);
  const before = state();
  const fadesBefore = fadesOf();
  showTreeLevels(woods, from(-3)); // both trees stay in the band, a little further in
  assert.deepEqual(state(), before);
  assert.notDeepEqual(fadesOf(), fadesBefore);
  // and the fades are what a fresh wood laid out from scratch at the new place gets
  const fresh = new THREE.Group();
  copies(fresh, 'oak', 0, [[LEVELS.farM, 0], [LEVELS.farM + 4, 0], [500, 0]]).geometry = near.geometry;
  copies(fresh, 'oak', 1, [[0, 0]], 0.001);
  copies(fresh, 'oak', 2, [[0, 0]], 0.001);
  settle(findTrees(fresh), -3);
  const freshFades = [];
  fresh.traverse((o) => o.isInstancedMesh && o.geometry.attributes.fade && freshFades.push(Array.from(o.geometry.attributes.fade.array.slice(0, o.count), (f) => Math.round(f * 1000) / 1000)));
  assert.deepEqual(fadesOf(), freshFades);
});

test("each mesh's bound holds every copy it draws, so none in sight is culled", () => {
  const root = new THREE.Group();
  const rows = Array.from({ length: 400 }, (_, i) => [i * 3, (i % 7) * 11 - 30]);
  copies(root, 'oak', 0, rows, 1.6);
  copies(root, 'oak', 1, [[0, 0]], 0.001);
  copies(root, 'oak', 2, [[0, 0]], 0.001);
  const woods = findTrees(root);
  const at = new THREE.Matrix4();
  const copy = new THREE.Sphere();
  for (const x of [0, 150, 600, 1200]) {
    settle(woods, x);
    root.traverse((o) => {
      if (!o.isInstancedMesh || !o.geometry.attributes.fade || !o.count) return;
      if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere();
      for (let i = 0; i < o.count; i++) {
        o.getMatrixAt(i, at);
        copy.copy(o.geometry.boundingSphere).applyMatrix4(at);
        assert.ok(copy.center.distanceTo(o.boundingSphere.center) + copy.radius <= o.boundingSphere.radius + 1e-3, `copy ${i} at camera ${x}`);
      }
    });
  }
});

test('a change of level lays the trees out again without waiting for the camera to move', async () => {
  const { DETAIL } = await import('../src/qualityLevels.js');
  const kept = DETAIL.trees;
  try {
    DETAIL.trees = 1; // High
    const root = new THREE.Group();
    const near = copies(root, 'oak', 0, [[50, 0]]).geometry;
    const far = copies(root, 'oak', 1, [[0, 0]], 0.001).geometry;
    copies(root, 'oak', 2, [[0, 0]], 0.001);
    const woods = findTrees(root);
    settle(woods, 0);
    assert.deepEqual([near, far].map((g) => eastings(root, g)), [[50], []]);
    DETAIL.trees = 0.5; // Light draws trees at half the distance
    showTreeLevels(woods, from(0));
    assert.deepEqual([near, far].map((g) => eastings(root, g)), [[], [50]], 'the tree 50 m off is a far one on Light at once');
  } finally {
    DETAIL.trees = kept;
  }
});

test('the specks of a wood know how near the nearest of them stands, for the near shadow maps to leave them out', () => {
  const root = new THREE.Group();
  copies(root, 'oak', 0, [[0, 0], [300, 0], [500, 0]]);
  copies(root, 'oak', 1, [[0, 0]], 0.001);
  const speck = copies(root, 'oak', 2, [[0, 0]], 0.001);
  const woods = findTrees(root);
  settle(woods, 0);
  const [{ speck: drawer }] = woods;
  assert.equal(drawer.geometry.attributes.position, speck.geometry.attributes.position, 'the specks\' own mesh');
  assert.ok(Math.abs(drawer.userData.nearestM - (300 - LEVELS.stepM)) < 1e-6, `${drawer.userData.nearestM}`);
  assert.ok(drawer.userData.tallM >= 5, 'as high as a crown reaches');
  settle(woods, 100);
  assert.ok(Math.abs(drawer.userData.nearestM - (400 - LEVELS.stepM)) < 1e-6, 'the tree at 300 m is a far one from 100 m, so the nearest speck is at 500');
});

test('through a long lens the fuller models reach as much farther out as the lens enlarges them', () => {
  const root = new THREE.Group();
  const [near, far, speck] = [0, 1, 2].map((level) => copies(root, 'oak', level, level ? [[0, 0]] : [[150, 0], [800, 0]], level ? 0.001 : 1).geometry);
  const woods = findTrees(root);
  settle(woods, 0);
  assert.deepEqual([near, far, speck].map((g) => eastings(root, g)), [[], [150], [800]]);
  showTreeLevels(woods, from(0), 4);
  assert.deepEqual([near, far, speck].map((g) => eastings(root, g)), [[150], [800], []], 'at once, with the camera standing still');
  assert.equal(lensOf(CAB.fovDeg), 1, 'the cab');
  assert.equal(lensOf(CAB.fovDeg + 20), 1, 'a wider view draws no tree lighter');
  assert.ok(Math.abs(lensOf(16) / 5.97 - 1) < 0.06, `${lensOf(16)}`);
});

test('Light and Balanced follow a long lens only so far, High and Best all the way', async () => {
  const { DETAIL, LEVELS: QUALITY, setDetail } = await import('../src/qualityLevels.js');
  const kept = { ...DETAIL };
  const reachOf = (id, lens) => {
    setDetail(id);
    const root = new THREE.Group();
    const places = Array.from({ length: 300 }, (_, i) => [10 * i, 0]);
    const near = copies(root, 'oak', 0, places).geometry;
    for (const level of [1, 2]) copies(root, 'oak', level, [[0, 0]], 0.001);
    showTreeLevels(findTrees(root), from(0), lens);
    return eastings(root, near).at(-1); // the farthest tree drawn in full
  };
  try {
    for (const id of ['phone', 'performance', 'balanced']) {
      assert.ok(QUALITY[id].treeLens > 1 && QUALITY[id].treeLens < 3, id);
      assert.equal(reachOf(id, 8), reachOf(id, QUALITY[id].treeLens), id);
      assert.ok(reachOf(id, 8) > reachOf(id, 1), `${id} still follows a lens a little`);
    }
    for (const id of ['high', 'best']) assert.ok(reachOf(id, 8) > 1.9 * reachOf(id, 4), id);
  } finally {
    Object.assign(DETAIL, kept);
  }
});

test('the near shadow maps draw only the trees near enough to shade anything in them, the picture draws them all', async () => {
  const { createSunShadow, drawSunMaps, setSunShadowLevel } = await import('../src/sunShadows.js');
  const { SunLight } = await import('three/examples/jsm/lights/SunLight.js');
  const root = new THREE.Group();
  const { geometry } = copies(root, 'oak', 0, [[900, 0], [10, 0], [600, 0], [20, 0]]); // one mesh, the far trees and the near ones mixed
  const woods = findTrees(root);
  const caster = createSunShadow(new THREE.Scene());
  setSunShadowLevel(caster, 'high'); // the near maps reach 120 m
  caster.shadow.map = { dispose() {}, scissor: new THREE.Vector4(), width: 4096, height: 2048 };
  let shaded = null;
  const cast = () => root.traverse((o) => { // as three.js does round each mesh it draws into a shadow map
    if (!o.isInstancedMesh || !o.visible) return;
    o.onBeforeShadow();
    shaded.push(...Array.from({ length: o.count }, (_, i) => o.instanceMatrix.array[i * 16 + 12]));
    o.onAfterShadow();
  });
  const inOrder = () => shaded.sort((a, b) => a - b);
  const renderer = { getRenderTarget: () => null, setRenderTarget() {}, render: cast };
  const nearMaps = () => { shaded = []; drawSunMaps(renderer, new THREE.PerspectiveCamera(), caster, 1); return inOrder(); };
  const farMap = () => { shaded = []; cast(); return inOrder(); };
  settle(woods, 0);
  assert.deepEqual(nearMaps(), [10, 20, 600, 900], 'all of them until a map has told how far it reaches');
  settle(woods, 3);
  assert.deepEqual(nearMaps(), [10, 20]);
  assert.deepEqual(farMap(), [10, 20, 600, 900], 'the far map draws them all');
  assert.deepEqual(eastings(root, geometry), [10, 20, 600, 900], 'and so does the picture');
  settle(woods, 600);
  assert.deepEqual(nearMaps(), [600], 'picked again once the camera has gone on');
});
