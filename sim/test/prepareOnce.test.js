// A model is made ready to draw by its own prepare() (scene.js), and its decoded pictures are closed after that (textures.js
// closePictures). Preparing the whole scene at the same time took the same pictures onto its own list, and sent them to the
// graphics card after they were closed: "The source data has been detached", and a surface stays blank.
//   cd sim && npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';

globalThis.window = { location: { search: '', href: 'http://localhost/' } }; // scene.js reads it as it loads
const { countingCanvas } = await import('./modelPage.js');
const { createScene, lightsOf, outOfSight, toPrepare } = await import('../src/scene.js');

const model = () => {
  const map = new THREE.Texture({ width: 4, height: 4 });
  const root = new THREE.Group();
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ map })));
  return { root, map };
};

test('the whole scene passes over a model that is being prepared by itself, or was before', () => {
  const [waiting, underWay, done] = [model(), model(), model()];
  underWay.root.userData.preparing = true;
  done.root.userData.prepared = true;
  const scene = new THREE.Scene().add(waiting.root, underWay.root, done.root);
  const { images, meshes } = toPrepare(scene);
  assert.deepEqual([...images.values()], [waiting.map]);
  assert.equal(meshes.length, 1);
  assert.deepEqual([...toPrepare(underWay.root).images.values()], [underWay.map], 'its own prepare() still takes it');
});

test('nothing is drawn while its shaders are being built, whoever shows it', () => {
  const [plain, casting] = [new THREE.Mesh(), new THREE.Mesh()];
  casting.layers.enable(29);
  const eye = new THREE.Layers();
  const back = outOfSight([plain, casting]);
  plain.visible = casting.visible = true; // as carBatch.js and models.js set it in every frame
  assert.ok(![plain, casting].some((mesh) => mesh.layers.test(eye)), 'drawn now, the frame would wait for the shaders');
  assert.equal(casting.layers.isEnabled(29), false, 'nor in the shadow maps');
  back();
  assert.deepEqual([plain.layers.mask, casting.layers.mask], [1, 1 + 2 ** 29]);
  const source = readFileSync(new URL('../src/scene.js', import.meta.url), 'utf8');
  assert.match(source, /const back = root\.isScene \? \(\) => \{\} : outOfSight\(meshes\);[^\n]*\n\s*try \{\s*await compiled;\s*\} finally \{\s*back\(\);/);
});

test('prepare() marks its model before it first waits, and takes the mark off however it ends', () => {
  const source = readFileSync(new URL('../src/scene.js', import.meta.url), 'utf8');
  const prepare = source.slice(source.indexOf('async prepare(root, onProgress)'));
  const marked = prepare.indexOf('root.userData.preparing = true;');
  assert.ok(marked > 0 && marked < prepare.indexOf('await '), 'marked first');
  assert.match(prepare, /finally \{\s*root\.userData\.preparing = false;/);
});

test("the lights are found without walking the models and the people's bones", () => {
  const [sun, headlight] = [new THREE.DirectionalLight(), new THREE.SpotLight()];
  const { root } = model();
  root.userData.prepared = true;
  Object.defineProperty(root, 'children', { get: () => assert.fail('walked a model') });
  const bone = new THREE.Bone();
  Object.defineProperty(bone, 'children', { get: () => assert.fail('walked a bone') });
  const scene = new THREE.Scene();
  scene.children.push(root, sun, new THREE.Group().add(headlight), bone);
  scene.userData.prepared = true; // the whole scene was, behind the loading screen
  assert.deepEqual(lightsOf(scene), [sun, headlight]);
});

test('nothing is sent or drawn in the frame that starts the shaders, when that took its share', async () => {
  Object.assign(globalThis.window, { innerWidth: 8, innerHeight: 8, devicePixelRatio: 1, addEventListener() {} });
  const stage = createScene(countingCanvas().canvas, new THREE.PerspectiveCamera(), new THREE.Group());
  stage.setLoadingScreen(false);
  const { root } = model();
  stage.scene.add(root);
  const events = [];
  const draw = globalThis.requestAnimationFrame;
  globalThis.requestAnimationFrame = (frame) => setImmediate(() => (events.push('frame'), frame(0)));
  stage.renderer.compileAsync = () => {
    for (const until = performance.now() + 8; performance.now() < until; );
    events.push('shaders');
    return Promise.resolve(); // all built before, as at a second station
  };
  stage.renderer.initTexture = () => events.push('picture');
  stage.renderer.render = () => events.push('drawn');
  try {
    await stage.prepare(root);
  } finally {
    globalThis.requestAnimationFrame = draw;
  }
  const [frame, picture] = ['frame', 'picture'].map((event) => events.indexOf(event));
  assert.ok(events[0] === 'shaders' && frame > 0 && frame < picture, `${events}`);
});

test('the points of a big mesh go to the graphics card a list at a time, and the mesh is left as it was', async () => {
  const { bufferSteps } = await import('../src/scene.js');
  const shape = (corners) => {
    const geometry = new THREE.BufferGeometry();
    for (const name of ['position', 'normal']) geometry.setAttribute(name, new THREE.BufferAttribute(new Float32Array(corners * 3), 3));
    return geometry;
  };
  const [houses, bench] = [shape(300_000), shape(100)];
  const whole = houses.attributes;
  const sent = [];
  const renderer = { render: (stage) => sent.push(...stage.children.map(({ geometry, material }) => [geometry === houses, material.visible, ...Object.keys(geometry.attributes)])) };
  const steps = bufferSteps(renderer, [new THREE.Mesh(houses), new THREE.Mesh(houses), new THREE.Mesh(bench)], new THREE.PerspectiveCamera());
  for (const step of steps) step();
  assert.deepEqual(sent, [[true, false, 'position'], [true, false, 'normal']], 'once each, none for a small mesh, and nothing drawn');
  assert.equal(houses.attributes, whole);
});
