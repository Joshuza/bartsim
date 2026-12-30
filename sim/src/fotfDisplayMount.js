// Older D-car exports baked a 15-degree turn into the right side of the display housing.
// Straighten that part of the cab and its screen together until those exports are replaced.
import { Matrix4, Vector3 } from 'three';

const SPLIT_X = -1.04;
const FOOT_Z = -0.50; // glTF Z points toward the front
const TURN = Math.PI / 12;
const MITRE = Math.tan(TURN / 2);
const COS = Math.cos(TURN);
const SIN = Math.sin(TURN);
const EPS = 0.001;

function meshOf(node) {
  let mesh;
  node?.traverse((part) => { if (part.isMesh && part.geometry.attributes.normal) mesh ??= part; });
  return mesh;
}

export function flattenFotfDisplayMount(cab) {
  const main = meshOf(cab.getObjectByName('cab_display_main'));
  const side = meshOf(cab.getObjectByName('cab_display_side'));
  const body = cab.getObjectByName('cab_body');
  if (!main || !side || !body) return;

  cab.updateWorldMatrix(true, true);
  const fromWorld = cab.matrixWorld.clone().invert();
  const localToCab = (mesh) => new Matrix4().multiplyMatrices(fromWorld, mesh.matrixWorld);
  const face = (mesh) => new Vector3().fromBufferAttribute(mesh.geometry.attributes.normal, 0).transformDirection(localToCab(mesh));
  if (face(main).dot(face(side)) > 0.999) return; // already a flat export

  const point = new Vector3();
  const direction = new Vector3();
  function straighten(mesh) {
    if (!mesh.isMesh) return;
    const toCab = localToCab(mesh);
    const toMesh = toCab.clone().invert();
    const geometry = mesh.geometry;
    const { position, normal } = geometry.attributes;
    let copy;
    for (let i = 0; i < position.count; i++) {
      point.fromBufferAttribute(position, i).applyMatrix4(toCab);
      const x = point.x - SPLIT_X;
      const z = point.z - FOOT_Z;
      const along = COS * x + SIN * z;
      const depth = -SIN * x + COS * z;
      const seam = x + z * MITRE;
      // The right housing, its bevel and the adjacent edge of the pale plate.
      if (mesh !== side && (point.y < 1.744 || point.y > 2.082 ||
          along < -0.328 || depth < -0.012 || depth > 0.266 || seam > EPS)) continue;

      copy ??= geometry.clone();
      const atSeam = mesh !== side && Math.abs(seam) <= EPS;
      point.x = SPLIT_X + (atSeam ? 0 : along);
      point.z = FOOT_Z + (atSeam ? z : depth);
      // Match the rebuilt housing's trimmed back edge under the curved windshield.
      if (mesh !== side && point.x <= -1.359) point.z = Math.min(point.z, -0.279);
      point.applyMatrix4(toMesh);
      copy.attributes.position.setXYZ(i, point.x, point.y, point.z);
      if (normal && !atSeam) {
        direction.fromBufferAttribute(normal, i).transformDirection(toCab);
        const { x: nx, y: ny, z: nz } = direction;
        direction.set(COS * nx + SIN * nz, ny, -SIN * nx + COS * nz).transformDirection(toMesh);
        copy.attributes.normal.setXYZ(i, direction.x, direction.y, direction.z);
      }
    }
    if (copy) {
      copy.computeBoundingBox();
      copy.computeBoundingSphere();
      mesh.geometry = copy;
    }
  }
  body.traverse(straighten);
  straighten(side);
}
