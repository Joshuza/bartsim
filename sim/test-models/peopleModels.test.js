// What a rider sees of the people from a metre away, measured in the finished models: hair without doubled cards, faces whose
// picture is not torn, and phones that nothing of the body reaches into. PEOPLE_DIR=/folder/ checks another build.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const FOLDER = process.env.PEOPLE_DIR ? `file://${process.env.PEOPLE_DIR}` : new URL('../../assets/people/', import.meta.url);
const CELL = 0.25, HALF = 0.125; // a person's part of the picture, and the head's and the hair's side in it (build_people_rocketbox.py REGIONS)
const SAME_PLACE_M = 0.0005, DOUBLED_MOST = 0.05; // two cards this near fight for the pixel; this share of the hair may (person04 has 4 %, not seen)
const FACE_M = 0.11, TORN = 6, TORN_SHARE = 2e-4; // as FACE_STRETCH and FACE_SHARE there, within this distance of the nose
const NOSE = [0.0618, 0.0422];
const PHONE_M = [0.071, 0.147, 0.008], TOUCH_M = 0.001, FRAMES = 39; // people_props.py PHONE_M; skin may touch the phone this deep; three times the frames the fit looks at

globalThis.self ??= globalThis; // which the loader looks for
/** A model without its pictures, which node cannot read. */
function load(name) {
  const bytes = readFileSync(new URL(`${name}.glb`, FOLDER));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'materials', 'extensionsUsed', 'extensionsRequired']) delete gltf[key];
  for (const mesh of gltf.meshes) for (const part of mesh.primitives) delete part.material;
  const text = JSON.stringify(gltf);
  const json = Buffer.from(text.padEnd(Math.ceil(text.length / 4) * 4));
  const rest = bytes.subarray(20 + length);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  [2, 20 + json.length + rest.length, json.length].forEach((n, k) => head.writeUInt32LE(n, 4 + 4 * k));
  head.write('JSON', 16);
  const whole = Buffer.concat([head, json, rest]);
  return new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length), '');
}

const people = await load('people');
const bodies = [];
people.scene.traverse((o) => o.isSkinnedMesh && bodies.push(o));

/** A body's triangles: corners, middle, normal, area, and where each lies in the person's part of the picture. */
function triangles({ geometry }) {
  const { position, uv } = geometry.attributes;
  const cell = [0, 1].map((k) => Math.floor([...Array(uv.count).keys()].map((i) => (k ? uv.getY(i) : uv.getX(i))).sort((a, b) => a - b)[uv.count >> 1] / CELL) * CELL);
  const found = [];
  for (let i = 0; i < geometry.index.count; i += 3) {
    const corners = [0, 1, 2].map((k) => geometry.index.getX(i + k));
    const triangle = new THREE.Triangle(...corners.map((c) => new THREE.Vector3().fromBufferAttribute(position, c)));
    const at = corners.map((c) => [uv.getX(c) - cell[0], uv.getY(c) - cell[1]]);
    const middle = [0, 1].map((k) => (at[0][k] + at[1][k] + at[2][k]) / 3);
    const picture = Math.abs((at[1][0] - at[0][0]) * (at[2][1] - at[0][1]) - (at[2][0] - at[0][0]) * (at[1][1] - at[0][1])) / 2 / HALF ** 2;
    found.push({ triangle, at, middle, picture, area: triangle.getArea(), centre: triangle.getMidpoint(new THREE.Vector3()), normal: triangle.getNormal(new THREE.Vector3()) });
  }
  return found;
}
const onHead = ({ middle: [u, v] }) => u >= 0 && u < HALF && v >= 0 && v < HALF;
const onHair = ({ middle: [u, v] }) => u >= 0 && u < HALF && v >= HALF && v < CELL;

/** The share of the hair that has another card in the same place facing the other way, which so takes other light. */
function doubledHair(body) {
  const hair = triangles(body).filter((t) => onHair(t) && t.area > 1e-9);
  const spot = new THREE.Vector3();
  const isDoubled = (t) => hair.some((o) => o !== t && o.normal.dot(t.normal) < -0.98 && o.triangle.closestPointToPoint(t.centre, spot).distanceTo(t.centre) < SAME_PLACE_M);
  const area = (list) => list.reduce((sum, t) => sum + t.area, 0);
  return hair.length ? area(hair.filter(isDoubled)) / area(hair) : 0;
}

/** The face's triangles that carry far more of the picture than their size should. */
function tornFace(body) {
  const head = triangles(body).filter((t) => onHead(t) && t.area > 1e-9);
  const off = (t) => Math.hypot(t.middle[0] - NOSE[0], t.middle[1] - NOSE[1]);
  const nose = head.reduce((a, b) => (off(b) < off(a) ? b : a)).centre;
  const face = head.filter((t) => t.centre.distanceTo(nose) < FACE_M);
  const rates = face.map((t) => t.picture / t.area).sort((a, b) => a - b);
  return face.filter((t) => t.picture / t.area > TORN * rates[rates.length >> 1] && t.picture > TORN_SHARE);
}

/** The phone as boxes in its bone's own frame, a little smaller than it is: the phone, and the camera bump on its back. */
function phoneBoxes(body, bone, isPhone) {
  const toBone = body.skeleton.boneInverses[bone].clone().multiply(body.bindMatrix);
  const points = [...isPhone.keys()].filter((i) => isPhone[i]).map((i) => new THREE.Vector3().fromBufferAttribute(body.geometry.attributes.position, i).applyMatrix4(toBone).toArray());
  const whole = new THREE.Box3().setFromPoints(points.map((p) => new THREE.Vector3(...p)));
  const sides = whole.getSize(new THREE.Vector3()).toArray();
  const [thin, wide, long] = [0, 1, 2].sort((a, b) => sides[a] - sides[b]);
  const half = [];
  [half[wide], half[long], half[thin]] = PHONE_M.map((m) => m / 2 - TOUCH_M);
  const [w, l] = [sides[wide], sides[long]];
  assert.ok(Math.abs(w - PHONE_M[0]) < 0.002 && Math.abs(l - PHONE_M[1]) < 0.002, `a phone of ${sides} m`);
  const bump = new THREE.Box3().setFromPoints(points.filter((p) => Math.abs(p[thin]) > PHONE_M[2] / 2 + 0.0005).map((p) => new THREE.Vector3(...p)));
  return [new THREE.Box3(new THREE.Vector3(...half).negate(), new THREE.Vector3(...half)), bump.expandByScalar(-TOUCH_M)];
}

/** The parts of the body that reach into the phone in a clip, by the bone that moves them most. */
function inPhone(body, clip) {
  const { skeleton, geometry } = body;
  const bone = skeleton.bones.findIndex((b) => b.name.endsWith('Phone'));
  const main = Array.from({ length: geometry.attributes.position.count }, (_, i) => {
    const weights = [0, 1, 2, 3].map((k) => geometry.attributes.skinWeight.getComponent(i, k));
    return geometry.attributes.skinIndex.getComponent(i, weights.indexOf(Math.max(...weights)));
  });
  const isPhone = main.map((b) => b === bone);
  const boxes = phoneBoxes(body, bone, isPhone);
  const index = geometry.index.array;
  const root = body.parent;
  const mixer = new THREE.AnimationMixer(root);
  mixer.clipAction(clip).play();
  const found = new Set();
  const [points, triangle] = [main.map(() => new THREE.Vector3()), new THREE.Triangle()];
  for (let f = 0; f < FRAMES; f++) {
    mixer.setTime((clip.duration * f) / FRAMES);
    root.updateMatrixWorld(true);
    skeleton.update();
    const toPhone = skeleton.bones[bone].matrixWorld.clone().invert().multiply(body.matrixWorld);
    points.forEach((p, i) => body.getVertexPosition(i, p).applyMatrix4(toPhone));
    for (let i = 0; i < index.length; i += 3) {
      if (isPhone[index[i]] || points[index[i]].length() > 0.3) continue;
      triangle.set(points[index[i]], points[index[i + 1]], points[index[i + 2]]);
      if (boxes.some((box) => box.intersectsTriangle(triangle))) found.add(skeleton.bones[main[index[i]]].name.replace(/^person\d+_/, ''));
    }
  }
  mixer.stopAllAction();
  return [...found];
}

test('there are 16 people to look at', { skip: process.env.PEOPLE_DIR ? "a trial" : false }, () => assert.equal(bodies.length, 16));

for (const body of bodies) {
  const name = body.name.slice(0, 8);
  test(`${name}: no hair card lies in the place of another`, () => {
    const share = doubledHair(body);
    assert.ok(share <= DOUBLED_MOST, `${(100 * share).toFixed(0)} % of the hair is doubled`);
  });
  test(`${name}: the face's picture is not torn`, () => {
    const torn = tornFace(body);
    assert.equal(torn.length, 0, `${torn.length} torn triangles`);
  });
  for (const clip of ['phone', 'sitphone', 'call'].map((c) => people.animations.find((a) => a.name === `${name}_${c}`)).filter(Boolean)) {
    test(`${clip.name}: nothing of the body reaches into the phone`, () => assert.deepEqual(inPhone(body, clip), []));
  }
}
