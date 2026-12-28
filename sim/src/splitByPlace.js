// Open-air models cut into parts by place as they load, so that what is out of view is not drawn.
//
// The graphics card is spared a mesh only when the whole of it is out of view, and much of the scenery
// comes in big meshes: the far trees north of Oakland are 14,000 trees in one, 22 km long, and the houses
// of a 500 m stretch are another, drawn whole even when the train has passed most of them. Each such
// mesh is halved across its longer side, and the halves again, until a part is light or small enough. The
// shapes stay as they were built in Blender. Only which triangles are drawn together changes, so the
// picture is the same.
import { Box3, BufferAttribute, BufferGeometry, InstancedMesh, Matrix4, Mesh, Object3D, Sphere, Vector3 } from 'three';
import { SLICE_MS, createRest } from './nextFrame.js';

// Set by counting at ten open-air places, both ways: 39 percent fewer triangles in the picture
// and 47 percent fewer in the sun's shadow maps, for 54 more draw calls in the picture. Parts of 4,000 took
// about 130 more calls on top of that for a tenth of the triangles.
export const SPLIT = {
  triangles: 12_000, // a part this light is left whole
  spreadM: 200, // and so is one this small across the ground
};
// How many items a loop goes through between looks at the clock: well under a millisecond of work, and few enough
// looks that performance.now() costs nothing much. The biggest mesh has 238,000 triangles.
const CHECK_EVERY = 4096;
const due = (n) => n % CHECK_EVERY === CHECK_EVERY - 1;

/**
 * Sort items (triangles or copies), each at a place on the ground, into groups near each other.
 * @param {Uint32Array} all @param {Float32Array} x @param {Float32Array} z @param {number} most items in a group
 */
async function groupsByPlace(all, x, z, most, spreadM, rest) {
  const groups = [];
  const waiting = [all];
  while (waiting.length) {
    await rest();
    const items = waiting.pop();
    let [x0, x1, z0, z1] = [Infinity, -Infinity, Infinity, -Infinity];
    for (let n = 0; n < items.length; n++) {
      if (due(n)) await rest();
      const i = items[n];
      if (x[i] < x0) x0 = x[i];
      if (x[i] > x1) x1 = x[i];
      if (z[i] < z0) z0 = z[i];
      if (z[i] > z1) z1 = z[i];
    }
    if (items.length <= most || Math.max(x1 - x0, z1 - z0) <= spreadM) {
      groups.push(items);
      continue;
    }
    const [along, middle] = x1 - x0 > z1 - z0 ? [x, (x0 + x1) / 2] : [z, (z0 + z1) / 2];
    waiting.push(...(await halves(items, along, middle, rest)));
  }
  return groups;
}

/** 0, 1, 2 ... count - 1, looking at the clock as it goes. */
async function everyItem(count, rest) {
  const all = new Uint32Array(count);
  for (let i = 0; i < count; i++) {
    if (due(i)) await rest();
    all[i] = i;
  }
  return all;
}

/** items.filter for each side of the middle, the far side first, looking at the clock as it goes. */
async function halves(items, along, middle, rest) {
  const [far, near] = [new Uint32Array(items.length), new Uint32Array(items.length)];
  let [f, m] = [0, 0];
  for (let n = 0; n < items.length; n++) {
    if (due(n)) await rest();
    const i = items[n];
    if (along[i] >= middle) far[f++] = i;
    else near[m++] = i;
  }
  return [far.slice(0, f), near.slice(0, m)];
}

/** Copies of one shape (a wood of one kind of tree): each part draws the copies that stand together. */
async function splitCopies(mesh, { triangles, spreadM }, rest) {
  const each = (mesh.geometry.index ?? mesh.geometry.attributes.position).count / 3;
  const x = new Float32Array(mesh.count);
  const z = new Float32Array(mesh.count);
  const at = new Matrix4();
  const place = new Vector3();
  for (let i = 0; i < mesh.count; i++) {
    if (due(i)) await rest();
    mesh.getMatrixAt(i, at);
    place.setFromMatrixPosition(at).applyMatrix4(mesh.matrixWorld);
    x[i] = place.x;
    z[i] = place.z;
  }
  const groups = await groupsByPlace(await everyItem(x.length, rest), x, z, triangles / each, spreadM, rest);
  if (groups.length < 2) return []; // it stays as it is
  const parts = [];
  for (const items of groups) {
    const part = new InstancedMesh(mesh.geometry, mesh.material, items.length);
    for (let to = 0; to < items.length; to++) {
      if (due(to)) await rest();
      mesh.getMatrixAt(items[to], at);
      part.setMatrixAt(to, at);
    }
    parts.push(part);
  }
  return parts;
}

/** A sphere round the corners a part uses. three.js's own takes in every point, so each part would count as the whole mesh. */
async function sphereOf(corners, list, rest) {
  const ends = [];
  for (const axis of [0, 1, 2]) {
    let [low, high] = [Infinity, -Infinity];
    for (let n = 0; n < list.length; n++) {
      if (due(n)) await rest();
      const v = corners.getComponent(list[n], axis);
      if (v < low) low = v;
      if (v > high) high = v;
    }
    ends.push(low, high);
  }
  const [x0, x1, y0, y1, z0, z1] = ends;
  return new Box3(new Vector3(x0, y0, z0), new Vector3(x1, y1, z1)).getBoundingSphere(new Sphere());
}

/** One big mesh: the parts share its points, and each has its own list of triangles. */
async function splitTriangles(mesh, { triangles, spreadM }, rest) {
  const { index, attributes } = mesh.geometry;
  const corners = attributes.position;
  const count = index.count / 3;
  const x = new Float32Array(count);
  const z = new Float32Array(count);
  const place = new Vector3();
  for (let t = 0; t < count; t++) {
    if (due(t)) await rest();
    place.fromBufferAttribute(corners, index.getX(t * 3)).applyMatrix4(mesh.matrixWorld);
    x[t] = place.x;
    z[t] = place.z;
  }
  const groups = await groupsByPlace(await everyItem(x.length, rest), x, z, triangles, spreadM, rest);
  if (groups.length < 2) return []; // it stays as it is
  const parts = [];
  for (const items of groups) {
    await rest();
    const list = new index.array.constructor(items.length * 3);
    for (let n = 0; n < items.length; n++) {
      if (due(n)) await rest();
      for (let corner = 0; corner < 3; corner++) list[n * 3 + corner] = index.array[items[n] * 3 + corner];
    }
    const geometry = new BufferGeometry();
    for (const [name, attribute] of Object.entries(attributes)) geometry.setAttribute(name, attribute);
    geometry.setIndex(new BufferAttribute(list, 1));
    geometry.boundingSphere = await sphereOf(corners, list, rest);
    geometry.boundingBox = mesh.geometry.boundingBox; // round all the points, as three.js would work it out
    parts.push(new Mesh(geometry, mesh.material));
  }
  return parts;
}

/** Whether a mesh can be cut up without changing the picture: see-through triangles are drawn in the order they come. */
function canSplit(mesh) {
  const { geometry, material } = mesh;
  if (mesh.userData.dealt) return false; // trees, whose copies treeLevels.js deals out again as the train moves
  if (mesh.isSkinnedMesh || mesh.children.length || Array.isArray(material) || material.transparent || geometry.morphAttributes.position) return false;
  if (mesh.isInstancedMesh) return !mesh.instanceColor && !Object.values(geometry.attributes).some((a) => a.isInstancedBufferAttribute);
  return Boolean(geometry.index);
}

const trianglesIn = (mesh) => ((mesh.geometry.index ?? mesh.geometry.attributes.position).count / 3) * (mesh.isInstancedMesh ? mesh.count : 1);

/**
 * Cut the big meshes of a model that just loaded into parts, in place. Each part keeps the mesh's name, its
 * position and its glTF extras, so models.js shows and hides the parts as it would the mesh.
 * @param {Object3D} root
 * @param {number} [sliceMs] how long to work before letting a frame be drawn
 * @param {{triangles: number, spreadM: number}} [limits]
 */
export async function splitByPlace(root, sliceMs = SLICE_MS, limits = SPLIT) {
  const big = [];
  root.traverse((o) => o.isMesh && canSplit(o) && trianglesIn(o) > limits.triangles * 1.5 && big.push(o));
  const rest = createRest(sliceMs);
  for (const mesh of big) {
    mesh.updateWorldMatrix(true, false);
    const parts = await (mesh.isInstancedMesh ? splitCopies : splitTriangles)(mesh, limits, rest);
    if (parts.length < 2) continue;
    for (const part of parts) {
      Object3D.prototype.copy.call(part, mesh, false);
      // three.js does not copy this. Without it the part's shadow took a shader of its own, 0.2 s in the frame that first drew it.
      part.customDepthMaterial = mesh.customDepthMaterial;
      // It never moves, so three.js need not work out its place again on every frame.
      part.matrixAutoUpdate = false;
      part.matrixWorldAutoUpdate = false;
    }
    // The first part brings the shared points and the material to the graphics card (scene.js prepare);
    // the rest add only their short lists, so they are not drawn ahead one by one.
    for (const part of parts.slice(1)) part.userData.prepared = true;
    mesh.parent.add(...parts);
    mesh.removeFromParent();
  }
}
