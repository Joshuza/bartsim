// The sun stays out of SFO's hall (src/stationShade.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { hallPoint, inHall } from '../src/sfoHall.js';
import { hallShade } from '../src/stationShade.js';

const box = hallShade();
/** What the shadow maps would find between a point and the sun: they draw the back of each face. */
function shaded(s, l, up, sun) {
  const at = hallPoint(s, l);
  at.y += up;
  const ray = new THREE.Raycaster(at, new THREE.Vector3(...sun).normalize());
  ray.layers.enableAll();
  const mesh = new THREE.Mesh(box.geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
  mesh.matrixWorld.copy(box.matrixWorld);
  // seen from the sun, a face turned with its back to it: its outward normal points along the ray's own way out
  return ray.intersectObject(mesh).some(({ face }) => {
    const normal = face.normal.clone();
    const { a, b, c } = face;
    const p = [a, b, c].map((i) => new THREE.Vector3().fromBufferAttribute(box.geometry.attributes.position, i));
    normal.crossVectors(p[1].sub(p[0]), p[2].sub(p[0])).transformDirection(box.matrixWorld);
    return normal.dot(ray.ray.direction) < 0;
  });
}
const SUNS = [[0.8, 0.25, 0.6], [0, 0.5, 1], [-0.9, 0.05, 0.4], [0.2, 1, 0.1]]; // morning, noon, sunset, overhead

test('no sun lands inside the hall, at any hour', () => {
  for (const sun of SUNS) for (const [s, l, up] of [[-15681.45, 0, 1], [-15675, 3, 0], [-15660, -10, 2], [-15640, 5, 0], [-15500, 0, 0], [-15430, -8, 3]]) {
    assert.ok(shaded(s, l, up, sun), `${s}, ${l} under ${sun}`);
  }
});

test('the outer walls and the ground beside them keep their sun', () => {
  assert.ok(!shaded(-15560, 11.6, 2, [0, 0.5, 1]), 'the wall on the south side at noon');
  assert.ok(!shaded(-15560, 0, 6.3, [0, 0.5, 1]), 'the top of the roof');
});

test('it is only for the shadow maps', () => {
  assert.ok(box.castShadow);
  assert.ok(!box.layers.test(new THREE.PerspectiveCamera().layers), 'no camera draws it');
});

test('inHall knows the hall from the open line and the airport round it', () => {
  const at = (s, l, up) => { const p = hallPoint(s, l); p.y += up; return inHall(p); };
  assert.ok(at(-15660, 0, 1) && at(-15430, -8, 3) && at(-15500, 9, 2) && at(-15550, 0, -1.6));
  assert.ok(!at(-15400, 0, 1) && !at(-15550, 14, 1) && !at(-15550, 0, 7) && !at(-15700, 0, 1));
});
