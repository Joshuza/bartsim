// Trees drawn lighter the farther off they stand. Blender makes every tree model at three weights
// (blender/tree_shapes.py): near, far and speck, about 420, 130 and 34 triangles. The trees beside the track a
// kilometre ahead were drawn in full, each leaf under half a pixel. Here every tree takes the weight its own
// distance asks for, and all the trees of one model and weight in a tile are drawn together.
// The places and sizes of the trees stay as Blender set them, only the model changes. Near a change of weight a tree is
// drawn with both and cross-fades from one to the other (crossFade.js), so none jumps to its new shape as it goes by.
import { BufferGeometry, DynamicDrawUsage, InstancedBufferAttribute, InstancedMesh, Matrix4, Sphere } from 'three';
import { CAB } from './config.js';
import { BAND, fadeCopies, levelAndShare } from './crossFade.js';
import { DETAIL } from './qualityLevels.js';
import { castsInRangeOnly, castsNearFirst, nearShadowReachM } from './sunShadows.js';

// From the camera to the tree, metres. A crown 10 m tall at 70 m is about 110 pixels on a 900 pixel screen, and at 260 m about 30.
// The weights are looked at again once the camera has moved stepM, which is ten looks across the cross-fade round farM.
// Every model is looked at in the same frame: a few thousand distances, well under a millisecond. Looking at three models a
// file a frame, as before, left the trees 30 m behind at 70 mph and 10 frames a second, so they changed close by.
export const LEVELS = { farM: 70, speckM: 260, stepM: 2 };
const EDGES = [LEVELS.farM, LEVELS.speckM];
const CAST_SPARE_M = 40; // how far the eye may move before the trees near enough to cast in the near shadow maps are picked again
const CARRIED = 0.02; // a copy scaled under this is only there to bring its model into the file (0.001 as built, up to 0.009 once packed)

const key = ({ tree, aspect }, level) => `${tree} ${aspect} ${level}`;

/** A geometry of its own for one drawer, sharing the model's points (and their copy on the graphics card), to carry a fade per copy. */
function sharing(geometry, most) {
  const own = new BufferGeometry();
  own.setIndex(geometry.index);
  for (const [name, attribute] of Object.entries(geometry.attributes)) own.setAttribute(name, attribute);
  for (const { start, count, materialIndex } of geometry.groups) own.addGroup(start, count, materialIndex);
  own.boundingBox = geometry.boundingBox;
  own.boundingSphere = geometry.boundingSphere;
  own.setAttribute('fade', new InstancedBufferAttribute(new Float32Array(most), 1).setUsage(DynamicDrawUsage));
  return own;
}

/** Where every copy of a mesh stands, as matrices in its parent's space. */
function placesOf(mesh) {
  mesh.updateMatrix();
  if (!mesh.isInstancedMesh) return [mesh.matrix.clone()];
  return Array.from({ length: mesh.count }, (_, i) => {
    const at = new Matrix4();
    mesh.getMatrixAt(i, at);
    return at.premultiply(mesh.matrix);
  });
}

/** A mesh that can draw up to most copies of the model, in the same light and shadow as the one it came with. */
function drawerOf(model, parent, most, { s0, s1 }) {
  for (const material of [model.material].flat()) fadeCopies(material);
  const mesh = new InstancedMesh(sharing(model.geometry, most), model.material, most);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.name = model.name;
  mesh.userData.dealt = true; // the trees in it change as the train moves, so splitByPlace.js leaves it whole
  if (s0 !== undefined) Object.assign(mesh.userData, { s0, s1 }); // the stretch of line it is shown from (models.js)
  mesh.castShadow = model.castShadow;
  mesh.customDepthMaterial = model.customDepthMaterial; // sunShadows.js castsShadow
  mesh.receiveShadow = model.receiveShadow;
  mesh.layers.mask = model.layers.mask;
  parent.add(mesh);
  return mesh;
}

/**
 * Take over the trees of a model that just loaded: the copies come out of the file's meshes and are drawn from one list.
 * @param {import('three').Object3D} root @returns {object[]} its woods (one for each tree model in each part), for showTreeLevels
 */
export function findTrees(root) {
  const models = new Map();
  const found = new Map();
  const meshes = [];
  root.updateMatrixWorld(true);
  root.traverse((o) => o.isMesh && o.userData.tree && meshes.push(o));
  for (const mesh of meshes) {
    const { parent, userData } = mesh;
    models.set(key(userData, userData.level), mesh);
    const id = `${parent.id} ${key(userData, '')} ${userData.s0} ${userData.s1}`;
    if (!found.has(id)) found.set(id, { parent, userData, places: [], least: [] });
    for (const at of placesOf(mesh)) {
      if (at.getMaxScaleOnAxis() < CARRIED) continue;
      found.get(id).places.push(at);
      found.get(id).least.push(userData.level); // trees back from the track were placed as far models and stay so
    }
  }
  const woods = [...found.values()].filter(({ places }) => places.length).map((wood) => woodOf(wood, models));
  for (const mesh of meshes) mesh.removeFromParent();
  return woods;
}

function woodOf({ parent, userData, places, least }, models) {
  const shapes = [0, 1, 2].map((level) => models.get(key(userData, level)));
  const drawers = shapes.map((model) => model && drawerOf(model, parent, places.length, userData));
  // A file made before the light models has no far or speck: the next heavier one stands in, or the lightest there is.
  const drawn = [0, 1, 2].map((level) => drawers.slice(0, level + 1).findLast(Boolean) ?? drawers.find(Boolean));
  const matrices = new Float32Array(places.length * 16);
  const at = new Float32Array(places.length * 3);
  const world = new Matrix4();
  places.forEach((place, i) => {
    place.toArray(matrices, i * 16);
    const { elements } = world.multiplyMatrices(parent.matrixWorld, place);
    at.set([elements[12], elements[13], elements[14]], i * 3);
  });
  const levels = new Uint8Array(places.length).fill(2);
  const used = drawers.filter(Boolean);
  // How far any part of a copy reaches from its place, for each mesh: its model's bound at the largest copy's size.
  const scale = Math.max(...places.map((place) => place.getMaxScaleOnAxis()));
  const reach = used.map(({ geometry }) => {
    if (!geometry.boundingSphere) geometry.computeBoundingSphere();
    return (geometry.boundingSphere.center.length() + geometry.boundingSphere.radius) * scale;
  });
  // The specks' mesh: the near shadow maps leave it out while its copies are all too far off to shade in them (sunShadows.js).
  const speck = drawers[2] ?? null;
  if (speck) castsInRangeOnly(speck);
  used.forEach((mesh, d) => {
    mesh.userData.tallM = reach[d];
    castsNearFirst(mesh);
  });
  const wood = {
    casts: new Uint8Array(places.length).fill(1), castEye: null, castM: Infinity, slots: new Uint32Array(places.length * 2),
    parent, speck, drawers: used, drawn, drawnAt: drawn.map((mesh) => used.indexOf(mesh)), filled: new Uint32Array(used.length),
    box: new Float32Array(used.length * 6), reach, matrices, at, least, levels, shares: new Float32Array(places.length), eye: null,
  };
  for (const mesh of used) mesh.boundingSphere = new Sphere();
  place(wood); // specks until the first look: files load far ahead of the train
  return wood;
}

/** Copy `i` of a wood onto mesh `d` that draws it, with its fade, and widen that mesh's box of places. */
function put({ drawers, filled, matrices, box }, d, i, fade) {
  const n = filled[d]++;
  const to = drawers[d].instanceMatrix.array;
  for (let k = 0; k < 16; k++) to[n * 16 + k] = matrices[i * 16 + k];
  drawers[d].geometry.attributes.fade.array[n] = fade;
  for (let k = 0; k < 3; k++) {
    const v = matrices[i * 16 + 12 + k];
    if (v < box[d * 6 + k]) box[d * 6 + k] = v;
    if (v > box[d * 6 + 3 + k]) box[d * 6 + 3 + k] = v;
  }
  return n;
}

/**
 * Deal the trees out to the meshes that draw them: one in a cross-fade goes to two, each drawing its share. Each mesh's
 * bound is the box round its copies' places, widened by how far a copy reaches: a little larger than three.js's own
 * (computeBoundingSphere, a matrix product for every copy), so it never leaves out a tree in sight.
 */
function place(wood) {
  const { drawers, drawnAt, levels, shares, filled, box, reach, casts, slots } = wood;
  filled.fill(0);
  for (let d = 0; d < drawers.length; d++) box.set([Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity], d * 6);
  for (const turn of [1, 0]) { // the trees near enough to cast in the near shadow maps first (sunShadows.js castsNearFirst)
    for (let i = 0; i < levels.length; i++) {
      if (casts[i] !== turn) continue;
      const near = drawnAt[levels[i]];
      const far = drawnAt[Math.min(levels[i] + 1, 2)];
      if (shares[i] > 0 && far !== near) {
        slots[i * 2] = put(wood, near, i, -shares[i]);
        slots[i * 2 + 1] = put(wood, far, i, shares[i]);
      } else put(wood, near, i, 0);
    }
    if (turn) drawers.forEach((mesh, d) => (mesh.userData.casters = filled[d]));
  }
  drawers.forEach((mesh, d) => {
    mesh.userData.castersM = wood.castM - CAST_SPARE_M;
    mesh.count = filled[d];
    if (mesh.userData.s0 === undefined) mesh.visible = mesh.count > 0; // models.js shows and hides the ones with a stretch
    if (!mesh.count) return;
    mesh.instanceMatrix.clearUpdateRanges();
    mesh.instanceMatrix.addUpdateRange(0, mesh.count * 16);
    mesh.instanceMatrix.needsUpdate = true;
    const { fade } = mesh.geometry.attributes;
    fade.clearUpdateRanges();
    fade.addUpdateRange(0, mesh.count);
    fade.needsUpdate = true;
    const [x0, y0, z0, x1, y1, z1] = box.subarray(d * 6, d * 6 + 6);
    mesh.boundingSphere.center.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    mesh.boundingSphere.radius = Math.hypot(x1 - x0, y1 - y0, z1 - z0) / 2 + reach[d];
  });
}

/**
 * Only the fades of a wood whose trees all keep their models and stay in or out of a cross-fade: each copy is where place()
 * put it, so its matrix and the meshes' bounds stay. Laying the whole wood out again at every step of a fade took 8 ms a
 * look for 30,000 trees, up to 300 ms, as a hitch.
 */
function refade({ drawers, drawnAt, levels, shares, slots }) {
  for (let i = 0; i < levels.length; i++) {
    const near = drawnAt[levels[i]];
    const far = drawnAt[Math.min(levels[i] + 1, 2)];
    if (shares[i] > 0 && far !== near) {
      drawers[near].geometry.attributes.fade.array[slots[i * 2]] = -shares[i];
      drawers[far].geometry.attributes.fade.array[slots[i * 2 + 1]] = shares[i];
    }
  }
  for (const mesh of drawers) {
    if (!mesh.count) continue;
    const { fade } = mesh.geometry.attributes;
    fade.clearUpdateRanges();
    fade.addUpdateRange(0, mesh.count);
    fade.needsUpdate = true;
  }
}

const SPECK = [EDGES.length, 0];

const halfTan = (fovDeg) => Math.tan((fovDeg * Math.PI) / 360);

/**
 * How many times larger than from the cab a camera shows the trees, at least 1. Trackside looks through a lens of up to six
 * times (views/trackside.js), and trees 300 m off, drawn as specks for their distance alone, filled the picture as folded
 * paper. In steps of a tenth: each new step looks at every tree again.
 * @param {number} fovDeg the camera's vertical field of view
 */
export function lensOf(fovDeg) {
  const times = halfTan(CAB.fovDeg) / halfTan(fovDeg);
  return 1.1 ** Math.max(0, Math.round(Math.log(times) / Math.log(1.1)));
}

function look(wood, camera, reach) {
  wood.eye = wood.eye?.copy(camera) ?? camera.clone();
  wood.trees = reach;
  const beyond = EDGES.at(-1) * (1 + BAND) * reach; // past this every tree is a speck
  const castM = Math.max(...wood.reach.map(nearShadowReachM)) + CAST_SPARE_M;
  const repick = nearShadowReachM(0) > 0 && (!wood.castEye || wood.castEye.distanceTo(camera) > CAST_SPARE_M - LEVELS.stepM || castM > wood.castM || castM < wood.castM * 0.7); // never with the shadows off
  if (repick) {
    wood.castEye = wood.castEye?.copy(camera) ?? camera.clone();
    wood.castM = castM * 1.1; // the sun goes down a little before they are picked again
  }
  let moved = false; // a tree changed its model, or came into or out of a cross-fade: the wood is laid out again
  let faded = false; // only how far into its fade
  let nearest = Infinity; // the squared distance of the nearest copy the specks' mesh draws
  for (let i = 0; i < wood.levels.length; i++) {
    const dx = wood.at[i * 3] - camera.x;
    const dy = wood.at[i * 3 + 1] - camera.y;
    const dz = wood.at[i * 3 + 2] - camera.z;
    const squared = dx * dx + dy * dy + dz * dz;
    // most trees of a wood stand past the last cross-fade: a speck, with no square root and no new array
    const [level, share] = squared > beyond * beyond ? SPECK : levelAndShare(Math.sqrt(squared) / reach, EDGES);
    if (repick) {
      const casts = squared < wood.castM * wood.castM ? 1 : 0;
      if (casts !== wood.casts[i]) moved = true;
      wood.casts[i] = casts;
    }
    const least = wood.least[i];
    const kept = level >= least ? share : 0;
    const now = Math.max(level, least);
    if ((now === 2 || (now === 1 && kept > 0)) && squared < nearest) nearest = squared;
    if (now !== wood.levels[i] || kept > 0 !== wood.shares[i] > 0) moved = true;
    else if (kept !== wood.shares[i]) faded = true;
    wood.levels[i] = now;
    wood.shares[i] = kept;
  }
  if (moved) place(wood);
  else if (faded) refade(wood);
  if (repick) for (const mesh of wood.drawers) mesh.userData.castersM = wood.castM - CAST_SPARE_M;
  // the eye may move a step before the next look
  if (wood.speck) wood.speck.userData.nearestM = Math.sqrt(nearest) - LEVELS.stepM;
}

/** Give every tree the model its distance asks for. @param {object[]} woods @param {import('three').Vector3} camera @param {number} [lens] from lensOf */
export function showTreeLevels(woods, camera, lens = 1) {
  const reach = DETAIL.trees * Math.min(lens, DETAIL.treeLens); // through a lens the fuller models go that much farther out
  for (const wood of woods) {
    if (!wood.parent.visible) continue; // a stretch models.js has hidden: looked at once it is shown
    // again once the eye has moved, or at once when a new level or lens changes how far the trees reach
    if (!wood.eye || wood.trees !== reach || wood.eye.distanceTo(camera) >= LEVELS.stepM) look(wood, camera, reach);
  }
}
