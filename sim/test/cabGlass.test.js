// What the cab's windows mirror (src/cabGlass.js). Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { createCabGlass } from '../src/cabGlass.js';

// A renderer that draws nothing: enough for capture() to run through in node.
const settings = { autoClear: true, toneMapping: 0, xr: { enabled: false }, coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, getClearColor: (c) => c, getClearAlpha: () => 1 };
const renderer = new Proxy(settings, { get: (o, name) => (name in o ? o[name] : () => undefined) });

test('the mirrored cab turns with the train, not with the compass', () => {
  const car = new THREE.Group();
  const exterior = new THREE.Group();
  const interior = new THREE.Group();
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ name: 'fotf_glass_clear' }));
  pane.name = 'windshield_glass_left';
  exterior.add(pane);
  car.add(exterior, interior);
  const scene = new THREE.Scene();
  scene.add(car);
  car.rotation.set(0.02, 0.44, 0); // on a grade, as the train stands while the loading screen is up
  scene.updateMatrixWorld(true);

  const glass = createCabGlass(exterior);
  car.add(glass.group);
  glass.light(1);
  glass.capture(renderer, scene, interior);
  const atCapture = car.matrixWorld.clone();

  const extinguisher = new THREE.Vector3(1.96, -0.6, -1.47).normalize(); // from the operator's eye, in the car
  for (const [pitch, heading] of [[0.02, 0.44], [-0.01, 1.87], [0, -1.27]]) {
    car.rotation.set(pitch, heading, 0);
    scene.updateMatrixWorld(true);
    glass.light(1);
    // three.js looks a world direction up in the picture turned by the transpose of this (WebGLMaterials.js).
    const { envMapRotation } = glass.group.children[0].material;
    const lookedUp = extinguisher.clone().transformDirection(car.matrixWorld).applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(envMapRotation).transpose());
    assert.ok(lookedUp.distanceTo(extinguisher.clone().transformDirection(atCapture)) < 1e-6, `heading ${heading}: the glass mirrors another part of the cab`);
  }
});

test('the cab wiper is drawn after the rain on the glass, so no drop shows on its blade or arm', async () => {
  const { drawOverGlass } = await import('../src/cabRain.js');
  const shared = new THREE.MeshStandardMaterial({ name: 'cab_dark' });
  const wiper = new THREE.Mesh(new THREE.BoxGeometry(1, 0.05, 0.02), shared);
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(2, 1), new THREE.MeshStandardMaterial({ transparent: true, depthWrite: false }));
  drawOverGlass(wiper, glass);
  assert.ok(wiper.material.transparent, 'in the see-through pass, which comes after solid things');
  assert.equal(wiper.material.opacity, 1);
  assert.ok(wiper.renderOrder > glass.renderOrder, 'after the glass');
  assert.notEqual(wiper.material, shared);
  assert.equal(shared.transparent, false, 'other parts that share its material stay as they were');
});

test('a cab picture taken again, after a lost graphics context, lets the one before go', () => {
  const exterior = new THREE.Group();
  const interior = new THREE.Group();
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ name: 'fotf_glass_clear' }));
  pane.name = 'windshield_glass_left';
  exterior.add(pane);
  const scene = new THREE.Scene();
  scene.add(exterior, interior);
  const glass = createCabGlass(exterior);
  glass.capture(renderer, scene, interior);
  const first = glass.material.envMap;
  let freed = false;
  first.addEventListener('dispose', () => (freed = true));
  glass.capture(renderer, scene, interior);
  assert.notEqual(glass.material.envMap, first);
  assert.ok(freed);
});

test('the cab panes leave the mark of the floor behind them (placeLight.js KEEPS_ALPHA)', () => {
  const exterior = new THREE.Group();
  new THREE.Group().add(exterior);
  exterior.add(Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ name: 'fotf_glass_clear' })), { name: 'windshield_glass_left' }));
  const { material } = createCabGlass(exterior);
  assert.deepEqual([material.blending, material.blendSrc, material.blendDst, material.blendSrcAlpha, material.blendDstAlpha], [THREE.CustomBlending, THREE.SrcAlphaFactor, THREE.OneMinusSrcAlphaFactor, THREE.ZeroFactor, THREE.OneFactor]);
});

test('taken again in the Outside view, which hides the cab, the picture still shows the cab', () => {
  const exterior = new THREE.Group();
  const interior = new THREE.Group();
  exterior.add(Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ name: 'fotf_glass_clear' })), { name: 'windshield_glass_left' }));
  const scene = new THREE.Scene();
  scene.add(exterior, interior);
  const glass = createCabGlass(exterior);
  interior.visible = false; // car.js setMode
  const shown = [];
  const watching = new Proxy(settings, { get: (o, name) => (name === 'render' ? (drawn) => drawn === scene && shown.push(interior.visible) : name in o ? o[name] : () => undefined) });
  glass.capture(watching, scene, interior);
  assert.deepEqual(shown, Array(6).fill(true));
  assert.equal(interior.visible, false, 'and it is hidden again after');
});
