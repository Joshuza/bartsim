// The meshes of a model that share a material drawn as one. A glTF model loads as one mesh for each
// material of each Blender object, and the stations come cut into pieces along the line that models.js shows and hides
// as the train goes: El Cerrito Plaza is six pieces of 37 m with up to 42 meshes each, 180 draws for 80 materials.
// Each draw costs the browser time to hand over, Firefox about twice what Safari takes, whatever its size; a third of
// that station's draws hold fewer than 64 triangles.
//
// So the meshes of one material become one mesh, their triangles in the order of the pieces along the line, and each
// frame it draws the stretch of them whose pieces models.js shows (showJoined). Shown pieces lie side by side along
// the line, except where it folds back on itself (models.js reaches): a second stretch is then a second mesh on the
// same points. three.js draws opaque meshes grouped by material already, so the joined mesh lands in the same place in
// the order, and the picture stays the same.
//
// Left as they are: see-through meshes (drawn in order of distance), copies, skinned and morphing meshes, meshes with
// something of their own to do as they are drawn, stand-ins, the parts splitByPlace.js cut (they share their points),
// and big or spread out groups, which the camera's view can leave out mesh by mesh.
import { BufferAttribute, BufferGeometry, Matrix4, Mesh } from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { createRest, SLICE_MS } from './nextFrame.js';

export const ONE_MESH = {
  mostTriangles: 18_000, // splitByPlace.js SPLIT.triangles times 1.5, as sunShadows.js ONE_DRAW
  spreadM: 300, // a group further across than this keeps its own draws
};

const SKY_SHEET = /^stn_\w*_sky$/; // skySheets.js gives these a draw of their own once the model is in the scene
const hasRange = (o) => Number.isFinite(o.userData.s0) && Number.isFinite(o.userData.s1);
const plainDraw = (o) => o.onBeforeRender === Mesh.prototype.onBeforeRender && o.onBeforeShadow === Mesh.prototype.onBeforeShadow;
const MOVED = ['position', 'normal', 'tangent']; // what a change of frame rewrites
// Packed points (KHR_mesh_quantization: 16 bits, scaled by their node) cannot take a change of frame as they are, so a
// group of them in different frames is unpacked to plain numbers first. Only small meshes join, so that costs little.
const plain = (a) => a.array instanceof Float32Array && !a.normalized && !a.isInterleavedBufferAttribute;
/** A copy of a geometry whose moved attributes are plain numbers, ready for applyMatrix4. */
function unpacked(g) {
  const copy = g.clone();
  for (const name of MOVED) {
    const a = copy.attributes[name];
    if (!a || plain(a)) continue;
    const array = new Float32Array(a.count * a.itemSize);
    for (let k = 0; k < a.count; k++) for (let c = 0; c < a.itemSize; c++) array[k * a.itemSize + c] = a.getComponent(k, c);
    copy.setAttribute(name, new BufferAttribute(array, a.itemSize));
  }
  return copy;
}
const shape = (g) => Object.entries(g.attributes).map(([name, a]) => `${name}${a.itemSize}${a.normalized ? 'n' : ''}${a.array.constructor.name}`).sort().join(' ');

/** Whether a mesh may be joined with others of its material. `shared`: points used by more than one mesh. */
function joinable(o, shared, keep) {
  if (!o.isMesh || o.isInstancedMesh || o.isSkinnedMesh || o.isBatchedMesh || o.children.length || keep.has(o)) return false;
  if (!o.visible || !plainDraw(o) || o.userData.castsFor || o.userData.prepared || o.userData.standsFor || hasRange(o)) return false;
  const { geometry: g, material: m } = o;
  if (Array.isArray(m) || m.transparent || !m.visible || SKY_SHEET.test(m.name)) return false;
  if (!g.index || !g.attributes.position || g.morphAttributes.position || g.groups.length || g.drawRange.start !== 0 || g.drawRange.count !== Infinity) return false;
  if (shared.has(g.attributes.position)) return false;
  return g.index.count / 3 <= ONE_MESH.mostTriangles;
}

/** The piece models.js shows and hides this mesh with (a node with an s range), the root if none, or null under a stand-in or a hidden node. */
function pieceOf(o, root) {
  let piece = null;
  for (let n = o.parent; n && n !== root; n = n.parent) {
    if (n.userData.standsFor || !n.visible) return null;
    if (hasRange(n)) {
      if (piece) return null; // a piece in a piece: left as it is
      piece = n;
    }
  }
  return piece ?? root;
}

/** A mesh drawing a stretch of the joined triangles, on the same points. */
function stretchMesh(joined) {
  const { geometry: g, material, from } = joined;
  const geometry = new BufferGeometry();
  for (const [name, attribute] of Object.entries(g.attributes)) geometry.setAttribute(name, attribute);
  geometry.setIndex(g.index);
  geometry.boundingSphere = g.boundingSphere;
  geometry.boundingBox = g.boundingBox;
  const mesh = new Mesh(geometry, material);
  for (const k of ['castShadow', 'receiveShadow', 'renderOrder', 'frustumCulled', 'name']) mesh[k] = from[k];
  mesh.layers.mask = from.layers.mask;
  mesh.matrix.copy(joined.frame);
  mesh.matrix.decompose(mesh.position, mesh.quaternion, mesh.scale);
  mesh.matrixAutoUpdate = false;
  mesh.matrixWorldAutoUpdate = false;
  joined.root.add(mesh);
  mesh.matrixWorld.multiplyMatrices(joined.root.matrixWorld, mesh.matrix); // the root holds still (models.js holdStill), so this is set once

  joined.meshes.push(mesh);
  return mesh;
}

/**
 * Join the meshes of a model that share a material (models.js, after oneShadowDraw and before the model joins the scene).
 * `keep`: meshes others hold on to by themselves (models.js file.ground).
 * @param {import('three').Object3D} root @param {Set<import('three').Object3D>} [keep] @param {number} [sliceMs]
 * @returns {Promise<object[]>} the joined meshes, for showJoined on every frame
 */
export async function joinByMaterial(root, keep = new Set(), sliceMs = SLICE_MS) {
  const rest = createRest(sliceMs);
  root.updateMatrixWorld(true);
  const users = new Map();
  root.traverse((o) => o.isMesh && o.geometry.attributes.position && users.set(o.geometry.attributes.position, (users.get(o.geometry.attributes.position) ?? 0) + 1));
  const shared = new Set([...users].filter(([, n]) => n > 1).map(([a]) => a));
  const groups = new Map();
  root.traverse((o) => {
    if (!joinable(o, shared, keep) || o.matrixWorld.determinant() < 0) return;
    const piece = pieceOf(o, root);
    if (!piece) return;
    // Meshes outside any piece are drawn with the root, so they join only each other.
    const key = [o.material.id, o.layers.mask, o.castShadow, o.receiveShadow, o.renderOrder, o.frustumCulled, shape(o.geometry), piece === root].join('|');
    groups.set(key, [...(groups.get(key) ?? []), { mesh: o, piece }]);
  });
  const inverse = root.matrixWorld.clone().invert();
  const all = [];
  for (const members of groups.values()) {
    if (members.length < 2) continue;
    await rest();
    members.sort((a, b) => (a.piece.userData.s0 ?? 0) - (b.piece.userData.s0 ?? 0));
    const frames = members.map(({ mesh }) => new Matrix4().multiplyMatrices(inverse, mesh.matrixWorld));
    const oneFrame = frames.every((m) => m.equals(frames[0]));
    // In one frame the points stay as they are and the joined mesh takes the frame; otherwise they move into the root's.
    const placed = members.map(({ mesh }, i) => (oneFrame ? mesh.geometry.clone() : unpacked(mesh.geometry).applyMatrix4(frames[i])));
    let triangles = 0;
    for (const g of placed) {
      triangles += g.index.count / 3;
      g.computeBoundingBox();
    }
    const box = placed[0].boundingBox.clone();
    for (const g of placed) box.union(g.boundingBox);
    if (triangles > ONE_MESH.mostTriangles || Math.max(box.max.x - box.min.x, box.max.z - box.min.z) > ONE_MESH.spreadM) continue;
    const geometry = mergeGeometries(placed);
    if (!geometry) continue;
    geometry.computeBoundingSphere();
    geometry.boundingBox = box;
    // Each piece's triangles: pieces[i] draws `count[i]` corners from `start[i]` of the joined list.
    const pieces = [];
    const start = [];
    const count = [];
    let at = 0;
    for (let i = 0; i < members.length; i++) {
      const corners = placed[i].index.count;
      if (pieces[pieces.length - 1] === members[i].piece) count[count.length - 1] += corners;
      else {
        pieces.push(members[i].piece);
        start.push(at);
        count.push(corners);
      }
      at += corners;
    }
    const joined = { root, geometry, frame: oneFrame ? frames[0] : new Matrix4(), material: members[0].mesh.material, from: members[0].mesh, pieces, start, count, meshes: [] };
    stretchMesh(joined).name = `${members[0].mesh.name} +${members.length - 1}`;
    for (const { mesh } of members) mesh.removeFromParent();
    all.push(joined);
  }
  return all;
}

/** Draw the stretches of each joined mesh whose pieces are shown now (models.js, after it has shown and hidden the pieces). Allocates nothing once each stretch has its mesh. */
export function showJoined(all) {
  for (const joined of all) {
    const { pieces, start, count, meshes } = joined;
    let used = 0;
    let i = 0;
    while (i < pieces.length) {
      if (!pieces[i].visible) {
        i++;
        continue;
      }
      let end = i;
      while (end + 1 < pieces.length && pieces[end + 1].visible) end++;
      const mesh = meshes[used] ?? stretchMesh(joined);
      mesh.geometry.drawRange.start = start[i];
      mesh.geometry.drawRange.count = start[end] + count[end] - start[i];
      mesh.visible = true;
      used++;
      i = end + 1;
    }
    for (let k = used; k < meshes.length; k++) meshes[k].visible = false;
  }
}
