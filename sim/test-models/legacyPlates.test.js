// The number plates over the end doors inside the legacy cars: on the bare wall between the door's frame and the ceiling.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

globalThis.self ??= globalThis; // which the loader looks for
const { addNumberPlates } = await import('../src/carNumbers.js');

/** A car model without its pictures, which node cannot read. */
function load(name) {
  const bytes = readFileSync(new URL(`../../assets/train/${name}.glb`, import.meta.url));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'samplers', 'extensionsUsed', 'extensionsRequired']) delete gltf[key];
  gltf.materials = gltf.materials.map(({ name: label }) => ({ name: label, doubleSided: true }));
  const text = JSON.stringify(gltf);
  const json = Buffer.from(text.padEnd(Math.ceil((text.length + 8) / 4) * 4));
  const rest = bytes.subarray(20 + length);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  [2, 20 + json.length + rest.length, json.length].forEach((v, i) => head.writeUInt32LE(v, 4 + 4 * i));
  head.write('JSON', 16);
  const whole = Buffer.concat([head, json, rest]);
  return new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length), '');
}

const CLEAR_M = 0.015; // bare wall left round the plate

for (const [kind, ends] of [['a', 1], ['b', 2], ['c', 1]]) {
  test(`legacy ${kind} car: each plate lies on the bare wall over a plain end's door, clear of its frame and the ceiling`, async () => {
    const { scene } = await load(`legacy_${kind}_car`);
    scene.updateMatrixWorld(true);
    const walls = [];
    scene.traverse((o) => o.isMesh && walls.push(o));
    assert.equal(addNumberPlates(scene, kind), ends);
    const { position, normal } = scene.getObjectByName('inside_number_panels').geometry.attributes;
    for (let first = 0; first < position.count; first += 4) {
      const box = new THREE.Box3().setFromPoints([0, 1, 2, 3].map((k) => new THREE.Vector3().fromBufferAttribute(position, first + k)));
      const facing = normal.getZ(first);
      const toWall = new THREE.Vector3(0, 0, -facing);
      for (const x of [box.min.x - CLEAR_M, 0, box.max.x + CLEAR_M]) {
        for (const y of [box.min.y - CLEAR_M, box.max.y + CLEAR_M]) {
          const eye = new THREE.Vector3(x, y, box.min.z + facing * 0.5);
          const [hit] = new THREE.Raycaster(eye, toWall).intersectObjects(walls, false);
          const behindMm = (hit.distance - 0.5) * 1000;
          assert.ok(behindMm > 2 && behindMm < 4, `the wall is ${behindMm.toFixed(1)} mm behind the plate at x ${x.toFixed(3)}, y ${y.toFixed(3)} (${hit.object.name})`);
        }
      }
    }
  });
}
