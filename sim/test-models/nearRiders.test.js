// The riders nearest the camera, drawn as full bodies (src/nearRiders.js), with the real models.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { clone } from 'three/examples/jsm/utils/SkeletonUtils.js';
import { movedOnly } from '../src/peopleBones.js';
import { CLEAR_M, createNearRiders, FITS_M, MOST_NEAR, NEAR_M } from '../src/nearRiders.js';

globalThis.self ??= globalThis; // which the loader looks for
/** A model without its pictures, which node cannot read. */
function load(name) {
  const bytes = readFileSync(new URL(`../../assets/people/${name}.glb`, import.meta.url));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'materials']) delete gltf[key];
  for (const mesh of gltf.meshes) for (const part of mesh.primitives) delete part.material;
  for (const list of ['extensionsUsed', 'extensionsRequired']) delete gltf[list];
  const json = Buffer.from(JSON.stringify(gltf).padEnd(Math.ceil((JSON.stringify(gltf).length + 8) / 4) * 4));
  const rest = bytes.subarray(20 + length);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(20 + json.length + rest.length, 8);
  head.writeUInt32LE(json.length, 12);
  head.write('JSON', 16);
  const whole = Buffer.concat([head, json, rest]);
  return new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length), '');
}
const [people, riders] = await Promise.all(['people', 'riders'].map(load));
const sitting = [];
riders.scene.traverse((o) => o.isMesh && o.name.startsWith('rider') && sitting.push({ name: o.name, geometry: o.geometry }));
function sitter(name, clip) {
  const found = people.animations.find((a) => a.name === `${name}_${clip}`);
  if (!found) return null;
  const obj = clone(people.scene.getObjectByName(name));
  const mixer = new THREE.AnimationMixer(obj);
  mixer.clipAction(found).play();
  return { obj, body: obj.getObjectByProperty('isSkinnedMesh', true), mixer, seconds: found.duration, moved: movedOnly(obj) };
}
const standing = { '': [], pole: [], up: [] };
riders.scene.traverse((o) => o.isMesh && o.name.startsWith('stander') && standing[o.name.slice(7).replace(/\d+$/, '')].push({ name: o.name, geometry: o.geometry, wrist: o.userData.wrist }));
const make = () => createNearRiders(new THREE.Scene(), sitting, sitter, new THREE.MeshStandardMaterial(), standing);

test('a full body sits where the thinned one does, far down the line too', () => {
  const near = make();
  const seat = new THREE.Matrix4().makeRotationY(0.7).setPosition(21000, 12, -18000);
  const corner = new THREE.Vector3();
  let checked = 0;
  for (const [person, { name, geometry }] of sitting.entries()) {
    near.begin();
    if (!near.offer(person, seat, 1.5)) continue;
    near.choose(() => assert.fail('the only one in reach is drawn in full'));
    near.end(0);
    const { body } = near.shown()[0];
    const full = new THREE.Box3();
    for (let i = 0; i < body.geometry.attributes.position.count; i++) full.expandByPoint(body.getVertexPosition(i, corner).applyMatrix4(body.matrixWorld).applyMatrix4(seat.clone().invert()));
    geometry.computeBoundingBox();
    const ahead = new THREE.Vector3(0, 0, CLEAR_M); // a full body sits CLEAR_M further from the seat's back
    for (const end of ['min', 'max']) assert.ok(full[end].distanceTo(geometry.boundingBox[end].clone().add(ahead)) < 0.05, `${name} ${end}: ${full[end].toArray()} against ${geometry.boundingBox[end].toArray()}`);
    checked++;
  }
  assert.ok(checked >= 10, `${checked} full bodies of ${sitting.length}`);
});

test('only the nearest few are full bodies, each person once', () => {
  const near = make();
  const seat = new THREE.Matrix4();
  near.begin();
  // offered the furthest first, as the seats of a car may come
  const usable = sitting.map((_, i) => i).filter((i) => near.offer(i, seat, 3.5 - 0.1 * i));
  assert.ok(usable.length > MOST_NEAR);
  assert.equal(near.offered, usable.length, 'riders.js keeps room for them all');
  const thinned = [];
  near.choose((person) => thinned.push(person));
  assert.equal(near.count, MOST_NEAR);
  assert.deepEqual(thinned.sort((a, b) => a - b), usable.slice(0, -MOST_NEAR), 'those further off stay thinned');
  near.begin();
  const [beside, behind] = [0, 2].map((x) => new THREE.Matrix4().makeTranslation(x, 0, 0));
  assert.ok(near.offer(usable[0], behind, 3));
  assert.ok(near.offer(usable[0], beside, 1));
  assert.ok(!near.offer(usable[1], seat, NEAR_M + 0.1), 'out of reach');
  const twins = [];
  near.choose((person, world) => twins.push([person, new THREE.Vector3().setFromMatrixPosition(world).x]));
  assert.deepEqual(twins, [[usable[0], 2]], 'of twins, the further one stays thinned');
  near.end(0);
  assert.equal(near.shown().length, 1);
  near.begin();
  near.end(1);
  assert.equal(near.shown().length, 0);
});

test('a standing rider near the camera is a full body too, where the thinned one stands, the hand where it holds on', () => {
  const near = make();
  const place = new THREE.Matrix4().makeRotationY(-2.1).setPosition(-15000, 30, 22000);
  const back = place.clone().invert();
  const corner = new THREE.Vector3();
  let checked = 0;
  for (const [kind, list] of Object.entries(standing)) {
    for (const [person, { name, geometry, wrist }] of list.entries()) {
      near.begin();
      assert.ok(near.offer(person, place, 1.2, kind), `${name} has a full body`);
      near.choose(() => assert.fail('the only one in reach is drawn in full'));
      near.end(0);
      const { body, obj } = near.shown()[0];
      const full = new THREE.Box3();
      for (let i = 0; i < body.geometry.attributes.position.count; i++) full.expandByPoint(body.getVertexPosition(i, corner).applyMatrix4(body.matrixWorld).applyMatrix4(back));
      geometry.computeBoundingBox();
      for (const end of ['min', 'max']) assert.ok(full[end].distanceTo(geometry.boundingBox[end]) < FITS_M, `${name} ${end}: ${full[end].toArray()} against ${geometry.boundingBox[end].toArray()}`);
      if (wrist) {
        // the hand bone at the origin, then put where the body is drawn
        const hand = obj.getObjectByName(`person${name.slice(-2)}_RightHand`).getWorldPosition(new THREE.Vector3());
        // skinned in the frame it was bound in (bindMatrixInverse), and drawn where body.matrixWorld puts it
        const drawn = hand.applyMatrix4(body.bindMatrixInverse).applyMatrix4(body.matrixWorld).applyMatrix4(back);
        assert.ok(drawn.distanceTo(new THREE.Vector3().fromArray(wrist)) < 0.03, `${name}'s wrist at ${drawn.toArray()}, held on at ${wrist}`);
      }
      checked++;
    }
  }
  assert.equal(checked, 48);
});

test('two standing hands free of one look are both full bodies: a boarder does not take a rider\'s', () => {
  const near = make();
  const person = standing[''].findIndex((_, i) => near.shiftOf('', i));
  assert.ok(person >= 0);
  const [beside, behind, third] = [0, 2, 3].map((x) => new THREE.Matrix4().makeTranslation(x, 0, 0));
  near.begin();
  for (const [where, far] of [[behind, 2.8], [beside, 0], [third, 3.5]]) assert.ok(near.offer(person, where, far, ''));
  const thinned = [];
  near.choose((_, world) => thinned.push(new THREE.Vector3().setFromMatrixPosition(world).x));
  assert.deepEqual(thinned, [3], 'the two nearest drawn in full, a third of that look thinned');
  near.end(0);
  assert.equal(near.shown().length, 2);
});
