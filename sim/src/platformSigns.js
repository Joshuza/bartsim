// The red LED platform signs in the station models, made to show the trains due.
//
// Every station builder gives its sign faces a material named stn_<x>_led, stn_led_red or
// stn_led_sign (blender/station_open.py led_board, station_kit_mission.py, the SF builders'
// hanging boards). Some faces are thin lit boxes, some are the words "ANTIOCH" and
// "10 CAR, 3 DOOR" set as text, and Balboa Park's is a drawn picture. When a station loads,
// each such mesh's triangles are grouped into signs, each sign's face is fitted (signFaces), and
// the mesh's geometry becomes flat quads over those faces with UVs into one shared atlas.
//
// The atlas is one small texture with one texel per LED dot (platformSignText.js sets the words), a
// stack of slots, one for each group of signs that shows the same thing. A board shows one platform's
// trains (platformTracks.js).
// One material draws every sign: black, lit by the atlas through its emissive map, with the dots
// rounded in the shader. So signs add no draw calls and no shader once the first station is in,
// and the texture is rewritten at most twice a second, only when a page changes.
// Three stations have BART's newer colour screens in the same cases: platformScreens.js draws those.
import * as THREE from 'three';
import { createRest } from './nextFrame.js';
import { CAR } from './config.js';
import { ownLineAround } from './otherTrainsSchedule.js';
import { BLINK, SIGN, blinkDark, ownTrackTrains, ownTrainAt, pageAt, pageDots, signPages } from './platformSignText.js';
import { SCREEN_SLOTS, createScreens, hasScreens, screenPages, screenUv } from './platformScreens.js';
import { boardOf, patternArrivals, sameWayArrivals, thirdTracks, tracksFor } from './platformTracks.js';
import { delaySeconds, runTimetable } from './ui/timetable.js';

/** The station builders' LED face materials (and not stn_ledge_sign). */
export const LED_MATERIAL = /^stn_(?:[a-z0-9]+_)?led(?:_red|_sign)?(?:\.\d+)?$/;

const ATLAS_W = SIGN.cols; // texels
const SLOTS = 51; // sign groups the atlas holds at once; the oldest is reused after that
const FLAG_VECS = Math.ceil(SLOTS / 4); // the flash flags, four to a uniform vec4
const ATLAS_H = 2048; // SLOTS * SIGN.rows, rounded up
const UPDATE_S = 0.5; // the texture is rewritten at most this often
const NEAR_M = 1500; // only signs this close to the camera are kept up to date
const SCREEN_NEAR_M = 400; // the colour screens, all underground: from before the train is out of the tunnel
const JOIN_GAP_M = 0.3; // pieces closer than this are one sign (a board's two faces, a word's letters)
const LIFT_M = 0.002; // a quad sits this far off the face it covers
// A sign with more triangles than a board's lit faces can have (two boxes, 12 each) is set as letters.
const BOARD_TRIANGLES = 24;
const TEXT_SIGN_W = 1.5; // ASSUMED: lit width of a board whose model shows text (its case is 1.6 to 2 m)
// The text stands 0.085 m before the middle of a 0.16 m board (build_station_civic_center.py hanging()).
const TEXT_BOARD_DEPTH = 0.17;
// The builders' lit faces are 0.17 to 0.36 m high in a case of 0.45 to 0.6 m. On the photos the lit panel takes
// most of the case, so it grows this much to each side and to the top; the foot stays free for "PLATFORM 1".
const GROW_M = 0.05;
const LEAN_MIN = 0.02; // a board's faces lean out this much a metre before the words lean with them (blender/led_case.py)
const THIN_M = 0.05; // a lit face thinner than this lies on one side of a case, which is lit on both
const CASE_M = [0.1, 0.4]; // how deep such a case can be
const SAME_TRACK_M = 2; // the other way's trains use the same track (SFO)
const STATION_REACH_M = 250; // a sign further than this from every station centre is left dark
// Red without orange: the dots photographed at 12th Street and South San Francisco are near (220, 40, 55).
const LED_COLOUR = new THREE.Color(1.0, 0.01, 0.03);
const LED_INTENSITY = 2.5; // over 1, so the grade's bloom takes it as a light source (grade.js)

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a) => {
  const l = Math.hypot(...a) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};

/** Group triangles into pieces that share corners, then join pieces whose boxes come within JOIN_GAP_M. */
function clusterTriangles(p, tris) {
  const parent = tris.map((_, i) => i);
  const find = (i) => (parent[i] === i ? i : (parent[i] = find(parent[i])));
  const join = (a, b) => (parent[find(a)] = find(b));
  // A corner's place in whole millimetres from the mesh's low end, as one number: text keys took most of the time.
  const low = [Infinity, Infinity, Infinity];
  const high = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < p.length; i++) {
    low[i % 3] = Math.min(low[i % 3], p[i]);
    high[i % 3] = Math.max(high[i % 3], p[i]);
  }
  const mm = (v, k) => Math.round(p[3 * v + k] * 1000) - Math.round(low[k] * 1000);
  const [, tall, deep] = low.map((from, k) => Math.round(high[k] * 1000) - Math.round(from * 1000) + 1);
  const byCorner = new Map();
  tris.forEach((tri, t) =>
    tri.forEach((v) => {
      const key = (mm(v, 0) * deep + mm(v, 2)) * tall + mm(v, 1);
      if (byCorner.has(key)) join(t, byCorner.get(key));
      else byCorner.set(key, t);
    }),
  );
  const boxes = new Map();
  tris.forEach((tri, t) => {
    const r = find(t);
    const box = boxes.get(r) ?? { lo: [Infinity, Infinity, Infinity], hi: [-Infinity, -Infinity, -Infinity] };
    for (const v of tri) {
      for (let k = 0; k < 3; k++) {
        box.lo[k] = Math.min(box.lo[k], p[3 * v + k]);
        box.hi[k] = Math.max(box.hi[k], p[3 * v + k]);
      }
    }
    boxes.set(r, box);
  });
  // Every pair of pieces is compared. A sign has a few hundred letters at most, so this stays quick.
  const roots = [...boxes.keys()];
  const near = (a, b) => [0, 1, 2].every((k) => a.lo[k] - JOIN_GAP_M <= b.hi[k] && b.lo[k] - JOIN_GAP_M <= a.hi[k]);
  for (let i = 0; i < roots.length; i++) {
    for (let j = i + 1; j < roots.length; j++) if (near(boxes.get(roots[i]), boxes.get(roots[j]))) join(roots[i], roots[j]);
  }
  const groups = new Map();
  tris.forEach((tri, t) => {
    const r = find(t);
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r).push(tri);
  });
  return [...groups.values()];
}

/**
 * The lit face of each sign in a set of triangles (positions in metres, y up), fitted to SIGN's
 * shape: { centre, normal, right, width, height, depth, twoSided, lean }. A closed box lights both of
 * its big faces (two-sided); a flat face or a line of text lights the way its triangles face. The
 * lit area keeps the dots round, so it takes the face's full height or full width, whichever fits.
 * lean: how far a case that is wider at the top stands out more for each metre up; depth is then the one at the centre.
 * One at a time, so that adopt() can rest between them.
 * @param {ArrayLike<number>} p xyz per vertex
 * @param {ArrayLike<number> | null} index three vertices per triangle, or null for none
 */
export function* signFaces(p, index) {
  const count = index ? index.length / 3 : p.length / 9;
  const tris = Array.from({ length: count }, (_, t) => (index ? [index[3 * t], index[3 * t + 1], index[3 * t + 2]] : [3 * t, 3 * t + 1, 3 * t + 2]));
  const corner = (v) => [p[3 * v], p[3 * v + 1], p[3 * v + 2]];
  const aspect = SIGN.cols / SIGN.rows;
  for (const group of clusterTriangles(p, tris)) {
    // Facing: the area-weighted normal of a flat face or text. A closed box's cancels out, so it takes its biggest side.
    let sum = [0, 0, 0];
    let area = 0;
    let biggest = { a: 0, n: [1, 0, 0] };
    for (const [a, b, c] of group) {
      const n = cross(sub(corner(b), corner(a)), sub(corner(c), corner(a)));
      const a2 = Math.hypot(...n);
      sum = [sum[0] + n[0], sum[1] + n[1], sum[2] + n[2]];
      area += a2;
      if (a2 > biggest.a) biggest = { a: a2, n };
    }
    const twoSided = Math.hypot(...sum) < 0.5 * area;
    const facing = twoSided ? biggest.n : sum;
    const normal = unit([facing[0], 0, facing[2]]); // signs hang upright
    const right = unit(cross([0, 1, 0], normal)); // to the right of someone looking at the face
    const across = [Infinity, -Infinity];
    const up = [Infinity, -Infinity];
    const out = [Infinity, -Infinity];
    for (const tri of group) {
      for (const v of tri) {
        const q = corner(v);
        const x = dot(q, right);
        const z = dot(q, normal);
        across[0] = Math.min(across[0], x);
        across[1] = Math.max(across[1], x);
        up[0] = Math.min(up[0], q[1]);
        up[1] = Math.max(up[1], q[1]);
        out[0] = Math.min(out[0], z);
        out[1] = Math.max(out[1], z);
      }
    }
    // Text set on a board (Glen Park, the downtown SF stations), on one face or both, lights both faces of the
    // board behind it: the real boards show trains both ways (Cab Cam, Civic Center southbound stop).
    const text = group.length > BOARD_TRIANGLES;
    const [w0, h0, grown] = text ? [TEXT_SIGN_W, TEXT_SIGN_W / aspect, 0] : [across[1] - across[0] + 2 * GROW_M, up[1] - up[0] + GROW_M, GROW_M];
    const width = Math.min(w0, h0 * aspect);
    const depth = text && !twoSided ? TEXT_BOARD_DEPTH : out[1] - out[0];
    const tilt = twoSided && !text ? -biggest.n[1] / (Math.hypot(biggest.n[0], biggest.n[2]) || 1) : 0;
    const lean = Math.abs(tilt) < LEAN_MIN ? 0 : tilt;
    const mid = [(across[0] + across[1]) / 2, text && !twoSided ? out[1] - depth / 2 : (out[0] + out[1]) / 2];
    const centre = [0, 1, 2].map((k) => right[k] * mid[0] + normal[k] * mid[1]);
    centre[1] = (up[0] + up[1] + grown) / 2;
    const atCentre = depth - 2 * lean * ((lean > 0 ? up[1] : up[0]) - centre[1]);
    yield { centre, normal, right, width, height: width / aspect, depth: atCentre, twoSided: twoSided || text, lean };
  }
}

/** A slot's corners in the dots' atlas, bottom left and top right. */
const dotsUv = (slot) => [0, (slot * SIGN.rows) / ATLAS_H, SIGN.cols / ATLAS_W, ((slot + 1) * SIGN.rows) / ATLAS_H];

/**
 * Two triangles for each lit side of a face, in world space, with UVs over an atlas slot: slots[0] on the
 * side the face's normal points to, slots[1] on its back. uvOf gives a slot's corners, [u0, v0, u1, v1].
 */
export function signQuads(face, slots, uvOf = dotsUv) {
  const positions = [];
  const uvs = [];
  for (const side of face.twoSided ? [1, -1] : [1]) {
    const slot = slots[side > 0 ? 0 : 1];
    const [u0, v0, u1, v1] = uvOf(slot);
    const out = side * (face.depth / 2 + LIFT_M);
    const at = (x, y) => [0, 1, 2].map((k) => face.centre[k] + face.normal[k] * (out + side * (face.lean ?? 0) * y) + face.right[k] * side * x + (k === 1 ? y : 0));
    const hw = face.width / 2;
    const hh = face.height / 2;
    const [bl, br, tr, tl] = [at(-hw, -hh), at(hw, -hh), at(hw, hh), at(-hw, hh)];
    positions.push(...bl, ...br, ...tr, ...bl, ...tr, ...tl);
    uvs.push(u0, v0, u1, v0, u1, v1, u0, v0, u1, v1, u0, v1);
  }
  return { positions, uvs };
}

const ray = new THREE.Raycaster();
// three.js's own test, kept before the game puts in its quick rays (fastRays.js): those pass a big mesh from the
// second ray until its triangles are sorted, and a station's signs are fitted before that.
const plainRaycast = THREE.Mesh.prototype.raycast;

// Each mesh's box in the world, for overCase to pass over the meshes nowhere near a sign.
const worldBoxes = new WeakMap();
function worldBox(mesh) {
  if (!worldBoxes.has(mesh)) {
    if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
    worldBoxes.set(mesh, mesh.geometry.boundingBox.clone().applyMatrix4(mesh.matrixWorld));
  }
  return worldBoxes.get(mesh);
}

/** How far from the ray's start it first meets one of the meshes, or null. */
function firstHit(meshes) {
  const hits = [];
  for (const mesh of meshes) plainRaycast.call(mesh, ray, hits);
  return hits.length ? Math.min(...hits.map((h) => h.distance)) : null;
}

/**
 * A lit face on one side of its case, made as deep as the case, so that both of the board's sides are lit.
 * The case is found with a ray back to the lit face, from behind a flat one and from either side of a box.
 * Any other face comes back as it is.
 * @param {object} face from signFaces
 * @param {THREE.Object3D[]} others the model's meshes that are not lit faces
 */
function overCase(face, others) {
  if (face.depth > THIN_M) return face;
  // Only the meshes whose box comes within the case's depth: three.js tries every triangle of a mesh whose box the
  // endless line of the ray crosses, so a station's long platforms took 20 to 100 ms a model.
  const near = new THREE.Box3().setFromCenterAndSize(new THREE.Vector3(...face.centre), new THREE.Vector3().setScalar(2 * CASE_M[1]));
  const nearby = others.filter((mesh) => worldBox(mesh).intersectsBox(near));
  const normal = new THREE.Vector3(...face.normal);
  for (const side of face.twoSided ? [1, -1] : [-1]) {
    const out = normal.clone().multiplyScalar(side);
    ray.set(new THREE.Vector3(...face.centre).addScaledVector(out, CASE_M[1]), out.clone().negate());
    ray.far = CASE_M[1] - CASE_M[0];
    const distance = firstHit(nearby);
    if (distance === null) continue;
    const back = CASE_M[1] - distance; // from the lit box's middle to the case's far side
    const centre = face.centre.map((v, k) => v + (face.normal[k] * side * (back - face.depth / 2)) / 2);
    return { ...face, centre, depth: back + face.depth / 2, twoSided: true };
  }
  return face;
}

/**
 * The sign material: black, lit through the atlas, each texel drawn as a round LED dot. A slot whose flag in
 * uniforms.signFlash is set goes dark while uniforms.signDark is: the flashing costs no texture rewrite.
 */
function signMaterial(atlas, uniforms) {
  const material = new THREE.MeshLambertMaterial({ color: 0x080808, emissive: LED_COLOUR, emissiveIntensity: LED_INTENSITY, emissiveMap: atlas });
  material.onBeforeCompile = (shader) => {
    if (!shader.fragmentShader.includes('#include <emissivemap_fragment>')) throw new Error('three.js changed the emissive map chunk: platform signs need a new anchor');
    Object.assign(shader.uniforms, uniforms);
    shader.fragmentShader = `uniform float signDark;\nuniform vec4 signFlash[${FLAG_VECS}];\n${shader.fragmentShader}`.replace(
      '#include <emissivemap_fragment>',
      `vec2 ledDot = vEmissiveMapUv * vec2(${ATLAS_W}.0, ${ATLAS_H}.0);
      float ledBlur = clamp(length(fwidth(ledDot)) - 0.5, 0.0, 1.0); // dots smaller than a pixel show their mean
      float ledMask = mix(1.0 - smoothstep(0.3, 0.45, length(fract(ledDot) - 0.5)), 0.5, ledBlur);
      int signSlot = int(floor(ledDot.y / ${SIGN.rows}.0));
      float signLit = signDark > 0.5 && signSlot < ${SLOTS} && signFlash[signSlot / 4][signSlot % 4] > 0.5 ? 0.0 : 1.0;
      totalEmissiveRadiance *= texture2D(emissiveMap, vEmissiveMapUv).r * ledMask * signLit;`,
    );
  };
  material.customProgramCacheKey = () => 'platform-sign-dots';
  material.userData.shared = true; // models.js leaves it alone when a station is freed
  return material;
}

/** Offset of point p left of the track at s (track.js frame: x east, z minus north). */
function leftOf(track, s, p) {
  const a = track.at(s - 1);
  const b = track.at(s + 1);
  const t = unit([b[0] - a[0], 0, b[2] - a[2]]);
  const q = track.at(s);
  return (p[0] - q[0]) * t[2] - (p[2] - q[2]) * t[0];
}

/** The arclength of a track's point nearest p, searched along a station's platform. */
function nearestS(track, station, p) {
  let best = { s: station.s_center, d: Infinity };
  for (let s = station.s_platform_start - 60; s <= station.s_platform_end + 60; s += 1) {
    const q = track.at(s);
    const d = Math.hypot(p[0] - q[0], p[2] - q[2]);
    if (d < best.d) best = { s, d };
  }
  return best.s;
}

/**
 * @param {object} track the run's track (track.js), its stations the trip's
 * @param {object} run
 * @param {() => object | null} otherTrains the other track's trains (otherTrains.js), once loaded
 * @param {object[]} [table] the run's timetable
 * @param {() => object | null} [sameWay] BART's timetable of the player's own direction, while other trains run
 * @param {() => number | null} [departure] when the player's train leaves its first station, seconds after
 *   midnight (game.js departureS): with sameWay, the boards list only the trains of its line BART runs that day
 */
export function createPlatformSigns(track, run, otherTrains, table = runTimetable(track), sameWay = () => null, departure = () => null) {
  let around = { timetable: null, startS: null, counts: undefined }; // ownLineCounts', worked out again only when they change
  /** How many trains of the player's line run in front of its own that day and behind it, and their cars, or undefined (no limit). */
  function ownLineCounts() {
    const timetable = sameWay();
    const startS = departure();
    if (!timetable || startS == null || !run.service?.line) return undefined;
    if (timetable !== around.timetable || startS !== around.startS) {
      around = { timetable, startS, counts: ownLineAround(timetable, track, startS, run.service.line) };
    }
    return around.counts;
  }
  const data = new Uint8Array(ATLAS_W * ATLAS_H);
  const atlas = new THREE.DataTexture(data, ATLAS_W, ATLAS_H, THREE.RedFormat, THREE.UnsignedByteType);
  atlas.magFilter = THREE.LinearFilter;
  atlas.minFilter = THREE.LinearFilter;
  atlas.userData.shared = true;
  atlas.needsUpdate = true;
  const flash = { signDark: { value: 0 }, signFlash: { value: new Float32Array(FLAG_VECS * 4) } };
  const material = signMaterial(atlas, flash);
  const groups = new Map(); // key -> { slot, station, s, l, centre, oncoming, serves, shown }
  const dotSlots = { count: SLOTS, owners: [] }; // owners: keys, oldest first
  const screenSlots = { count: SCREEN_SLOTS, owners: [] };
  let screens = null; // the colour screens' pictures, made at the first station that has them
  const leftAt = new Map(); // station index -> run.clock when the player's train left it
  const dots = new Uint8Array(SIGN.cols * SIGN.rows);
  const corner = new THREE.Vector3();
  const centres = track.stations.map((st) => track.at(st.s_center));
  let lastUpdate = -Infinity;
  let lastStanding = -1;

  /** The trip station a sign belongs to, where along it, and how far left of the track. */
  function placeOf(p) {
    let best = null;
    centres.forEach((c, i) => {
      const d = Math.hypot(p[0] - c[0], p[2] - c[2]);
      if (d < STATION_REACH_M && (!best || d < best.d)) best = { i, d };
    });
    if (!best) return null;
    const s = nearestS(track, track.stations[best.i], p);
    return { station: best.i, s, l: leftOf(track, s, p) };
  }

  function slotFor(key, info, { count, owners } = dotSlots) {
    if (groups.has(key)) return groups.get(key).slot;
    let slot = owners.length;
    if (slot >= count) {
      const oldest = owners.shift(); // that station is long behind the train
      slot = groups.get(oldest).slot;
      groups.delete(oldest);
    }
    owners.push(key);
    groups.set(key, { slot, ...info, serves: null, shown: null });
    return slot;
  }

  /**
   * What a group of signs lists: { id, trains? }, the id 'main' (the player's track), 'other', 'both' where the
   * two directions share a track, or a third track's. Null until the other track is loaded.
   */
  function servesOf(group) {
    const other = otherTrains();
    if (!other) return null;
    const { name } = track.stations[group.station];
    const own = track.at(group.s);
    const tracks = [{ id: 'main', l: 0, y: own[1] }];
    const station = other.track.stations.find((o) => o.name === name);
    if (station) {
      const q = other.track.at(nearestS(other.track, station, group.centre));
      const l = leftOf(track, group.s, q);
      if (Math.abs(l) < SAME_TRACK_M && Math.abs(q[1] - own[1]) < SAME_TRACK_M) tracks[0].id = 'both';
      else tracks.push({ id: 'other', l, y: q[1] });
    }
    const northbound = run.service?.direction !== 'south';
    const across = tracks[1] ?? tracks[0];
    const richmondBound = northbound ? tracks[0] : across; // the third tracks are on its floor
    const reverses = Boolean(track.stations[group.station].reverse); // SFO: measured facing the bumper both ways
    tracks.push(...thirdTracks(name, northbound, across.l, reverses).map((t) => ({ ...t, y: richmondBound.y })));
    const owner = boardOf(group.l, tracks); // a board hung for a track further off (SFO's Platform 4)
    if (owner) return owner;
    // Over an island's middle, the face that an oncoming train's operator reads is for the player's track.
    const ids = tracksFor(group.l, group.centre[1], tracks);
    return tracks.find((t) => t.id === ids[group.oncoming ? 0 : ids.length - 1]);
  }

  /** The destinations a group's signs list, each with its trains (platformSignText.js signPages). */
  function trainGroups(group) {
    group.serves ??= servesOf(group);
    const { id, trains: pattern } = group.serves ?? { id: 'main' };
    if (pattern) return patternArrivals(pattern, run.timeOfDayS ?? 0);
    const out = [];
    if (id !== 'other') {
      const delayS = delaySeconds(run, table, track);
      const trains = ownTrackTrains(run, table, delayS, group.station, leftAt.get(group.station), ownLineCounts());
      // When the player's train standing there leaves, as a time of day: SFO's boards give it (signPages).
      const leaves = trains[0]?.standing && run.timeOfDayS != null ? ownTrainAt(run, table, delayS, group.station, leftAt.get(group.station)) : null;
      // The board names the length of the next train: the player's own, or BART's of the one before or after it.
      out.push({
        destination: run.service?.destination ?? track.stations.at(-1).name, line: run.service?.line, cars: trains[0]?.cars ?? CAR.count, trains,
        ...(leaves && { departsS: run.timeOfDayS + leaves.toS }),
      });
      const timetable = sameWay();
      if (timetable && run.timeOfDayS != null) {
        const own = ownTrainAt(run, table, delayS, group.station, leftAt.get(group.station));
        out.push(...sameWayArrivals(timetable, track.stations[group.station].name, run.timeOfDayS, run.service?.line, undefined, own));
      }
    }
    if (id !== 'main') {
      const byDestination = new Map();
      for (const t of otherTrains().arrivals(track.stations[group.station].name, 6)) {
        if (!byDestination.has(t.destination)) byDestination.set(t.destination, { destination: t.destination, line: t.line, cars: t.cars, trains: [] });
        const g = byDestination.get(t.destination);
        if (g.trains.length < 2) g.trains.push({ ...t, comes: true }); // these trains run in the game
      }
      out.push(...byDestination.values());
    }
    return out;
  }

  function writeSlot(slot) {
    for (let y = 0; y < SIGN.rows; y++) {
      // texture rows run bottom up, so the page's top row is the slot's last
      data.set(dots.subarray(y * SIGN.cols, (y + 1) * SIGN.cols), (slot * SIGN.rows + SIGN.rows - 1 - y) * ATLAS_W);
    }
  }

  /** Draw a colour screen's page again if its words changed. */
  function updateScreen(group, nowS) {
    const pages = screenPages(trainGroups(group), run.timeOfDayS);
    const page = pageAt(pages, nowS);
    const text = [...page.trains.map((t) => `${t.name} ${page.alone ? 'is here' : t.words}, ${t.cars} cars`), page.clock, page.flashes ? 'flashing' : ''].join('\n');
    if (text === group.shown) return;
    group.shown = text;
    screens.draw(group.slot, pages, pages.indexOf(page));
  }

  return {
    material,
    /** The colour screens' material, once a station that has them is in. */
    get screenMaterial() {
      return screens?.material ?? null;
    },

    /**
     * Turn a loaded model's LED faces into signs, a few milliseconds of it in each frame: a downtown station's took 13 to
     * 50 ms in one. Call before the model joins the scene and is prepared, so it compiles with the sign material
     * already on and is not seen half done. Returns how many signs it found.
     * @param {import('three').Object3D} root
     * @param {number} [sliceMs] of work in a frame (nextFrame.js)
     */
    async adopt(root, sliceMs) {
      const rest = createRest(sliceMs);
      root.updateMatrixWorld(true);
      const meshes = [];
      const others = [];
      root.traverse((o) => o.isMesh && (!Array.isArray(o.material) && LED_MATERIAL.test(o.material.name) ? meshes : others).push(o));
      let found = 0;
      for (const mesh of meshes) {
        // Positions come quantized (16-bit, optimize-models.mjs), so they are read out to world-space floats.
        const position = mesh.geometry.attributes.position;
        const world = new Float32Array(position.count * 3);
        for (let i = 0; i < position.count; i++) corner.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld).toArray(world, 3 * i);
        const positions = [];
        const uvs = [];
        let coloured = false; // a mesh is one station's
        for (const fitted of signFaces(world, mesh.geometry.index?.array ?? null)) {
          await rest();
          const face = overCase(fitted, others);
          const place = placeOf(face.centre);
          if (!place) continue; // not at one of the trip's stations: left dark
          coloured = hasScreens(track.stations[place.station].name);
          if (coloured) {
            // One picture for both faces: none of these boards hangs over the middle of its island.
            screens ??= createScreens();
            const slot = slotFor(`${place.station}:${Math.round(place.l)}`, { station: place.station, s: place.s, l: place.l, centre: face.centre, oncoming: false, coloured }, screenSlots);
            const quad = signQuads(face, [slot, slot], screenUv);
            positions.push(...quad.positions);
            uvs.push(...quad.uvs);
            found += 1;
            continue;
          }
          // Signs along one platform line show the same: a slot for each way they face, station and metre across.
          const ahead = track.at(place.s + 1);
          const here = track.at(place.s);
          const along = face.normal[0] * (ahead[0] - here[0]) + face.normal[2] * (ahead[2] - here[2]);
          const slots = [along < 0, along >= 0].map((oncoming) =>
            slotFor(`${place.station}:${Math.round(place.l)}:${oncoming ? 'a' : 'b'}`, { station: place.station, s: place.s, l: place.l, centre: face.centre, oncoming }),
          );
          const quad = signQuads(face, slots);
          positions.push(...quad.positions);
          uvs.push(...quad.uvs);
          found += 1;
        }
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3).applyMatrix4(mesh.matrixWorld.clone().invert()));
        geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
        geometry.computeVertexNormals();
        mesh.geometry.dispose();
        mesh.material.dispose();
        mesh.geometry = geometry;
        mesh.material = coloured ? screens.material : material;
        await rest();
      }
      return found;
    },

    /**
     * Rewrite the pages that changed, at most every UPDATE_S seconds. Call every frame.
     * @param {number} nowS a steady clock in seconds
     * @param {{x: number, z: number}} cameraPosition
     */
    update(nowS, cameraPosition) {
      // When the player's train leaves a station, the next on its track is a headway behind it.
      const standing = run.phase === 'dwell' || run.phase === 'doors_closing' ? run.target - 1 : -1;
      if (lastStanding >= 0 && standing !== lastStanding) leftAt.set(lastStanding, run.clock);
      lastStanding = standing;
      flash.signDark.value = blinkDark(nowS, BLINK.board) ? 1 : 0;
      screens?.tick(nowS);
      if (nowS - lastUpdate < UPDATE_S) return;
      lastUpdate = nowS;
      let changed = false;
      for (const group of groups.values()) {
        if (Math.hypot(group.centre[0] - cameraPosition.x, group.centre[2] - cameraPosition.z) > (group.coloured ? SCREEN_NEAR_M : NEAR_M)) continue;
        if (group.coloured) {
          updateScreen(group, nowS);
          continue;
        }
        const page = pageAt(signPages(trainGroups(group), track.stations[group.station].name, run.timeOfDayS), nowS);
        flash.signFlash.value[group.slot] = page.flashes ? 1 : 0; // coming in and standing can read the same
        const text = page.lines.join('\n');
        if (text === group.shown) continue;
        group.shown = text;
        pageDots(page, dots);
        writeSlot(group.slot);
        changed = true;
      }
      if (changed) atlas.needsUpdate = true;
    },

    /** What each group of signs shows now, for browser checks: [{ station, serves, l, text }]. */
    get showing() {
      return [...groups.values()].map((g) => ({ station: track.stations[g.station].name, serves: g.serves?.id ?? 'main', oncoming: g.oncoming, l: g.l, text: g.shown, flashing: !g.coloured && flash.signFlash.value[g.slot] === 1 }));
    },
  };
}
