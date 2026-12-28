// Let go of a model's points once the graphics card has them.
//
// three.js sends each list of a mesh (its places, normals, colours, corners) to the graphics card the first time the
// mesh is drawn, and then never reads it again, yet the page would keep them all until the model is unloaded. three.js
// says when a list has gone up (onUploadCallback, WebGLAttributes.js), and the list is emptied then. Only its numbers go:
// how many points there are, and the box and the sphere round them, are kept apart from the list.
//
// Only for the model files of models.js. After a lost graphics context those are fetched again (fetchAgain), while the
// trains, the people and the landmarks go up a second time from their lists, so theirs must stay.
//
// These lists stay:
// - lists the game rewrites (moving steps, where trees stand), which have three.js's dynamic usage or belong to copies;
// - the ground's, which the outside camera's ray meets in every frame (views/outside.js); three.js looks up the normal and
//   the picture coordinates of the point it hits, so all of its lists are read.
//
// ?arrays=1 in the address keeps every list, for scripts that measure what a camera sees with rays (fastRays.js says so).
import { StaticDrawUsage } from 'three';
import { createRest, SLICE_MS } from './nextFrame.js';

const keepsAll = () => new URLSearchParams(globalThis.location?.search).get('arrays') === '1';

/** What three.js sends for an attribute: itself, or the list it shares with others (an InterleavedBuffer). */
const sentFor = (attribute) => attribute.data ?? attribute;

const attributesOf = (geometry) => [geometry.index, ...Object.values(geometry.attributes)].filter(Boolean);

/** Called by three.js on the list it has just sent. */
function emptyList() {
  this.array = new this.array.constructor(0);
}

/**
 * Have a model's lists emptied as they are sent. Call it before any of them is, once the model has its final meshes.
 * @param {import('three').Object3D} root
 * @param {{ground?: import('three').Mesh[], joined?: object[]}} [held] ground: the meshes rays are cast at; joined: from joinByMaterial
 * @param {number} [sliceMs] how long to work before letting a frame be drawn
 */
export async function emptyOnceSent(root, { ground = [], joined = [] } = {}, sliceMs = SLICE_MS) {
  if (keepsAll()) return;
  // Meshes that others were made from are not drawn any more, so theirs would never be sent.
  for (const one of joined) one.from.geometry = one.geometry;
  const geometries = new Set();
  root.traverse((o) => {
    if (o.userData.castsFor) o.userData.castsFor = true;
    if (o.isMesh && !o.isSkinnedMesh && !o.isBatchedMesh && !o.morphTargetInfluences) geometries.add(o.geometry);
  });
  const kept = new Set();
  for (const { geometry } of ground) for (const attribute of attributesOf(geometry)) kept.add(sentFor(attribute));
  const rest = createRest(sliceMs);
  for (const geometry of geometries) {
    // Worked out now if the file did not say: three.js would read the places for them later.
    if (geometry.attributes.position && !(geometry.boundingBox && geometry.boundingSphere)) {
      await rest();
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      if (!geometry.boundingSphere) geometry.computeBoundingSphere();
    }
    for (const attribute of attributesOf(geometry)) {
      if (attribute.isInstancedBufferAttribute) continue;
      const list = sentFor(attribute);
      if (list.usage === StaticDrawUsage && !list.isInstancedInterleavedBuffer && !kept.has(list)) list.onUpload(emptyList);
    }
  }
  // A kept list may be a window on the bytes of many meshes, and would hold all of them.
  for (const list of kept) if (list.array.byteLength < list.array.buffer.byteLength) list.array = list.array.slice();
}

/** Whether a mesh's places were let go, so that no ray can meet it. */
export const isEmptied = ({ attributes: { position } }) => position?.count > 0 && position.array.length === 0;
