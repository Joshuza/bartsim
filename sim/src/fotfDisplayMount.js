// Older D-car exports baked a 15-degree turn into the right side of the display housing.
// Straighten that part of the cab and its screen together until those exports are replaced.
import { Matrix4, Mesh, MeshStandardMaterial, PlaneGeometry, Vector3 } from 'three';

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


const SCREEN_WIDTH = 0.345;
const SCREEN_HEIGHT = SCREEN_WIDTH * 3 / 4;
const CENTRES_X = [-0.722, -1.138];
const DASH_FOOT_Y = 1.745;
const FACE_OFFSET = 0.02; // clears the original bezel screws and indicator
const BEZEL = 0.032;
const SCREEN_FOOT = 0.035;

export function fitFotfDisplayPair(cab) {
  const screens = ['cab_display_main', 'cab_display_side'].map((name) => meshOf(cab.getObjectByName(name)));
  if (screens.some((screen) => !screen?.geometry.attributes.uv)) return;

  cab.updateWorldMatrix(true, true);
  const fromWorld = cab.matrixWorld.clone().invert();
  const toCab = (mesh) => new Matrix4().multiplyMatrices(fromWorld, mesh.matrixWorld);
  const modelWidth = (screen) => {
    const { position } = screen.geometry.attributes;
    const matrix = toCab(screen);
    let lo = Infinity;
    let hi = -Infinity;
    const point = new Vector3();
    for (let i = 0; i < position.count; i++) {
      const x = point.fromBufferAttribute(position, i).applyMatrix4(matrix).x;
      lo = Math.min(lo, x);
      hi = Math.max(hi, x);
    }
    return hi - lo;
  };
  if (screens.every((screen) => Math.abs(modelWidth(screen) - SCREEN_WIDTH) < EPS)) return;

  flattenFotfDisplayMount(cab);
  const right = new Vector3(-1, 0, 0);
  const face = new Vector3().fromBufferAttribute(screens[0].geometry.attributes.normal, 0).transformDirection(toCab(screens[0]));
  const up = face.clone().cross(right).normalize();
  const onDash = (x, rise, depth) => new Vector3(x, DASH_FOOT_Y, FOOT_Z).addScaledVector(up, rise).addScaledVector(face, depth);

  // The export bakes the old bezels into the cab body. A single slim fascia covers
  // them and fits the same sloping face as the larger screens.
  const fascia = new Mesh(new PlaneGeometry(0.855, 0.34), new MeshStandardMaterial({ color: 0x272b31, roughness: 0.75 }));
  fascia.name = 'cab_display_fascia';
  fascia.position.copy(onDash(-0.93, 0.193, FACE_OFFSET));
  fascia.quaternion.setFromRotationMatrix(new Matrix4().makeBasis(right, up, face));
  cab.add(fascia);

  screens.forEach((mesh, index) => {
    const fromCab = toCab(mesh).invert();
    const geometry = mesh.geometry.clone();
    const { position, uv } = geometry.attributes;
    const centre = onDash(CENTRES_X[index], SCREEN_FOOT + BEZEL + SCREEN_HEIGHT / 2, FACE_OFFSET + 0.001);
    const point = new Vector3();
    for (let i = 0; i < position.count; i++) {
      point.copy(centre)
        .addScaledVector(right, (uv.getX(i) - 0.5) * SCREEN_WIDTH)
        .addScaledVector(up, (0.5 - uv.getY(i)) * SCREEN_HEIGHT)
        .applyMatrix4(fromCab);
      position.setXYZ(i, point.x, point.y, point.z);
    }
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    mesh.geometry = geometry;
  });
}
