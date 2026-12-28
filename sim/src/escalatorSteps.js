// Escalator steps that move. The station models draw each flight's steps standing still, in a material they share
// with walls and floors, so no shader of their own can slide them. When a station loads, each flight is found from its
// treads instead (blender/station_fittings.py escalator(): level, 0.40 m deep with its nose, each one up 0.231 m, or 0.25 where the
// platform fit stretched a station's heights). Its standing steps leave the draw, and the middle step of the flight
// is drawn n + 1 times, moved along it on the CPU while the camera is near. The steps come up out of the comb plate at the
// foot and flatten into the top, or the other way on one that runs down; the one step more lets them fill the flight as
// they go. Every copy is the same step, so all carry the same baked light and none brings its own along.
import { BufferAttribute, BufferGeometry, DynamicDrawUsage, Matrix4, Mesh, Vector3 } from 'three';
import { ESCALATOR_MPS } from './peopleFlow.js';
import { createRest } from './nextFrame.js';

const STEP_M = 0.4; // [SRC] ASME A17.1: a step at least 15.75 in deep, as station_fittings.ESC_STEP
const RISE_M = { least: 0.18, most: 0.3 }; // one tread over the last: 0.231 as built, up to 0.25 stretched; a stair's is far less
const FEW = 6; // treads in a row before they count as a flight
const NEAR_M = 45; // the steps move while the camera is this near; farther off nobody sees them do it
export const MOVE_MPS = ESCALATOR_MPS * Math.cos(Math.PI / 6); // riders ride 0.46 m/s up the 30 degree slope; this is along the floor
const EPS = 0.01;
const NOSE_M = 0.035; // a step's nose (4 mm out to 30 mm in) and riser lie this near its front (station_fittings.escalator)
const UNDER_M = 0.12; // a step's riser reaches 0.1 m under the line at its front edge (station_fittings.escalator)

/** Which way each escalator runs, from the people's exits (people.js): { at: its platform end, down: its steps run down }. */
export const escalatorWays = [];

/**
 * The time the steps move by, in seconds: people.js sets it each frame to the people's own clock, so the steps and the
 * riders standing on them keep one time, paused or run faster. Before the people have it, the page's clock.
 */
export const escalatorClock = { s: null };
const clockS = () => escalatorClock.s ?? performance.now() / 1000;
const HANDOVER_M = 0.6; // along the flight from each comb plate, a rider's feet go over from the floor's line to their tread
const allSteps = new Set(); // every flight's moving steps while its station is loaded, for feetOnSteps

const corners = (index, t) => (index ? [index.getX(t), index.getX(t + 1), index.getX(t + 2)] : [t, t + 1, t + 2]);

const LEVEL_M = 0.004; // a tread's pieces lie this level: the web copies round positions, and the nose stands 2 to 4 mm proud
const DEEP_M = 0.43; // a tread with its nose is 0.40 to 0.42 deep along x; a flight set a degree off the frame's x reaches 0.421 (SFO)

/** Level triangles small enough to be part of a tread or its nose: [x0, x1, z0, z1, y]. */
function piecesOf(geometry) {
  const p = geometry.attributes.position;
  const { index } = geometry;
  const count = index ? index.count : p.count;
  const out = [];
  for (let t = 0; t < count; t += 3) {
    const [a, b, c] = corners(index, t);
    const y = Math.min(p.getY(a), p.getY(b), p.getY(c));
    if (Math.max(p.getY(a), p.getY(b), p.getY(c)) - y > LEVEL_M) continue;
    const x0 = Math.min(p.getX(a), p.getX(b), p.getX(c));
    const x1 = Math.max(p.getX(a), p.getX(b), p.getX(c));
    const z0 = Math.min(p.getZ(a), p.getZ(b), p.getZ(c));
    const z1 = Math.max(p.getZ(a), p.getZ(b), p.getZ(c));
    if (x1 - x0 < DEEP_M && z1 - z0 < 3) out.push([x0, x1, z0, z1, y]);
  }
  return out;
}

/**
 * Join the level pieces that touch at one height into treads, [x0, x1, z0, z1, y]. The web copies cut a tread's top where
 * its nose covers it and split it across, so one triangle is seldom a whole tread; with its nose it is 0.40 m deep again.
 */
export function joinTreads(pieces) {
  const sorted = [...pieces].sort((p, q) => p[4] - q[4]);
  const treads = [];
  for (let i = 0; i < sorted.length;) {
    let j = i + 1;
    while (j < sorted.length && sorted[j][4] - sorted[j - 1][4] < LEVEL_M) j += 1;
    const level = sorted.slice(i, j).sort((p, q) => p[0] - q[0]);
    i = j;
    const root = level.map((_, k) => k);
    const find = (k) => (root[k] === k ? k : (root[k] = find(root[k])));
    level.forEach((p, k) => {
      for (let m = k + 1; m < level.length && level[m][0] <= p[1] + 0.005; m += 1) {
        const q = level[m];
        if (q[2] <= p[3] + 0.005 && q[3] >= p[2] - 0.005 && Math.abs(q[4] - p[4]) < LEVEL_M) root[find(m)] = find(k); // a run of heights can climb a whole flight in a busy station
      }
    });
    const boxes = new Map();
    level.forEach((p, k) => {
      const box = boxes.get(find(k));
      if (box) boxes.set(find(k), [Math.min(box[0], p[0]), Math.max(box[1], p[1]), Math.min(box[2], p[2]), Math.max(box[3], p[3]), Math.min(box[4], p[4])]);
      else boxes.set(find(k), [...p]);
    });
    for (const box of boxes.values()) if (box[1] - box[0] > 0.36 && box[1] - box[0] < DEEP_M && box[3] - box[2] > 0.3) treads.push(box);
  }
  return treads;
}

/**
 * The flights among treads that lie in one frame: which way each climbs in x (d), the front edge of its first tread
 * (front), its lane in z at the foot, how far that lane moves in z for each metre along x (skew: some flights are set a
 * degree off their frame's x, SFO's by 0.008 m a step), and the height of its line at each step edge (heights[k], k = 0
 * at the foot to n at the top). Treads are followed by their back edges, which no nose covers.
 */
export function findFlights(treads) {
  const flights = [];
  for (const d of [1, -1]) {
    const back = (t) => (d > 0 ? t[1] : t[0]);
    const byX = new Map();
    treads.forEach((t, i) => {
      const key = Math.round(back(t) / 0.1);
      byX.set(key, [...(byX.get(key) ?? []), i]);
    });
    const next = new Map();
    treads.forEach((t, i) => {
      const want = back(t) + d * STEP_M;
      for (let key = Math.round(want / 0.1) - 1; key <= Math.round(want / 0.1) + 1; key += 1) {
        for (const j of byX.get(key) ?? []) {
          const q = treads[j];
          const rise = q[4] - t[4];
          if (Math.abs(back(q) - want) < 0.008 && rise > RISE_M.least && rise < RISE_M.most && Math.abs(q[2] - t[2]) < 0.02 && Math.abs(q[3] - t[3]) < 0.02) next.set(i, j);
        }
      }
    });
    const later = new Set(next.values());
    for (const first of next.keys()) {
      if (later.has(first)) continue;
      const chain = [first];
      while (next.has(chain.at(-1))) chain.push(next.get(chain.at(-1)));
      if (chain.length < FEW) continue;
      const tops = chain.map((i) => treads[i][4]);
      const [, , z0, z1] = treads[first];
      const last = treads[chain.at(-1)];
      const skew = (last[2] + last[3] - z0 - z1) / 2 / ((chain.length - 1) * STEP_M);
      flights.push({ d, front: back(treads[first]) - d * STEP_M, lane: [z0 - (skew * STEP_M) / 2, z1 - (skew * STEP_M) / 2], skew, heights: [2 * tops[0] - tops[1], ...tops], n: chain.length });
    }
  }
  return flights;
}

const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
/** The height of a flight's line u metres along it from the front edge of its first step. */
function lineAt(heights, u) {
  const k = clamp(Math.floor(u / STEP_M), 0, heights.length - 2);
  return heights[k] + ((heights[k + 1] - heights[k]) * (u - k * STEP_M)) / STEP_M;
}

/**
 * Where a corner of moving step `slot` (0 to n) is once the flight has moved `phase` steps on: metres along the flight, and
 * height. du is the corner's place along its own step from its front, dh its height over its step's top (top) or else over
 * the line at its step's front edge (the bottom of the riser). Slot n starts under the comb plate. Fills and returns `out`.
 */
export function cornerAt(heights, slot, phase, du, dh, top, out = [0, 0]) {
  const n = heights.length - 1;
  const length = n * STEP_M;
  const place = ((((slot + 1 + phase) % (n + 1)) + (n + 1)) % (n + 1)) - 1; // -1: under the comb plate, n: gone into the top
  const front = STEP_M * place;
  const u = clamp(front + du, du < NOSE_M ? du : 0, length); // the nose stays in front of its riser there too, or they flicker in one plane
  out[0] = u;
  out[1] = lineAt(heights, clamp(front + (top ? STEP_M : 0), 0, length)) + dh;
  return out;
}

/**
 * The height of the top of the moving tread over the point u metres along a flight, once it has moved `phase` steps on: the
 * tread drawn there (cornerAt), the step whose front is at or behind u.
 */
export function treadAt(heights, phase, u) {
  const length = (heights.length - 1) * STEP_M;
  const part = phase - Math.floor(phase);
  const front = STEP_M * (Math.floor(u / STEP_M - part) + part);
  return lineAt(heights, clamp(front + STEP_M, 0, length));
}

/** How much of the tread's height a rider's feet take u metres along a flight: none at a comb plate, all from HANDOVER_M on. */
export function onTread(flight, u) {
  const k = clamp(Math.min(u, flight.n * STEP_M - u) / HANDOVER_M, 0, 1);
  return k * k * (3 - 2 * k);
}

/** Whether a corner (x, y, z) in the flight's frame lies among its steps: between the comb plate and the top, in the lane, at a step's height. */
function inSteps(flight, x, y, z) {
  const u = flight.d * (x - flight.front);
  const length = flight.n * STEP_M;
  const off = flight.skew * u;
  if (u < -EPS || u > length + EPS || z - off < flight.lane[0] - 0.02 || z - off > flight.lane[1] + 0.02) return false;
  return y <= lineAt(flight.heights, Math.min(u + STEP_M, length)) + EPS && y >= lineAt(flight.heights, Math.max(u - STEP_M, 0)) - UNDER_M;
}

const e1 = new Vector3();
const e2 = new Vector3();
/**
 * Find every flight's standing steps in one piece, in one pass over its triangles: for each flight the triangles (as corner
 * indices) of its middle step in this piece, and where all its steps' triangles start.
 */
function findSteps(geometry, flights) {
  const p = geometry.attributes.position;
  const { index } = geometry;
  const count = index ? index.count : p.count;
  const kept = flights.map(() => []);
  const steps = [];
  for (let t = 0; t < count; t += 3) {
    const v = corners(index, t);
    const f = flights.findIndex((flight) => v.every((i) => inSteps(flight, p.getX(i), p.getY(i), p.getZ(i))));
    if (f < 0) continue;
    e1.set(p.getX(v[1]) - p.getX(v[0]), p.getY(v[1]) - p.getY(v[0]), p.getZ(v[1]) - p.getZ(v[0]));
    e2.set(p.getX(v[2]) - p.getX(v[0]), p.getY(v[2]) - p.getY(v[0]), p.getZ(v[2]) - p.getZ(v[0]));
    if (Math.abs(e1.cross(e2).normalize().z) > 0.5) continue; // the skirt beside the steps: the steps have no sides of their own
    const { heights, n } = flights[f];
    const highest = Math.max(p.getY(v[0]), p.getY(v[1]), p.getY(v[2]));
    if (heights.findIndex((h, k) => k > 0 && Math.abs(highest - h) < 0.02) - 1 === Math.floor(n / 2)) kept[f].push(v);
    steps.push(t);
  }
  return { kept, steps };
}

/** Take the standing steps out of the draw: each of their triangles shrinks to a point. After the copies are made. */
function takeOut(geometry, steps) {
  if (!steps.length) return;
  // The web copies share one index, or the points, between meshes of the same shape: a poster at Embarcadero went with the steps.
  if (geometry.index) geometry.setIndex(geometry.index.clone());
  else geometry.setAttribute('position', geometry.attributes.position.clone());
  const p = geometry.attributes.position;
  const { index } = geometry;
  for (const t of steps) {
    if (index) for (const k of [1, 2]) index.setX(t + k, index.getX(t));
    else for (const k of [1, 2]) p.setXYZ(t + k, p.getX(t), p.getY(t), p.getZ(t));
  }
  (index ?? p).needsUpdate = true;
}

/** n + 1 copies of the middle step's triangles of one piece, as a mesh in that piece's frame, with `place(phase)` to move them. */
function movingSteps(mesh, flight, kept) {
  const { attributes } = mesh.geometry;
  const { n, heights } = flight;
  const middle = Math.floor(n / 2);
  const list = kept.flat();
  const geometry = new BufferGeometry();
  for (const [name, from] of Object.entries(attributes)) {
    const size = from.itemSize;
    const array = new Float32Array(list.length * (n + 1) * size);
    list.forEach((i, c) => {
      for (let k = 0; k < size; k += 1) array[c * size + k] = from.getComponent(i, k);
    });
    for (let slot = 1; slot <= n; slot += 1) array.copyWithin(slot * list.length * size, 0, list.length * size);
    geometry.setAttribute(name, new BufferAttribute(array, size));
  }
  const p = attributes.position;
  const shape = list.map((i) => {
    const top = p.getY(i) > heights[middle] + 0.02;
    const u = flight.d * (p.getX(i) - flight.front);
    return { du: u - middle * STEP_M, dh: p.getY(i) - heights[top ? middle + 1 : middle], top, z: p.getZ(i) - flight.skew * u };
  });
  const position = geometry.attributes.position.setUsage(DynamicDrawUsage);
  const corner = [0, 0]; // filled again for each: this runs every frame near an escalator
  const place = (phase) => {
    for (let slot = 0; slot <= n; slot += 1) {
      for (let c = 0; c < shape.length; c += 1) {
        const { du, dh, top, z } = shape[c];
        cornerAt(heights, slot, phase, du, dh, top, corner);
        position.setXYZ(slot * list.length + c, flight.front + flight.d * corner[0], corner[1], z + flight.skew * corner[0]);
      }
    }
    position.needsUpdate = true;
  };
  place(0);
  geometry.computeBoundingSphere();
  const moving = new Mesh(geometry, mesh.material);
  moving.name = `${mesh.name} moving steps`;
  moving.receiveShadow = mesh.receiveShadow;
  moving.castShadow = false;
  moving.layers.mask = mesh.layers.mask;
  moving.raycast = () => {};
  Object.assign(moving.userData, { place, flight });
  return moving;
}

const eye = new Vector3();
const centre = new Vector3();
const ends = [new Vector3(), new Vector3()];

/** -1 where the flight's steps run down, from the nearest of escalatorWays within 3 m of either of its ends; else +1, up. */
function wayOf(moving) {
  const { flight } = moving.userData;
  const mid = (flight.lane[0] + flight.lane[1]) / 2;
  ends[0].set(flight.front, flight.heights[0], mid).applyMatrix4(moving.matrixWorld);
  ends[1].set(flight.front + flight.d * flight.n * STEP_M, flight.heights.at(-1), mid + flight.skew * flight.n * STEP_M).applyMatrix4(moving.matrixWorld);
  let best = 3;
  let down = false;
  for (const way of escalatorWays) {
    for (const end of ends) {
      const off = Math.hypot(way.at.x - end.x, way.at.z - end.z) + Math.abs(way.at.y - end.y);
      if (off < best) [best, down] = [off, way.down];
    }
  }
  return down ? -1 : 1;
}

/** How many steps a flight has moved on now: the same for its drawn steps and for the feet of those riding it. */
function phaseOf(steps) {
  if (!steps.userData.sign && escalatorWays.length) steps.userData.sign = wayOf(steps);
  return ((steps.userData.sign || 1) * MOVE_MPS * clockS()) / STEP_M;
}

/** Move a flight's steps just before it is drawn, once a frame, while the camera is near. */
function moveOnDraw(steps) {
  let frame = -1;
  steps.onBeforeRender = (renderer, scene, camera) => {
    if (renderer.info.render.frame === frame) return;
    frame = renderer.info.render.frame;
    centre.copy(steps.geometry.boundingSphere.center).applyMatrix4(steps.matrixWorld);
    if (eye.setFromMatrixPosition(camera.matrixWorld).distanceTo(centre) > NEAR_M) return;
    steps.userData.place(phaseOf(steps));
  };
  allSteps.add(steps);
  steps.geometry.addEventListener('dispose', () => allSteps.delete(steps)); // its station unloaded (models.js)
}

const local = new Vector3();
const LINE_OFF_M = 0.6; // a rider's line lies this near the flight's own, in height, or they are on another flight

/**
 * Where the feet of somebody riding an escalator go: from `lineY`, the height of their straight route at `at` (world),
 * onto the top of the moving tread under them, all the way between the comb plates' hand-overs. lineY as it is off the steps.
 * Fills and returns `at` with y the feet's height; null, and `at` left as it was, where no moving steps are under it.
 * @param {Vector3} at
 * @param {number} lineY
 * @returns {Vector3 | null}
 */
export function feetOnSteps(at, lineY) {
  for (const steps of allSteps) {
    const { flight } = steps.userData;
    const into = (steps.userData.into ??= { at: null, matrix: new Matrix4() }); // the way into its frame, worked out once a frame
    if (into.at !== clockS()) {
      into.at = clockS();
      into.matrix.copy(steps.matrixWorld).invert();
    }
    local.set(at.x, lineY, at.z).applyMatrix4(into.matrix);
    const length = flight.n * STEP_M;
    const u = clamp(flight.d * (local.x - flight.front), 0, length);
    const off = flight.skew * u;
    if (Math.abs(flight.d * (local.x - flight.front) - u) > EPS || local.z - off < flight.lane[0] - 0.1 || local.z - off > flight.lane[1] + 0.1) continue;
    if (Math.abs(local.y - lineAt(flight.heights, u)) > LINE_OFF_M) continue;
    const k = onTread(flight, u);
    local.y += (treadAt(flight.heights, phaseOf(steps), u) - local.y) * k;
    at.copy(local.applyMatrix4(steps.matrixWorld));
    return at;
  }
  return null;
}

/**
 * Find every escalator flight in a station model that just loaded and make its steps move (models.js, once its shadows
 * are joined and before it is first drawn: the standing steps still cast the sun's shadow, from the joined copy). Pieces in one frame are searched together, as a flight may run over two of them.
 * @param {import('three').Object3D} root
 * @param {number} [sliceMs] how long to work before letting a frame be drawn
 * @returns {Promise<number>} how many flights move
 */
export async function moveEscalatorSteps(root, sliceMs) {
  const rest = createRest(sliceMs);
  root.updateMatrixWorld(true);
  const frames = new Map();
  root.traverse((o) => {
    if (!o.isMesh || Array.isArray(o.material) || !o.geometry.attributes.position || o.userData.castsFor) return; // castsFor: the joined shadow draw (sunShadows.js), which keeps the standing steps' shadow
    const key = o.matrixWorld.elements.map((e) => e.toFixed(4)).join(' ');
    frames.set(key, [...(frames.get(key) ?? []), o]);
  });
  let found = 0;
  for (const meshes of frames.values()) {
    const pieces = [];
    for (const mesh of meshes) {
      pieces.push(...piecesOf(mesh.geometry));
      await rest();
    }
    const flights = findFlights(joinTreads(pieces));
    if (!flights.length) continue;
    found += flights.length;
    for (const mesh of meshes) {
      const { kept, steps } = findSteps(mesh.geometry, flights);
      kept.forEach((triangles, f) => {
        if (!triangles.length) return;
        const moving = movingSteps(mesh, flights[f], triangles);
        moveOnDraw(moving);
        mesh.add(moving);
      });
      takeOut(mesh.geometry, steps);
      await rest();
    }
  }
  return found;
}
