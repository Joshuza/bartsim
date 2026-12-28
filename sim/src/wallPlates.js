// The white name plates on a station's walls take the baked light of the wall they hang on.
//
// The builders make a plate as a fixture, which the bake leaves out (blender/station_baking.py bake_chunks: fixtures,
// signs and adverts do not light the bake). With no light of its own, the game lit it from the station's probe alone
// (stationProbe.js), an average of the whole hall: a third of the wall's light, and brown from the floor tiles. Powell's
// and Montgomery's plates drew brown grey on their white walls. The plates at 12th St and 19th St glowed a little to make
// up for it (blender/oakland_signs.py), Embarcadero's too (market_signs.py PLATE_TONE).
//
// A plate stands a few centimetres off its wall, so the light falling on it is the wall's own. The wall's light map is dark
// right behind the plate, though, as a blurred patch in its shape. So a whole plate takes one place in the light map, just below
// its middle, where the wall is lit freely. One place, as corners on two pieces of the map would draw all that lies between.
// The plate draws with that light map as the wall does.
// Its glow goes, as the light it stood for is there now. A plate with no light-mapped wall behind it is left as it was.
import * as THREE from 'three';
import { createRest } from './nextFrame.js';

const PLATE = /^stn_name_plate(\.\d+)?$/; // the plate, not its letters (stn_name_plate_ink)
const LIFT_M = 0.05; // a corner's ray starts this far in front of the face it is on
const REACH_M = 0.3; // and finds the wall within this: plates stand 1 to 3 cm off it
const CLEAR_M = 0.15; // the light is read this far under the plate, clear of the baked shade
const PLATE_WIDE_M = 2.5; // corners this close along the wall, and PLATE_HIGH_M in height, are of one plate
const PLATE_HIGH_M = 1;

const ray = new THREE.Ray();
const hit = new THREE.Vector3();
const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
const bary = new THREE.Vector3();
const way = new THREE.Box3(); // round the ray's reach

/** The plate's corners in the model's space, each with the way its face looks. */
function corners(plate) {
  const { position, normal } = plate.geometry.attributes;
  const normalMatrix = new THREE.Matrix3().getNormalMatrix(plate.matrixWorld);
  return Array.from({ length: position.count }, (_, i) => ({
    at: new THREE.Vector3().fromBufferAttribute(position, i).applyMatrix4(plate.matrixWorld),
    facing: new THREE.Vector3().fromBufferAttribute(normal, i).applyMatrix3(normalMatrix).normalize(),
  }));
}

/** The wall's triangles that come within REACH_M of the plate, with their corners in the model's space. */
function wallTriangles(walls, plateBox) {
  const found = [];
  const inverse = new THREE.Matrix4();
  for (const wall of walls) {
    // Tested in the wall's own space, with no new objects a triangle: a piece of a station has some 10 000.
    const near = plateBox.clone().expandByScalar(REACH_M).applyMatrix4(inverse.copy(wall.matrixWorld).invert());
    const { position, uv1 } = wall.geometry.attributes;
    const index = wall.geometry.index;
    const count = (index ?? position).count;
    const { min, max } = near;
    const off = (lo, hi, p, q, r) => (p < lo && q < lo && r < lo) || (p > hi && q > hi && r > hi);
    for (let t = 0; t < count; t += 3) {
      const i = index ? index.getX(t) : t, j = index ? index.getX(t + 1) : t + 1, k = index ? index.getX(t + 2) : t + 2;
      if (off(min.y, max.y, position.getY(i), position.getY(j), position.getY(k))) continue;
      if (off(min.x, max.x, position.getX(i), position.getX(j), position.getX(k))) continue;
      if (off(min.z, max.z, position.getZ(i), position.getZ(j), position.getZ(k))) continue;
      const ids = [i, j, k];
      const points = ids.map((i) => new THREE.Vector3().fromBufferAttribute(position, i).applyMatrix4(wall.matrixWorld));
      const box = new THREE.Box3().setFromPoints(points);
      found.push({ points, box, uvs: ids.map((i) => new THREE.Vector2().fromBufferAttribute(uv1, i)), material: wall.material });
    }
  }
  return found;
}

/** The box round the plate this corner is on: one mesh holds all the plates of a piece of wall. */
function plateBoxAt(corner, spots) {
  const box = new THREE.Box3();
  for (const { at } of spots) {
    const dx = at.x - corner.at.x, dz = at.z - corner.at.z;
    if (dx * dx + dz * dz < PLATE_WIDE_M ** 2 && Math.abs(at.y - corner.at.y) < PLATE_HIGH_M) box.expandByPoint(at);
  }
  return box;
}

/** For each corner, where the wall behind just below the middle of its plate is in the light map, else behind the corner itself, or null. */
function findBehind(spots, walls) {
  // Each plate has the triangles near it alone: a piece's plates stand along 30 m, and the box round them all held most of
  // the piece, as the stations lie at an angle. Montgomery's took 39 ms of one frame.
  const near = new Map();
  return spots.map((corner) => {
    const box = plateBoxAt(corner, spots);
    const key = [...box.min, ...box.max].join();
    if (!near.has(key)) near.set(key, wallTriangles(walls, box));
    const below = { at: box.getCenter(new THREE.Vector3()).setY(box.min.y - CLEAR_M), facing: corner.facing };
    return behind(below, near.get(key)) ?? behind(corner, near.get(key));
  });
}

/** Where in the wall's light map the wall straight behind this corner is, or null. */
function behind(corner, triangles) {
  ray.origin.copy(corner.at).addScaledVector(corner.facing, LIFT_M);
  ray.direction.copy(corner.facing).negate();
  // Most triangles are of the wall behind other plates: only those the ray can reach are tried (71 ms in one frame at Powell).
  way.makeEmpty().expandByPoint(ray.origin).expandByPoint(ray.at(LIFT_M + REACH_M, hit)).expandByScalar(0.001);
  let best = null;
  for (const triangle of triangles) {
    if (!way.intersectsBox(triangle.box)) continue;
    a.copy(triangle.points[0]); b.copy(triangle.points[1]); c.copy(triangle.points[2]);
    if (!ray.intersectTriangle(a, b, c, true, hit)) continue; // a wall's face looks at its plate
    const distance = hit.distanceTo(ray.origin);
    if (distance > LIFT_M + REACH_M || (best && distance >= best.distance)) continue;
    THREE.Triangle.getBarycoord(hit, a, b, c, bary);
    const uv = new THREE.Vector2()
      .addScaledVector(triangle.uvs[0], bary.x).addScaledVector(triangle.uvs[1], bary.y).addScaledVector(triangle.uvs[2], bary.z);
    best = { distance, uv, material: triangle.material };
  }
  return best;
}

/**
 * Give each name plate in a loaded model the baked light of the wall behind it. Call after bakedLightAsLightMap
 * (textures.js) and before the model's other light steps, which then treat the plate as they treat its wall.
 * @param {THREE.Object3D} root
 * @param {number} [sliceMs] how long to work before letting a frame be drawn
 * @returns {Promise<number>} how many plate meshes took a wall's light
 */
export async function lightPlatesAsWall(root, sliceMs) {
  const rest = createRest(sliceMs);
  const plates = [];
  root.traverse((o) => o.isMesh && !Array.isArray(o.material) && PLATE.test(o.material.name) && plates.push(o));
  if (!plates.length) return 0;
  root.updateMatrixWorld(true);
  let lit = 0;
  for (const plate of plates) {
    await rest();
    // A plate is joined to the wall's piece of the station, so its wall is among the other meshes of that piece.
    const walls = (plate.parent ?? root).children.filter((o) => o.isMesh && o !== plate && o.material?.lightMap && o.geometry.attributes.uv1);
    if (!walls.length || !plate.geometry.attributes.normal) continue;
    const spots = corners(plate);
    const found = findBehind(spots, walls);
    // One light map a plate: that of the wall behind most of its corners.
    const votes = new Map();
    for (const f of found) if (f) votes.set(f.material, (votes.get(f.material) ?? 0) + 1);
    if (!votes.size) continue;
    const wall = [...votes].sort((x, y) => y[1] - x[1])[0][0];
    const own = found.map((f) => (f?.material.lightMap === wall.lightMap ? f.uv : null));
    // A corner on a face with no wall straight behind it (the edges, the back) takes the place of the nearest that has one.
    const placed = spots.filter((_, i) => own[i]);
    const uv1 = spots.flatMap((corner, i) => {
      if (own[i]) return own[i].toArray();
      let nearest = 0;
      placed.forEach((p, k) => { if (p.at.distanceToSquared(corner.at) < placed[nearest].at.distanceToSquared(corner.at)) nearest = k; });
      return own[spots.indexOf(placed[nearest])].toArray();
    });
    plate.geometry.setAttribute('uv1', new THREE.Float32BufferAttribute(uv1, 2));
    const material = plate.material.clone(); // the plates of every piece share one material, and each piece has its own light map
    material.defines = { ...plate.material.defines }; // clone() drops them, the sRGB decode among them (textures.js)
    material.lightMap = wall.lightMap;
    material.lightMapIntensity = wall.lightMapIntensity;
    material.userData = { ...material.userData, baked_light: wall.userData.baked_light };
    if (wall.defines && 'DECODE_LIGHT_MAP' in wall.defines) material.defines = { ...material.defines, DECODE_LIGHT_MAP: '' };
    material.emissive.setRGB(0, 0, 0);
    material.emissiveMap = null;
    plate.material = material;
    lit++;
  }
  await rest();
  return lit;
}
