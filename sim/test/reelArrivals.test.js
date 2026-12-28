// The check on a filmed shot (scripts/reel-page.js watchArrivals): what newly turns up in the picture.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { watchArrivals } from '../scripts/reel-page.js';

/** Just enough of a page: a scene drawn into a picture two pixels wide, where a mesh with userData.pixel lights that pixel. */
function fakePage() {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.1, 10000);
  camera.updateMatrixWorld();
  const view = { width: 2, height: 1, pixels: new Uint8ClampedArray(8) };
  const draw = () => {
    view.pixels.fill(0);
    scene.traverseVisible((o) => o.isMesh && o.layers.test(camera.layers) && o.userData.pixel !== undefined && (view.pixels[o.userData.pixel * 4] = 255));
  };
  const renderer = { info: { memory: { textures: 0, geometries: 0 } }, properties: { get: () => ({}) }, getContext: () => ({ createTexture: () => ({}) }) };
  globalThis.window = { bartsim: { scene, cameras: { camera }, renderer, models: { timeline: [] } }, reel: { step: draw } };
  globalThis.document = {
    getElementById: () => view,
    createElement: () => {
      const copy = {};
      copy.getContext = () => ({ drawImage: (from) => (copy.pixels = from.pixels.slice()), getImageData: () => ({ data: copy.pixels }) });
      return copy;
    },
  };
  /** A metre box 10 m ahead of the camera, well inside its view. */
  const add = (name, pixel) => {
    const box = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial());
    Object.assign(box, { name }).position.set(0, 0, -10);
    box.userData.pixel = pixel;
    scene.add(box);
    scene.updateMatrixWorld();
  };
  return { add, draw };
}

test('a train that comes into view behind a wall or too far off to show is no arrival; one that shows is', () => {
  const page = fakePage();
  watchArrivals();
  page.add('far_train'); // in the camera's view, but it draws no pixel
  page.draw();
  assert.deepEqual(window.reel.look(), []);
  page.add('near_train', 1);
  page.draw();
  const found = window.reel.look();
  assert.equal(found.length, 1);
  assert.match(found[0], /^near_train, \d+ px$/);
});
