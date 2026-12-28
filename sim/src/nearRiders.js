// The few riders nearest the camera, with every triangle they have, sitting and standing.
//
// The riders in the trains are thinned to about 1,100 triangles each (riders.js), so that hundreds can be drawn at
// once. From the next seat, 1 to 2 m away, that tore the corners of their eyes, mouths and fingers. So whoever sits within
// NEAR_M of the camera is drawn as their own full body from people.glb, which the platforms have loaded already: there is
// nothing more to download. It plays the sitting clip that the thinned body is one moment of (blender/build_riders.py),
// so they breathe and shift a little too. Standing riders tore the same way within 1.5 m, fingers into long spikes and
// shoes into shards, so they have full bodies too: in the moment of their idle, phone or call clip that their
// thinned body is, still, with the right arm bent to the pole or strap as build_riders.py bent it (bendArm).
//
// Placement and animation only: no geometry is made here.
import * as THREE from 'three';

export const NEAR_M = 4;
export const MOST_NEAR = 6; // full bodies at once
const HANDS_FREE = ''; // the kind of a standing rider with nothing in the right hand (riders.js FREE)
// Riders whose feet riders.glb alone moves would stay as they are, as their full body would put the feet back. None do
// now: the Rocketbox sitters' heels hang 5 to 14 mm in their own clips,
// too little to see, and the men's left foot, which their clip spreads 47 cm out, is drawn in within people.glb's own
// sitting clips (blender/build_people_rocketbox.py drawn_in).
const FEET_SET_DOWN = new Set();
const LONGEST_STEP_S = 0.1;
// So far ahead of where the thinned body sits does a full body sit. Lined up on their backmost points, an arm at the
// side of the seat, beside its back's edge, still sank up to 6 cm behind the face of the pad, and from the seat behind
// the skin showed at the shell's edge. Their knees keep 4 cm or
// more from the seat ahead (r2224/near.log).
export const CLEAR_M = 0.03;
// as blender/build_riders.py: a standing person's feet are what is lower than this, and the clips its standers take in
// turn, by person and by what the hand holds
const FEET_M = 0.12;
const STAND_POSES = ['idle', 'phone', 'call'];
/** The clip a stander stands still in, at its middle (build_riders.py standers): by their number, "07", and what the hand holds. */
export const standingClip = (number, kind) => STAND_POSES[(Number(number) - 1 + kind.length) % STAND_POSES.length];
// A full standing body this far off its thinned one anywhere (another moment of the clip, say) is left out
export const FITS_M = 0.06;

const box = new THREE.Box3();

/** How far the body, sitting as it does now, must slide ahead to sit where the thinned one does: their backs at one place. */
export function slideTo(thinned, body) {
  if (!thinned.boundingBox) thinned.computeBoundingBox();
  body.computeBoundingBox(); // as its bones bend it now
  return thinned.boundingBox.min.z - box.copy(body.boundingBox).applyMatrix4(body.matrixWorld).min.z;
}

/** The middle between the feet, on the floor, of points x, y, z in a row. */
function feetOf(points) {
  let floor = Infinity;
  for (let i = 1; i < points.length; i += 3) floor = Math.min(floor, points[i]);
  box.makeEmpty();
  for (let i = 0; i < points.length; i += 3) if (points[i + 1] < floor + FEET_M) box.expandByPoint(where.set(points[i], floor, points[i + 2]));
  return box.getCenter(new THREE.Vector3());
}

const where = new THREE.Vector3();

/** The body's points as its bones bend it now, in its parent's frame. */
function pointsOf(body) {
  const points = new Float32Array(body.geometry.attributes.position.count * 3);
  for (let i = 0; i < points.length / 3; i++) body.getVertexPosition(i, where).applyMatrix4(body.matrixWorld).toArray(points, 3 * i);
  return points;
}

/** Turn a bone about its own head so that `from` points as `to` does, both in the world. */
function turn(bone, from, to) {
  const parent = bone.parent.getWorldQuaternion(new THREE.Quaternion());
  const spin = new THREE.Quaternion().setFromUnitVectors(from.normalize(), to.normalize());
  bone.quaternion.premultiply(parent.clone().invert().multiply(spin).multiply(parent));
  bone.updateMatrixWorld(true);
}

/**
 * Put the right wrist at `goal` by turning the upper arm and forearm, the elbow kept in the plane the clip bends it
 * in: blender/build_riders.py bend_arm, which bent the thinned standers. @returns {number} how far it missed, in metres
 */
export function bendArm(obj, person, goal) {
  const [upper, fore, hand] = ['Arm', 'ForeArm', 'Hand'].map((b) => obj.getObjectByName(`${person}_Right${b}`));
  if (!upper || !fore || !hand) return Infinity;
  const at = (bone) => bone.getWorldPosition(new THREE.Vector3());
  const shoulder = at(upper);
  let elbow = at(fore);
  let wrist = at(hand);
  const a = elbow.distanceTo(shoulder);
  const b = wrist.distanceTo(elbow);
  const along = goal.clone().sub(shoulder);
  const d = Math.min(along.length(), a + b - 1e-4);
  along.normalize();
  const bend = elbow.clone().sub(shoulder).cross(wrist.clone().sub(shoulder));
  if (bend.length() < 1e-6) bend.set(0, 1, 0).cross(along);
  const out = bend.normalize().cross(along).normalize();
  if (out.dot(elbow.clone().sub(shoulder)) < 0) out.negate(); // the elbow stays on the side it was
  const x = (a * a - b * b + d * d) / (2 * d);
  const bent = shoulder.clone().addScaledVector(along, x).addScaledVector(out, Math.sqrt(Math.max(0, a * a - x * x)));
  turn(upper, elbow.clone().sub(shoulder), bent.sub(shoulder));
  elbow = at(fore);
  wrist = at(hand);
  turn(fore, wrist.sub(elbow), goal.clone().sub(elbow));
  return at(hand).distanceTo(goal);
}

/**
 * A standing person's full body, still as their thinned one stands, or null if it does not fit it within FITS_M.
 * shift: what moves the full body, as it stands at its origin, onto the thinned one.
 * @returns {null | {obj: THREE.Object3D, body: THREE.SkinnedMesh, moved: () => void, shift: THREE.Vector3, inSeat: THREE.Matrix4}}
 */
function standingCopy({ name, geometry, wrist }, kind, sitter) {
  const number = name.match(/(\d\d)$/)?.[1];
  if (!number) return null;
  const person = `person${number}`;
  const copy = sitter(person, standingClip(number, kind));
  if (!copy) return null;
  const { obj, body, mixer, seconds, moved } = copy;
  mixer.setTime(seconds / 2);
  moved();
  const thin = geometry.attributes.position.array;
  // the thinned body's frame puts the middle between its feet at the origin (build_riders.py on_their_feet), and a
  // hands-free one off the wall (riders.js offTheWall): the full body is put the same way, by its own feet
  const shift = feetOf(thin).sub(feetOf(pointsOf(body)));
  if (wrist && bendArm(obj, person, new THREE.Vector3().fromArray(wrist).sub(shift)) > FITS_M) return null;
  moved();
  const full = new THREE.Box3().setFromArray(pointsOf(body)).translate(shift);
  const thinBox = new THREE.Box3().setFromArray(thin);
  if (full.min.distanceTo(thinBox.min) > FITS_M || full.max.distanceTo(thinBox.max) > FITS_M) return null;
  return { obj, body, moved, shift, inSeat: new THREE.Matrix4().makeTranslation(shift.x, shift.y, shift.z).multiply(body.matrixWorld) };
}

/**
 * @param {THREE.Scene} scene
 * @param {{name: string, geometry: THREE.BufferGeometry}[]} sitting the thinned sitting bodies, "rider01" and so on
 * @param {(name: string, clip: string) => null | {obj: THREE.Object3D, body: THREE.SkinnedMesh, mixer: THREE.AnimationMixer, seconds: number, moved: () => void}} sitter
 *   a copy of a person in their sitting clip (people.js)
 * @param {THREE.Material} material
 * @param {Object<string, {name: string, geometry: THREE.BufferGeometry, wrist?: number[]}[]>} [standing] the thinned standing
 *   bodies by what the right hand holds ('' for nothing, pole, up), "stander01" and so on, wrist where it holds on
 *   (riders.glb's extras)
 */
export function createNearRiders(scene, sitting, sitter, material, standing = {}) {
  // by their number among the sitting bodies; null where there is no full body to show
  const full = sitting.map(({ name, geometry }) => {
    const number = name.match(/^rider(\d\d)/)?.[1];
    if (!number || FEET_SET_DOWN.has(number)) return null;
    const copy = sitter(`person${number}`, 'sitphone'); // as build_riders.py main() poses them
    if (!copy) return null;
    const { obj, body, mixer, seconds, moved } = copy;
    mixer.setTime(seconds / 2); // the moment of the thinned body
    moved();
    // The bones stay at the origin and only the body is put in the car: worked out in the world, 8 to 33 km from its
    // origin, 32-bit bones would shake by 1 to 2 mm (carBatch.js standAtCamera).
    const inSeat = new THREE.Matrix4().makeTranslation(0, 0, slideTo(geometry, body) + CLEAR_M).multiply(body.matrixWorld);
    body.material = material;
    body.frustumCulled = false; // it is within NEAR_M, and three.js would look for it at the origin
    obj.visible = false;
    scene.add(obj);
    return { obj, body, mixer, moved, inSeat, at: new THREE.Matrix4(), used: false };
  });
  // by what the hand holds, then by their number among those bodies; they stand still (no mixer)
  const standingFull = (one, kind) => {
    const copy = standingCopy(one, kind, sitter);
    if (!copy) return null;
    copy.body.material = material;
    copy.body.frustumCulled = false;
    copy.obj.visible = false;
    scene.add(copy.obj);
    return { ...copy, mixer: null, at: new THREE.Matrix4(), used: false };
  };
  const pools = { sitting: full };
  for (const [kind, list] of Object.entries(standing)) pools[kind] = list.map((one) => standingFull(one, kind));
  // A second of each standing hands free, as boarders are taken on: one who boards near a rider of the same look took
  // that rider's full body, and the rider became thinned in sight, 2.8 m away.
  const twins = { [HANDS_FREE]: (standing[HANDS_FREE] ?? []).map((one, i) => (pools[HANDS_FREE][i] ? standingFull(one, HANDS_FREE) : null)) };
  const every = [...Object.values(pools), ...Object.values(twins)].flat().filter(Boolean);
  // The sitting riders within reach this frame, nearest first once sorted. Kept and reused, so nothing new is made per frame.
  const inReach = [];
  let reached = 0;
  const nearer = (a, b) => a.far - b.far;
  let count = 0;
  let last = null;
  return {
    /** One of them, to warm their shader while loading: they differ only in their shape. */
    first: full.find(Boolean)?.obj,
    get count() {
      return count;
    },
    /** Offered this frame: those of them choose() does not draw in full still need a place among the thinned. */
    get offered() {
      return reached;
    },
    /**
     * What moves a person standing in their clip, as the thinned body of this kind and number stands, onto that body,
     * or null without a full body (a boarder becomes one where they stopped).
     * @returns {THREE.Vector3 | null}
     */
    shiftOf(kind, person) {
      return pools[kind]?.[person]?.shift ?? null;
    },
    /** Those on show, for the tests. */
    shown: () => every.filter((one) => one.obj.visible),
    /** Before the riders of a frame are placed. */
    begin() {
      count = reached = 0;
      for (const entry of inReach) entry.far = Infinity;
      for (const one of every) one.used = false;
    },
    /**
     * Keep a person at `world` for choose(), this far from the camera; kind: 'sitting' or what a standing one holds.
     * @returns {boolean} false: draw the thinned body
     */
    offer(person, world, distanceM, kind = 'sitting') {
      if (!pools[kind]?.[person] || distanceM > NEAR_M) return false;
      if (reached === inReach.length) inReach.push({ person, kind, far: 0, world: new THREE.Matrix4() });
      const entry = inReach[reached++];
      entry.person = person;
      entry.kind = kind;
      entry.far = distanceM;
      entry.world.copy(world);
      return true;
    },
    /**
     * Once all are offered: the nearest get the full bodies, whatever the order of their seats.
     * @param {(person: number, world: THREE.Matrix4, kind: string) => void} thinned draws one of the others
     */
    choose(thinned) {
      inReach.sort(nearer);
      for (let i = 0; i < reached; i++) {
        const { person, world, kind } = inReach[i];
        const first = pools[kind][person];
        const one = first.used ? twins[kind]?.[person] : first;
        if (!one || one.used || count >= MOST_NEAR) {
          thinned(person, world, kind);
          continue;
        }
        one.used = true;
        count++;
        one.at.multiplyMatrices(world, one.inSeat);
      }
    },
    /** After them: move those shown on in their clips. @param {number} nowS */
    end(nowS) {
      const dt = last === null ? 0 : Math.min(Math.max(nowS - last, 0), LONGEST_STEP_S);
      last = nowS;
      for (const one of every) {
        one.obj.visible = one.used;
        if (!one.used) continue;
        if (one.mixer) {
          one.mixer.update(dt);
          one.moved(); // which puts the body at the origin again
        }
        one.body.matrixWorld.copy(one.at);
      }
    },
  };
}
