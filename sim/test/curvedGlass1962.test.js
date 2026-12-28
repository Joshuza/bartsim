// saloonGlass.js: curved side panes look up their wall's mirror along their own reflected ray.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createSaloonGlass } from '../src/saloonGlass.js';

const glass = (name) => new THREE.MeshStandardMaterial({ name, transparent: true, roughness: 0.05 });

/** A car with a saloon 3 m wide and one flat side window in its left wall, at its own origin. */
function car() {
  const group = new THREE.Group();
  const saloon = Object.assign(new THREE.Mesh(new THREE.BoxGeometry(3, 2.4, 18).translate(0, 2.2, -11), new THREE.MeshStandardMaterial()), { name: 'saloon' });
  const pane = Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 0.8), glass('legacy_glass_side')), { name: 'windows_left' });
  pane.position.set(-1.5, 2.3, -8);
  pane.rotation.y = Math.PI / 2;
  group.add(saloon, pane);
  return group;
}

test('a side pane looks along its own reflected ray a saloon\'s width on, and a flat pane sees what the wall\'s plane shows', async () => {
  const { DETAIL, LEVELS } = await import('../src/qualityLevels.js');
  DETAIL.mirrorScale = LEVELS.high.mirrorScale;
  const scene = new THREE.Scene();
  const model = car();
  scene.add(model);
  scene.updateMatrixWorld();
  const saloonGlass = createSaloonGlass(scene, model);
  saloonGlass.addCar(model);
  model.position.set(300, 5, -900);
  model.rotation.y = 0.3;
  scene.updateMatrixWorld();
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, shadowMap: { autoUpdate: true }, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
    getDrawingBufferSize: (size) => size.set(2000, 1000), render() {},
  };
  saloonGlass.capture(renderer, model);
  const camera = new THREE.PerspectiveCamera(70, 2, 0.05, 1000);
  camera.position.copy(model.localToWorld(new THREE.Vector3(0.6, 2.2, -11)));
  camera.lookAt(model.localToWorld(new THREE.Vector3(-1.5, 2.2, -9)));
  camera.updateMatrixWorld();
  saloonGlass.mirror(renderer, camera);

  const side = scene.getObjectByName('saloon_glass').children.find((p) => p.material.defines?.SALOON_MIRROR !== undefined);
  const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader };
  side.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /uniform vec3 mirrorNormal/);
  assert.match(shader.fragmentShader, /reflect\( - viewDir, normal \) \* mirrorReachM/, 'each point looks along its own reflected ray');
  assert.match(shader.fragmentShader, /dot\( normal, mirrorNormal \)/, 'and the pane\'s edges, turned away from the wall, keep its plane');
  assert.equal(shader.uniforms.mirrorReachM.value, 3, 'the saloon\'s width');
  const intoCar = new THREE.Vector3(1, 0, 0).transformDirection(model.matrixWorld).transformDirection(camera.matrixWorldInverse);
  assert.ok(shader.uniforms.mirrorNormal.value.distanceTo(intoCar) < 1e-6, `the wall's normal in the camera's view: ${shader.uniforms.mirrorNormal.value.toArray()}`);

  // On a flat pane the ray's end is seen at the same place in the mirror's picture as the pane's own point.
  const fromView = shader.uniforms.mirrorFromView.value;
  const uvOf = (p) => { const v = new THREE.Vector4(p.x, p.y, p.z, 1).applyMatrix4(fromView); return new THREE.Vector2(v.x / v.w, v.y / v.w); };
  const onPane = model.localToWorld(new THREE.Vector3(-1.5, 2.4, -8.2)).applyMatrix4(camera.matrixWorldInverse);
  const ray = onPane.clone().normalize().reflect(shader.uniforms.mirrorNormal.value);
  const rayEnd = onPane.clone().addScaledVector(ray, shader.uniforms.mirrorReachM.value);
  assert.ok(uvOf(onPane).distanceTo(uvOf(rayEnd)) < 1e-6, `${uvOf(onPane).toArray()} against ${uvOf(rayEnd).toArray()}`);
});
