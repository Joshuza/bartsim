// Tests for the quick rays (src/fastRays.js): once a mesh's tree is built, a ray meets the same
// faces as three.js's own test. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';

// The worker runs on this thread here, answering a moment later as a real one would.
globalThis.self = {};
await import('../src/fastRays.worker.js');
globalThis.Worker = class {
  postMessage(data) {
    self.postMessage = (answer) => setImmediate(() => this.onmessage({ data: answer }));
    self.onmessage({ data });
  }
};
const { useFastRays } = await import('../src/fastRays.js');

/** A bumpy ball with its positions packed as the optimized models have them: 16-bit, normalized, interleaved. */
function packedBall() {
  const ball = new THREE.SphereGeometry(0.9, 40, 30);
  const { count } = ball.attributes.position;
  const packed = new Int16Array(count * 4);
  for (let i = 0; i < count; i++) for (let k = 0; k < 3; k++) packed[i * 4 + k] = Math.round(ball.attributes.position.array[i * 3 + k] * (i % 7 ? 1 : 0.9) * 32767);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(packed, 4), 3, 0, true));
  geometry.setIndex(ball.index);
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial());
  mesh.position.set(10, 2, -5);
  mesh.scale.setScalar(3);
  mesh.updateMatrixWorld();
  return mesh;
}

test('rays through the tree meet the same faces as the plain ones', async () => {
  const mesh = packedBall();
  const rays = Array.from({ length: 40 }, (_, i) => {
    const from = new THREE.Vector3(10 + 8 * Math.cos(i), 2 + (i % 5) - 2, -5 + 8 * Math.sin(i));
    return new THREE.Raycaster(from, new THREE.Vector3(10 + (i % 3) * 0.7, 2, -5).sub(from).normalize());
  });
  const plain = rays.map((r) => r.intersectObject(mesh)[0]?.distance ?? null);
  assert.ok(plain.some((d) => d) && mesh.geometry.boundsTree === undefined);
  useFastRays();
  assert.equal(rays[0].intersectObject(mesh)[0].distance, plain[0], 'the first ray is right at once');
  await new Promise(setImmediate);
  assert.ok(mesh.geometry.boundsTree, 'the tree has arrived');
  rays.forEach((ray, i) => {
    ray.firstHitOnly = true;
    const hit = ray.intersectObject(mesh)[0];
    assert.ok(plain[i] === null ? !hit : Math.abs(hit.distance - plain[i]) < 1e-4, `ray ${i}`);
    if (hit) assert.ok(hit.face.normal.length() > 0.99);
  });
});

test('a ray past a long thin mesh does not have a tree built for it', async () => {
  // A platform edge 200 m long: the ball round it holds the whole station, the box round it only the edge.
  const edge = () => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(200, 0.5, 0.5, 100, 1, 1), new THREE.MeshBasicMaterial());
    mesh.updateMatrixWorld();
    return mesh;
  };
  const under = edge();
  const beside = edge();
  const below = edge();
  beside.position.z = 6;
  beside.updateMatrixWorld();
  below.position.y = -10;
  below.updateMatrixWorld();
  const ray = new THREE.Raycaster(new THREE.Vector3(20, 2, 0), new THREE.Vector3(0, -1, 0), 0, 3);
  assert.equal(ray.intersectObjects([under, beside, below], false)[0].object, under);
  await new Promise(setImmediate);
  assert.ok(under.geometry.boundsTree, 'the mesh under the ray gets its tree');
  assert.equal(beside.geometry.boundsTree, undefined, 'the one beside it does not');
  assert.equal(below.geometry.boundsTree, undefined, 'nor the one out of reach');
  const inside = edge(); // a ray that starts inside the box is still tested
  inside.material.side = THREE.DoubleSide;
  ray.set(new THREE.Vector3(20.5, 0, 0), new THREE.Vector3(0, -1, 0));
  assert.equal(ray.intersectObject(inside, false).length > 0, true);
});
