// The number plates inside the new cars: brushed metal on the green wall between the amber sign and the door
// header, on both end walls of an E car and on a D car's saloon end, centred, facing into the saloon, clear of the sign and
// the door frame, and each car copy's own number on them, with that end's letter.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

globalThis.self ??= globalThis; // which the loader looks for
const drawn = [];
/** A 2D canvas that records what is written on it. */
globalThis.document = {
  createElement: () => {
    const canvas = { width: 0, height: 0 };
    canvas.getContext = () => ({
      measureText: () => ({ width: 10 }), save() {}, restore() {}, translate() {}, scale() {}, fillRect() {}, strokeRect() {},
      fillText: (words) => drawn.push(words),
      getImageData: (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
    });
    return canvas;
  },
};
const { addNumberPlates, numberCar } = await import('../src/carNumbers.js');
const { createCarDoors, setSaloonReach } = await import('../src/doors.js');

/** A car model without its pictures, which node cannot read (as wiperModel.test.js). */
function load(name) {
  const bytes = readFileSync(new URL(`../../assets/train/${name}_car.glb`, import.meta.url));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'samplers']) delete gltf[key];
  for (const material of gltf.materials ?? []) {
    for (const key of Object.keys(material)) if (/Texture$/.test(key)) delete material[key];
    for (const key of Object.keys(material.pbrMetallicRoughness ?? {})) if (/Texture$/.test(key)) delete material.pbrMetallicRoughness[key];
    delete material.extensions;
  }
  for (const list of ['extensionsUsed', 'extensionsRequired']) delete gltf[list];
  const text = JSON.stringify(gltf);
  const json = Buffer.from(text.padEnd(Math.ceil((text.length + 8) / 4) * 4));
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

/** Each plate of a model: its middle, the way it faces, its size and the rows of the picture it shows. */
function platesOf(model) {
  const mesh = model.getObjectByName('inside_number_panels');
  if (!mesh) return [];
  const { position, normal, uv } = mesh.geometry.attributes;
  const plates = [];
  for (let first = 0; first < position.count; first += 4) {
    const corners = [0, 1, 2, 3].map((k) => new THREE.Vector3().fromBufferAttribute(position, first + k));
    const box = new THREE.Box3().setFromPoints(corners);
    const vs = [0, 1, 2, 3].map((k) => uv.getY(first + k));
    plates.push({ middle: box.getCenter(new THREE.Vector3()), size: box.getSize(new THREE.Vector3()), facing: normal.getZ(first), rows: [Math.min(...vs), Math.max(...vs)] });
  }
  return plates;
}

const SIGN_BOTTOM_M = 2.862; // the signs' lit cards' lower edge in both models (carNumbers.js SIGN)
const PLATE_OFF_WALL_M = 0.003; // carNumbers.js PLATE.offWallM

test('an E car has a plate at each end, a D car one at its saloon end, each under its sign and facing into the saloon', async () => {
  // Arrange
  const [d, e] = await Promise.all([load('fotf_d'), load('fotf_e')]);

  // Act
  const counts = [addNumberPlates(d.scene, 'd'), addNumberPlates(e.scene, 'e')];
  const [dPlates, ePlates] = [platesOf(d.scene), platesOf(e.scene)];

  // Assert
  assert.deepEqual(counts, [1, 2]);
  const [eFront, eRear] = ePlates;
  assert.ok(eFront.middle.z > -1.5 && eFront.facing === -1, `the E car's front plate at z ${eFront.middle.z.toFixed(3)}, facing ${eFront.facing}`);
  assert.ok(eRear.middle.z < -20 && eRear.facing === 1, `the E car's rear plate at z ${eRear.middle.z.toFixed(3)}`);
  assert.deepEqual([eFront.rows, eRear.rows], [[0, 0.5], [0.5, 1]], 'Y at the front, X at the rear');
  assert.ok(dPlates[0].middle.z < -19.5 && dPlates[0].facing === 1, `the D car's plate at z ${dPlates[0].middle.z.toFixed(3)}, at its saloon end`);
  assert.deepEqual(dPlates[0].rows, [0.5, 1], "the D car's saloon end is its X end");
  for (const plate of [...ePlates, ...dPlates]) {
    assert.ok(Math.abs(plate.middle.x) < 0.001, 'centred under the sign');
    assert.ok(Math.abs(plate.middle.y + plate.size.y / 2 - (SIGN_BOTTOM_M - 0.011)) < 0.001, "its top 4 mm under the sign's frame");
    assert.deepEqual([+plate.size.x.toFixed(3), +plate.size.y.toFixed(3)], [0.165, 0.048], 'the size measured in the photos');
  }
});

test('each car copy draws its own number on its metal plates, with the end letters', async () => {
  // Arrange
  const { scene } = await load('fotf_e');
  addNumberPlates(scene, 'e');
  const [one, two] = [scene.clone(), scene.clone()];
  drawn.length = 0;

  // Act
  numberCar(one, 'e', 4015);
  numberCar(two, 'e', 4016);

  // Assert
  const [a, b] = [one, two].map((car) => car.getObjectByName('inside_number_panels').material);
  assert.notEqual(a, b, 'a material of its own on each copy');
  assert.equal(a.map.userData.number, 4015);
  assert.equal(b.map.userData.number, 4016);
  assert.ok(/^fotf_saloon_steel/.test(a.name), 'named as the saloon steel, so it mirrors the saloon as the poles do (carBatch.js)');
  assert.ok(a.metalness >= 0.7 && a.roughness > 0.3 && a.roughness < 0.6, 'metal with a soft sheen');
  assert.ok(!a.emissiveMap && a.emissive.getHex() === 0, 'it gives off no light of its own');
  assert.ok(['Y', 'X'].every((letter) => drawn.includes(letter)), 'both end letters are drawn');
});

test('a kind of car without plates and a model without both signs get none', async () => {
  const { scene } = await load('fotf_e');
  assert.equal(addNumberPlates(scene, 'none'), 0); // the legacy cars have their own (legacyPlates.test.js)
  assert.equal(addNumberPlates(new THREE.Group(), 'e'), 0);
  assert.equal(scene.getObjectByName('inside_number_panels'), undefined);
});

test('a model with no signs takes its plates where it is told, facing the way given', () => {
  // Arrange
  const model = new THREE.Group();
  model.add(Object.assign(new THREE.Group(), { name: 'saloon' }));

  // Act
  const count = addNumberPlates(model, 'b', [{ end: 'X', middle: [0.1, 2.5, -20], facing: 1, widthM: 0.2, heightM: 0.08 }]);

  // Assert
  const [plate] = platesOf(model);
  assert.equal(count, 1);
  assert.deepEqual(plate.middle.toArray().map((v) => +v.toFixed(3)), [0.1, 2.5, -20]);
  assert.deepEqual([+plate.size.x.toFixed(3), +plate.size.y.toFixed(3), plate.facing, plate.rows], [0.2, 0.08, 1, [0.5, 1]]);
});

test('the plates are drawn only near the camera, even where the saloon is drawn much further (High)', async () => {
  // Arrange
  const { scene } = await load('fotf_e');
  addNumberPlates(scene, 'e');
  const car = scene.clone();
  const plates = car.getObjectByName('inside_number_panels');
  const doors = createCarDoors(car, []);
  const camera = new THREE.Vector3();
  const seen = (z) => {
    car.position.set(0, 0, z);
    car.updateMatrixWorld();
    doors.update(0, camera);
    return [car.getObjectByName('saloon').visible, plates.visible];
  };

  try {
    // Act
    setSaloonReach('high');
    const [near, far] = [seen(30), seen(200)];

    // Assert
    assert.deepEqual(near, [true, true]);
    assert.deepEqual(far, [true, false], 'the saloon 200 m off is drawn on High, its plates are not');
  } finally {
    setSaloonReach('balanced');
  }
});

/** Each plate's rectangle against every triangle of the saloon that stands out from the wall behind it. */
function clearance(model, plate) {
  const wall = plate.middle.z - plate.facing * PLATE_OFF_WALL_M;
  const [left, right] = [plate.middle.x - plate.size.x / 2, plate.middle.x + plate.size.x / 2];
  const [bottom, top] = [plate.middle.y - plate.size.y / 2, plate.middle.y + plate.size.y / 2];
  const found = { clashes: [], below: Infinity, above: Infinity };
  const saloon = model.getObjectByName('saloon');
  saloon.updateWorldMatrix(true, true);
  const toSaloon = new THREE.Matrix4().copy(saloon.matrixWorld).invert();
  const corner = [0, 1, 2].map(() => new THREE.Vector3());
  saloon.traverse((mesh) => {
    if (!mesh.isMesh || mesh.name === 'inside_number_panels') return;
    const place = new THREE.Matrix4().multiplyMatrices(toSaloon, mesh.matrixWorld);
    const { position } = mesh.geometry.attributes;
    const index = mesh.geometry.index;
    const count = index ? index.count : position.count;
    for (let i = 0; i < count; i += 3) {
      corner.forEach((c, k) => c.fromBufferAttribute(position, index ? index.getX(i + k) : i + k).applyMatrix4(place));
      const out = corner.map((c) => (wall - c.z) * plate.facing); // < 0: out from the wall, into the saloon
      if (!out.some((o) => o < -0.0015 && o > -0.06)) continue;
      const xs = corner.map((c) => c.x);
      const ys = corner.map((c) => c.y);
      if (Math.max(...xs) <= left || Math.min(...xs) >= right) continue;
      if (Math.max(...ys) <= bottom) found.below = Math.min(found.below, bottom - Math.max(...ys));
      else if (Math.min(...ys) >= top) found.above = Math.min(found.above, Math.min(...ys) - top);
      else found.clashes.push(`${mesh.material.name} at y ${Math.min(...ys).toFixed(3)}..${Math.max(...ys).toFixed(3)}`);
    }
  });
  return found;
}

test('every plate lies on the green wall, clear of the sign above and the door frame below, with green round it', async () => {
  // Arrange
  const [d, e] = await Promise.all([load('fotf_d'), load('fotf_e')]);
  addNumberPlates(d.scene, 'd');
  addNumberPlates(e.scene, 'e');

  for (const [model, plate] of [...platesOf(d.scene).map((p) => [d.scene, p]), ...platesOf(e.scene).map((p) => [e.scene, p])]) {
    // Act
    const { clashes, below, above } = clearance(model, plate);

    // Assert
    const at = `the plate at z ${plate.middle.z.toFixed(3)}`;
    assert.deepEqual(clashes, [], `${at} lies over these`);
    assert.ok(below >= 0.01 && below < 0.03, `${at}: ${(below * 1000).toFixed(1)} mm of green down to the door header`);
    assert.ok(above >= 0.002 && above < 0.01, `${at}: ${(above * 1000).toFixed(1)} mm of green up to the sign's frame`);
  }
});
