// A model's points leave the page's memory once the graphics card has them, and nothing reads them after that.
import { mock, test } from 'node:test';
import assert from 'node:assert/strict';
import { countingCanvas, readModelList } from '../test/modelPage.js';

const THREE = await import('three');
const { MODELS } = await import('../src/config.js');
const { emptyOnceSent, isEmptied } = await import('../src/freeArrays.js');
const { useFastRays } = await import('../src/fastRays.js');
const { createModels } = await import('../src/models.js');
const { bufferSteps, loadGltf } = await import('../src/scene.js');
useFastRays();

const listsOf = ({ geometry }) => [geometry.index, ...Object.values(geometry.attributes)].filter(Boolean).map((a) => a.data ?? a);
const meshesOf = (root) => { const all = []; root.traverse((o) => o.isMesh && all.push(o)); return all; };
const isLetGo = (list) => list.array.length === 0;
const newRenderer = (canvas) => new THREE.WebGLRenderer({ canvas });
const camera = () => new THREE.PerspectiveCamera(60, 1, 0.1, 10_000);

/** From here on, reading a number of an emptied list, or its size in bytes, fails the test. */
function forbid(root) {
  let forbidden = 0;
  for (const list of new Set(meshesOf(root).flatMap(listsOf))) {
    if (!isLetGo(list) || list.isForbidden) continue;
    list.isForbidden = true;
    forbidden += 1;
    list.array = new Proxy(list.array, {
      get(array, key) {
        if (key === 'length' || key === 'constructor') return array[key];
        throw new Error(`read ${String(key)} of a list that was let go`);
      },
    });
  }
  return forbidden;
}

/** Draw every mesh once, in sight or not, as scene.js prepare does. */
function drawAll(renderer, scene, view) {
  const hidden = [];
  scene.traverse((o) => { if (!o.visible) hidden.push(o); });
  const culled = meshesOf(scene).filter((o) => o.frustumCulled);
  for (const o of hidden) o.visible = true;
  for (const o of culled) o.frustumCulled = false;
  renderer.render(scene, view);
  for (const o of hidden) o.visible = false;
  for (const o of culled) o.frustumCulled = true;
}

/** Ask for the models round s until they have all come. */
async function arrive(models, s) {
  let calm = 0;
  while (calm < 30) {
    models.update(s, null, 1, false, true, true);
    await new Promise((resolve) => setTimeout(resolve, 2));
    calm = models.busy ? 0 : calm + 1;
  }
}

test('a list is emptied when it goes up, and only then; what the game reads or rewrites stays', async () => {
  const root = new THREE.Group();
  const wall = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2));
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(50, 50).rotateX(-Math.PI / 2));
  const steps = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
  steps.geometry.attributes.position.setUsage(THREE.DynamicDrawUsage);
  const lamps = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial(), 3);
  // The ground's places lie in one block of bytes with others, as GLTFLoader leaves them.
  const block = new Float32Array(1000);
  block.set(ground.geometry.attributes.position.array, 300);
  ground.geometry.setAttribute('position', new THREE.BufferAttribute(block.subarray(300, 312), 3));
  root.add(wall, ground, steps, lamps);
  const places = wall.geometry.attributes.position.array.byteLength;
  await emptyOnceSent(root, { ground: [ground] });
  assert.ok(meshesOf(root).flatMap(listsOf).every((list) => !isLetGo(list)), 'nothing has gone up yet');

  const { canvas, sent } = countingCanvas();
  const renderer = newRenderer(canvas);
  const scene = new THREE.Scene().add(root);
  scene.updateMatrixWorld(true);
  drawAll(renderer, scene, camera());
  assert.ok(sent.includes(places) && !sent.includes(0), 'the whole lists went up');
  assert.ok(listsOf(wall).every(isLetGo));
  assert.deepEqual([wall.geometry.index.count, wall.geometry.attributes.position.count], [36, 24], 'it still knows what to draw');
  assert.ok(!isLetGo(ground.geometry.attributes.position) && !isLetGo(ground.geometry.index) && !isLetGo(ground.geometry.attributes.normal));
  assert.equal(ground.geometry.attributes.position.array.buffer.byteLength, 48, 'the block it lay in can go');
  assert.ok(!isLetGo(steps.geometry.attributes.position) && lamps.instanceMatrix.array.length === 48);

  const before = sent.length;
  drawAll(renderer, scene, camera());
  assert.equal(sent.length, before, 'nothing is sent twice');

  const errors = mock.method(console, 'error', () => {});
  const down = new THREE.Raycaster(new THREE.Vector3(3, 9, 1), new THREE.Vector3(0, -1, 0));
  const met = down.intersectObjects([wall, ground], true);
  down.intersectObject(wall);
  assert.deepEqual([met.length, met[0].object, met[0].point.y], [1, ground, 0], 'the ground is still under the camera');
  assert.equal(errors.mock.callCount(), 1, 'a ray at an emptied model says so, once');
  errors.mock.restore();
});

test('sent list by list ahead of the first draw (scene.js bufferSteps), each still goes up whole', async () => {
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 600, 400));
  await emptyOnceSent(mesh);
  const sizes = listsOf(mesh).map((list) => list.array.byteLength);
  const { canvas, sent } = countingCanvas();
  const view = camera();
  view.position.z = 5;
  const renderer = newRenderer(canvas);
  const steps = bufferSteps(renderer, [mesh], view);
  assert.equal(steps.length, 3);
  for (const step of steps) step();
  assert.ok(isLetGo(mesh.geometry.attributes.position), 'gone before the mesh itself is drawn');
  renderer.render(new THREE.Scene().add(mesh), view);
  assert.ok(sizes.every((size) => sent.includes(size)) && !sent.includes(0));
  assert.ok(listsOf(mesh).every(isLetGo));
});

test('arrays=1 in the address keeps every list', async () => {
  const search = Object.getOwnPropertyDescriptor(globalThis.location, 'search');
  globalThis.location.search = '?arrays=1';
  try {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry());
    await emptyOnceSent(mesh);
    newRenderer(countingCanvas().canvas).render(new THREE.Scene().add(mesh), camera());
    assert.ok(listsOf(mesh).every((list) => !isLetGo(list)));
  } finally {
    Object.defineProperty(globalThis.location, 'search', search);
  }
});

for (const [place, s] of [['MacArthur', 25193], ['Embarcadero', 10215]]) {
  test(`${place}: a ride past reads no list that was let go, and a lost graphics context gets every model anew`, async () => {
    const showAheadM = MODELS.showAheadM;
    MODELS.showAheadM = 250; // the fewest files
    const scene = new THREE.Scene();
    const { canvas, sent, lose } = countingCanvas();
    const renderer = newRenderer(canvas);
    const view = camera();
    const errors = mock.method(console, 'error');
    const warnings = mock.method(console, 'warn', () => {}); // copies older than their model, on the working computer
    const asked = [];
    const near = (await readModelList()).filter((m) => !m.route || m.route === 'red');
    const models = createModels(scene, near, (entry, error) => assert.fail(`${entry.url}: ${error.stack}`), undefined, async (root) => {
      const box = new THREE.Box3().setFromObject(root);
      drawAll(renderer, new THREE.Scene().add(root), view); // as prepare: before the model is ready
      scene.add(root);
      assert.ok(new THREE.Box3().setFromObject(root).equals(box), 'the box round it is the same after');
    }, (url, tell) => (asked.push(url), loadGltf(url, tell)));
    try {
      await arrive(models, s);
      const first = [...asked];
      const lists = new Set(meshesOf(scene).flatMap(listsOf));
      const leftOver = [...lists].reduce((n, list) => n + list.array.byteLength, 0);
      const wentUp = sent.reduce((n, bytes) => n + bytes, 0);
      assert.ok(forbid(scene) > 100);
      assert.ok(leftOver < wentUp / 10, `${leftOver} of ${wentUp} bytes stay`);

      // Everything the game does with the models as the train goes by, in its order (game.js).
      const ray = new THREE.Raycaster();
      const corner = new THREE.Vector3();
      let overGround = 0;
      for (let at = s - 400; at <= s + 400; at += 100) {
        models.update(at, null, 1, false, true, true);
        view.position.set(0, 0, 0);
        const ground = models.ground();
        const mesh = ground[Math.abs(at / 100 | 0) % ground.length];
        if (mesh) { // over the middle of one of its triangles
          for (let k = 0; k < 3; k++) view.position.add(corner.fromBufferAttribute(mesh.geometry.attributes.position, mesh.geometry.index.getX(k)));
          view.position.divideScalar(3).applyMatrix4(mesh.matrixWorld);
        }
        view.position.y += 30;
        view.lookAt(view.position.x + 100, 0, view.position.z + at % 90);
        models.thinTrees(view.position);
        models.showStandIns(at % 200 ? 30 : 0);
        ray.set(view.position, new THREE.Vector3(0, -1, 0));
        overGround += ray.intersectObjects(ground, true).length;
        renderer.render(scene, view);
      }
      if (models.ground().length) assert.ok(overGround > 0, 'the outside camera finds the ground');

      // Lost: three.js forgets what the card had, and models.js asks for every file again.
      await arrive(models, s);
      const had = new Set(meshesOf(scene));
      asked.length = 0;
      lose();
      sent.length = 0;
      models.fetchAgain();
      const before = models.timeline.length;
      assert.equal(meshesOf(scene).length, 0, 'none is left to be drawn from an empty list');
      renderer.render(scene, view);
      await arrive(models, s);
      renderer.render(scene, view);
      assert.deepEqual(first.filter((url) => !asked.includes(url)), [], 'every file is back');
      const letGo = models.timeline.slice(before).filter(({ event }) => event === 'unload').length; // made ready early
      assert.equal(models.loaded, asked.length - letGo);
      assert.ok(meshesOf(scene).every((mesh) => !had.has(mesh)));
      assert.ok(!sent.includes(0), 'no list went up empty');
      assert.ok(sent.reduce((n, bytes) => n + bytes, 0) >= wentUp * 0.9, 'as much went up as the first time');
      assert.deepEqual(errors.mock.calls.map(({ arguments: said }) => said.map(String).join(' ')), []);
      assert.ok(meshesOf(scene).some(({ geometry }) => isEmptied(geometry)));
    } finally {
      errors.mock.restore();
      warnings.mock.restore();
      MODELS.showAheadM = showAheadM;
    }
  });
}
