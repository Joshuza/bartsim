// Quick rays against the models. The outside camera casts rays every frame to stay out of
// walls, and three.js tests a ray against every triangle of a mesh in turn: near a station that
// took 9 to 44 ms a frame, when a whole frame on a 120 Hz screen is 8.3 ms.
//
// three-mesh-bvh (MIT, https://github.com/gkjohnson/three-mesh-bvh) sorts a mesh's triangles into
// a tree, so a ray tests a few dozen. Sorting takes tens of milliseconds for a big mesh, so a
// worker does it (fastRays.worker.js), the first time a ray comes near that mesh. The first ray is
// tested the slow way, so it is right; until the tree arrives, a moment later, rays pass the mesh.
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { isEmptied } from './freeArrays.js';

const SMALL_TRIANGLES = 500; // under this the plain test is quick enough
const slowRaycast = THREE.Mesh.prototype.raycast;
const waiting = new Map(); // job number -> the geometry whose tree is being built
const sphere = new THREE.Sphere();
const box = new THREE.Box3();
const onBox = new THREE.Vector3();
let worker = null;
let jobs = 0;

const triangles = (geometry) => (geometry.index ?? geometry.attributes.position).count / 3;

function buildTree(geometry) {
  if (!worker) {
    worker = new Worker(new URL('./fastRays.worker.js', import.meta.url), { type: 'module' });
    // No worker, no trees: every ray goes back to the slow test, which is right.
    worker.onerror = () => {
      console.warn('fastRays: the worker did not load, so rays are tested the slow way');
      THREE.Mesh.prototype.raycast = slowRaycast;
    };
    worker.onmessage = ({ data }) => {
      const target = waiting.get(data.job);
      waiting.delete(data.job);
      if (data.error) console.error('fastRays: a model keeps slow rays,', data.error);
      else target.boundsTree = MeshBVH.deserialize(data.tree, target, { setIndex: false });
      target.userData.treePending = false;
    };
  }
  const { position } = geometry.attributes;
  const array = (position.isInterleavedBufferAttribute ? position.data.array : position.array).slice();
  const index = geometry.index?.array.slice() ?? null;
  const layout = { stride: position.data?.stride ?? position.itemSize, offset: position.offset ?? 0, normalized: position.normalized };
  geometry.userData.treePending = true;
  waiting.set(++jobs, geometry);
  worker.postMessage({ job: jobs, array, index, layout }, [array.buffer, ...(index ? [index.buffer] : [])]);
}

/**
 * Whether a ray comes near a mesh. The sphere round it is quick to test, but a station is made of long thin
 * pieces, and the sphere round a platform edge holds half the station: by the sphere alone, the first person
 * placed at MacArthur had 37 trees built in one frame. The box round it leaves the pieces the ray can meet.
 */
function comesNear({ ray, far }, mesh) {
  const { geometry, matrixWorld } = mesh;
  if (!geometry.boundingSphere) geometry.computeBoundingSphere();
  sphere.copy(geometry.boundingSphere).applyMatrix4(matrixWorld);
  if (ray.origin.distanceTo(sphere.center) - sphere.radius > far || !ray.intersectsSphere(sphere)) return false;
  if (!geometry.boundingBox) geometry.computeBoundingBox();
  box.copy(geometry.boundingBox).applyMatrix4(matrixWorld);
  return box.containsPoint(ray.origin) || (ray.intersectBox(box, onBox) !== null && ray.origin.distanceTo(onBox) <= far);
}

let told = false;
/** A ray passes a model whose points were let go (freeArrays.js). The game casts none at those, so it says so once. */
function tellEmptied({ name }) {
  if (!told) console.error(`fastRays: a ray came to ${name}, whose points were let go once they were drawn. Add arrays=1 to the address to keep them.`);
  told = true;
}

/** Make every mesh's rays quick from here on. Call once, at the start. */
export function useFastRays() {
  THREE.Mesh.prototype.raycast = function raycast(raycaster, hits) {
    const { geometry } = this;
    if (isEmptied(geometry)) return tellEmptied(this);
    if (geometry.boundsTree) return geometry.boundsTree.raycastObject3D(this, raycaster, hits);
    if (geometry.userData.treePending) return undefined;
    // A skinned or morphed mesh moves under its tree.
    if (triangles(geometry) < SMALL_TRIANGLES || this.isSkinnedMesh || this.morphTargetInfluences) return slowRaycast.call(this, raycaster, hits);
    if (!comesNear(raycaster, this)) return undefined;
    if (geometry.userData.treePending == null) buildTree(geometry); // false once a build failed
    return slowRaycast.call(this, raycaster, hits);
  };
}
