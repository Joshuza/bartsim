// The dirt on the car sides: every car has its own, and it stays with the car (no stain in the same place on each).
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { batchCar } from '../src/carBatch.js';
import { addCarDirt, isCarSide } from '../src/carDirt.js';

const SIDE = 'fotf_livery';
const camera = new THREE.PerspectiveCamera();

/** A car of one side panel and one door leaf, both of steel. */
function model() {
  const steel = new THREE.MeshStandardMaterial({ name: SIDE });
  const box = (x) => new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1).translate(x, 0, 0), steel);
  const leaf = Object.assign(new THREE.Group(), { name: 'door_left_1a' });
  leaf.add(box(2));
  const car = new THREE.Group().add(box(0), leaf);
  return { car, clip: new THREE.AnimationClip('door_open_left', 1, [new THREE.VectorKeyframeTrack('door_left_1a.position', [0, 1], [0, 0, 0, 1, 0, 0])]) };
}

test('every car has dirt of its own, on its body and its doors alike, and keeps it as others come and go', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const batch = batchCar(scene, car, [clip]);
  const [a, b] = [batch.copy(), batch.copy()];
  scene.add(car, a, b);
  const frame = () => {
    scene.updateMatrixWorld(true);
    scene.onBeforeRender(null, scene, camera);
    return batch.drawn.map((mesh) => [...mesh.geometry.attributes.carSeed.array.slice(0, mesh.count)]);
  };
  const [body, moving, shut] = frame();
  assert.equal(new Set(body).size, 3, 'three cars, three numbers');
  assert.deepEqual(shut, body);
  assert.deepEqual(moving, []);

  a.visible = false;
  b.userData.doorsAtRest = false;
  const after = frame();
  assert.deepEqual(after, [[body[0], body[2]], [body[2]], [body[0]]], 'b keeps its number in another place in the list, and on its open door');
});

test('only the Fleet of the Future sides are dirtied', () => {
  assert.ok(isCarSide({ name: SIDE }));
  for (const name of ['legacy_livery', 'fotf_glass_side', 'fotf_roof', undefined]) assert.ok(!isCarSide({ name }), String(name));
});

test('the dirt finds its places in the shaders of three.js', () => {
  const material = new THREE.MeshStandardMaterial({ name: SIDE });
  addCarDirt(material);
  const { vertexShader, fragmentShader } = THREE.ShaderLib.physical;
  const shader = { vertexShader, fragmentShader };
  material.onBeforeCompile(shader);
  assert.match(shader.vertexShader, /vCarSeed = carSeed/);
  assert.match(shader.fragmentShader, /float dirtLine/);
  assert.match(shader.fragmentShader, /diffuseColor\.rgb \*= mix/);
  // GLSL leaves smoothstep undefined when its first edge is not the lower one: the dirt came out as nothing on this Mac.
  for (const [, low, high] of shader.fragmentShader.matchAll(/smoothstep\( ([\d.]+), ([\d.]+),/g)) assert.ok(Number(low) < Number(high), `${low} < ${high}`);
  assert.doesNotMatch(shader.fragmentShader, /smoothstep\( from \+/);
});
