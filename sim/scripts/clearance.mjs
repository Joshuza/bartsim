// Check: does any car of a passing or standing train come near a station model's platform edge,
// coping or walls? For every station model in assets/sf/models.json it sweeps a whole train along
// the station in 0.5 m steps, on both Red Line tracks (centerline_red_millbrae.json and
// centerline_red_toward_millbrae.json, chained past SFO), and the stations from Balboa Park to West
// Oakland also on the Yellow Line's two (centerline_west_oakland.json and
// centerline_yellow_toward_balboa_park.json). A station that has nothing
// near a track it is swept on was not checked, so it fails. The train is placed as the sim places it
// (src/consist.js), and measures the gap between the car body and every bit of station geometry
// beside the track. The car's outline comes from the car models (assets/train/fotf_*_car.glb):
// its half width at each height, with the door leaves pushed out as far as their open animation
// takes them. Reads the plain .glb files (no compression), so it runs in node with no browser.
// The margin is 5 cm, and 1 cm at the platform's own edge, found in each station model (EDGE_CLEAR_M).
// It also measures the gap between a shut door at rest and the platform edge (DOOR_GAP_MAX_M).
//
//   node scripts/clearance.mjs            prints the closest point and the door gap per station and track, and fails as the test does
//   test/clearance.test.js                fails when a car comes within its margin, or a shut door stands more than 3 in off a straight platform
//
// Real figures it is judged against, for the report: the Fleet of the Future is 126 in wide at
// the carbody (closed door panels), 130 in over everything (bart.gov "System Facts"), and a new
// rapid rail station must leave a gap of no more than 3 in between the door at rest and the
// platform (49 CFR 38.53(d)(1)). So the platform edge belongs between about 1.60 m and 1.73 m
// from the track centreline.
import { readFileSync } from 'node:fs';
import { codeHash, hashOf, remember } from './checkCache.mjs';
import { placeConsist } from '../src/consist.js';
import { STOP } from '../src/config.js';
import { createTrack, loadChained } from '../src/track.js';

const ASSETS = new URL('../../assets/', import.meta.url);
const STEP_M = 0.5; // train positions and samples on the station's surfaces
const NEAR_M = 2.2; // station geometry further than this from a track's centreline cannot touch a car (1.68 m wide at most)
const LOWEST_M = 0.3; // below this height over the rail are rails, third rail and trucks, not the car body
const HEIGHT_BIN_M = 0.05;
export const CLEAR_M = 0.05; // the least gap allowed between a car and the station (5 cm): walls, canopies, columns, stairs
// At the platform's own edge the car may come closer. Our car is rigid and never sways, rolls or wears, so the margin there
// covers only our own errors: rounding in the web copies (millimetres), the 0.1 m slices and 0.5 m steps of the sweep (well
// under 1 mm off on curves of 100 m and more). The open door leaves are already in the car's outline.
export const EDGE_CLEAR_M = 0.01;
// The other way: "the horizontal gap between each vehicle door at rest and the platform shall be no greater than 3 inches"
// (49 CFR 38.53(d)(1), read on Cornell LII, law.cornell.edu/cfr/text/49/38.53). It names no figure for curved platforms,
// so there it is reported only.
export const DOOR_GAP_MAX_M = 3 * 0.0254;
const STRAIGHT_R_M = 3000; // a platform straighter than this counts as straight: a car's middle sits under 2 cm off its chord
// The platform's edge, found in the station model itself: surfaces facing up, EDGE_TOP_M high over the rail and with points
// EDGE_FROM_M to EDGE_TO_M from the track's centreline along at least PLATFORM_MIN_M (a tunnel walkway, 0.73 m high, is not one)
const EDGE_TOP_M = [0.85, 1.4];
const EDGE_FROM_M = 1.45;
const EDGE_TO_M = 1.85;
const PLATFORM_MIN_M = 50;
const PLATFORM_DEEP_M = 0.3; // a flat top shallower than this across the track is a ledge, not a platform
const EDGE_BAND_M = [-0.1, 0.02]; // the edge-top band, about the platform's top: the nosing under it and the top itself
const NOSE_M = 0.05; // the edge's own line: the nearest point from this far under the top up to the top
const SLICE_M = 0.1; // along the track, only the station's point nearest the track in each slice is checked
const CARS = 10; // a full-length train: the southbound trains run up to 10 cars, the player's 8

// --- glTF reading ---------------------------------------------------------------------------

export function readGlb(url) {
  const bytes = readFileSync(url);
  const jsonLength = bytes.readUInt32LE(12);
  const json = JSON.parse(bytes.subarray(20, 20 + jsonLength).toString());
  return { json, bin: bytes.subarray(20 + jsonLength + 8) };
}

function accessor(glb, index) {
  const a = glb.json.accessors[index];
  const view = glb.json.bufferViews[a.bufferView];
  const size = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 }[a.type];
  const Type = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }[a.componentType];
  const stride = view.byteStride ? view.byteStride / Type.BYTES_PER_ELEMENT : size;
  const start = (view.byteOffset ?? 0) + (a.byteOffset ?? 0);
  const all = new Type(glb.bin.buffer, glb.bin.byteOffset + start, (a.count - 1) * stride + size);
  return { count: a.count, get: (i, k) => all[i * stride + k] };
}

/** A node's local matrix as a 4 x 4 column-major array. */
function localMatrix(node) {
  if (node.matrix) return node.matrix;
  const [x, y, z, w] = node.rotation ?? [0, 0, 0, 1];
  const [sx, sy, sz] = node.scale ?? [1, 1, 1];
  const [tx, ty, tz] = node.translation ?? [0, 0, 0];
  return [
    (1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
    2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
    2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
    tx, ty, tz, 1,
  ];
}

function mul(a, b) {
  const out = new Array(16).fill(0);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) out[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return out;
}
const apply = (m, x, y, z) => [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13], m[2] * x + m[6] * y + m[10] * z + m[14]];

/**
 * Calls fn(a, b, c, name) for every triangle of the meshes under the scene, corners in the file's
 * frame; `skip` leaves out subtrees by node name. Meshes drawn many times (EXT_mesh_gpu_instancing)
 * are left out unless `instanced` is set, when every copy is visited. `wanted(lo, hi)` may turn down
 * a whole copy by the lowest and highest corner of the box it fills.
 */
export function eachTriangle(glb, fn, { skip = () => false, instanced = false, wanted = null } = {}) {
  const boxes = new Map(); // of each primitive, in its own frame
  const visit = (index, parent) => {
    const node = glb.json.nodes[index];
    if (skip(node.name ?? '')) return;
    const matrix = mul(parent, localMatrix(node));
    const copies = node.extensions?.EXT_mesh_gpu_instancing;
    if (node.mesh != null && (!copies || instanced)) {
      const mesh = glb.json.meshes[node.mesh];
      for (const m of copies ? instanceMatrices(glb, copies.attributes).map((local) => mul(matrix, local)) : [matrix]) {
        for (const primitive of mesh.primitives) {
          if ((primitive.mode ?? 4) !== 4) continue;
          const position = accessor(glb, primitive.attributes.POSITION);
          if (wanted) {
            if (!boxes.has(primitive)) boxes.set(primitive, boxOf(position));
            const ends = boxes.get(primitive).map((p) => apply(m, ...p));
            const side = (pick) => [0, 1, 2].map((k) => pick(...ends.map((p) => p[k])));
            if (!wanted(side(Math.min), side(Math.max))) continue;
          }
          const corner = (i) => apply(m, position.get(i, 0), position.get(i, 1), position.get(i, 2));
          const indices = primitive.indices == null ? null : accessor(glb, primitive.indices);
          const count = indices ? indices.count : position.count;
          const name = `${node.name}:${glb.json.materials?.[primitive.material]?.name ?? ''}`;
          for (let i = 0; i + 2 < count; i += 3) {
            const at = (k) => (indices ? indices.get(i + k, 0) : i + k);
            fn(corner(at(0)), corner(at(1)), corner(at(2)), name);
          }
        }
      }
    }
    for (const child of node.children ?? []) visit(child, matrix);
  };
  const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  for (const root of glb.json.scenes[glb.json.scene ?? 0].nodes) visit(root, identity);
}

/** The eight corners of the box round a mesh's points, read from the points themselves. */
function boxOf(position) {
  const [lo, hi] = [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
  for (let i = 0; i < position.count; i++) {
    for (let k = 0; k < 3; k++) {
      const at = position.get(i, k);
      if (at < lo[k]) lo[k] = at;
      if (at > hi[k]) hi[k] = at;
    }
  }
  return [0, 1, 2, 3, 4, 5, 6, 7].map((c) => [0, 1, 2].map((k) => ((c >> k) & 1 ? hi : lo)[k]));
}

/** Each copy's local matrix of an instanced mesh, from its TRANSLATION, ROTATION and SCALE accessors. */
function instanceMatrices(glb, attributes) {
  const read = (key) => (attributes[key] == null ? null : accessor(glb, attributes[key]));
  const [t, r, sc] = ['TRANSLATION', 'ROTATION', 'SCALE'].map(read);
  const count = (t ?? r ?? sc).count;
  return Array.from({ length: count }, (_, i) => localMatrix({
    translation: t && [0, 1, 2].map((k) => t.get(i, k)),
    rotation: r && [0, 1, 2, 3].map((k) => r.get(i, k)),
    scale: sc && [0, 1, 2].map((k) => sc.get(i, k)),
  }));
}

/** Every triangle of the meshes under the scene, as [a, b, c, name] (eachTriangle, instanced meshes left out). */
export function triangles(glb, skip = () => false) {
  const out = [];
  eachTriangle(glb, (a, b, c, name) => out.push([a, b, c, name]), { skip });
  return out;
}

// --- the car ---------------------------------------------------------------------------------

/**
 * The half width (largest |x|) of some triangles in each height band of HEIGHT_BIN_M. Each triangle is clipped to every
 * band it crosses: its corners inside the band and the points where its edges cross the band's bottom and top. So a
 * large triangle counts in a band it passes through without a corner there (corners alone missed those).
 */
export function bandHalfWidths(tris, out = []) {
  for (const [a, b, c] of tris) {
    const corners = [a, b, c];
    const ys = corners.map((p) => p[1]);
    const [first, last] = [Math.max(0, Math.floor(Math.min(...ys) / HEIGHT_BIN_M)), Math.max(0, Math.floor(Math.max(...ys) / HEIGHT_BIN_M))];
    for (let bin = first; bin <= last; bin++) {
      const [y0, y1] = [bin * HEIGHT_BIN_M, (bin + 1) * HEIGHT_BIN_M];
      let widest = out[bin] ?? 0;
      for (const p of corners) if (p[1] >= y0 && p[1] <= y1) widest = Math.max(widest, Math.abs(p[0]));
      for (const [p, q] of [[a, b], [b, c], [c, a]]) {
        for (const y of [y0, y1]) {
          if (p[1] === q[1] || (p[1] - y) * (q[1] - y) > 0) continue;
          widest = Math.max(widest, Math.abs(p[0] + ((q[0] - p[0]) * (y - p[1])) / (q[1] - p[1])));
        }
      }
      out[bin] = widest;
    }
  }
  return out;
}

const isDoorLeaf = (name) => /^door_(left|right)_\d/.test(name);

/**
 * The car's half width at each height over the rail (bins of HEIGHT_BIN_M), with the door leaves open (halfWidth) and
 * shut (closedHalfWidth), and its truck and coupler positions. Only the door leaves move out when they open: each band
 * takes the wider of the rest of the car and the leaves pushed out by their open animation.
 * @param {string[]} files the cab car's and the middle car's model, in assets/train
 */
export function carOutline(files = ['fotf_d_car.glb', 'fotf_e_car.glb']) {
  const skip = (name) => name === 'saloon' || name === 'cab_interior';
  let doorPush = 0;
  let bodyHalfWidth = 0; // the car without its doors, whose closed leaves hang outside it
  const [doors, rest] = [[], []];
  const specs = {};
  for (const file of files) {
    const glb = readGlb(new URL(`train/${file}`, ASSETS));
    const tris = triangles(glb, skip);
    bandHalfWidths(tris.filter((t) => isDoorLeaf(t[3])), doors);
    bandHalfWidths(tris.filter((t) => !isDoorLeaf(t[3])), rest);
    for (const [a, b, c, name] of tris) if (name.startsWith('body_shell:')) for (const p of [a, b, c]) bodyHalfWidth = Math.max(bodyHalfWidth, Math.abs(p[0]));
    // How far the door leaves move out when they open (door_open_left, door_open_right).
    for (const animation of glb.json.animations ?? []) {
      for (const channel of animation.channels) {
        if (channel.target.path !== 'translation') continue;
        const out = accessor(glb, animation.samplers[channel.sampler].output);
        for (let i = 0; i < out.count; i++) doorPush = Math.max(doorPush, Math.abs(out.get(i, 0)));
      }
    }
    // Truck centres and coupler faces along Z, as car.js measures them (consist.js).
    const bounds = (want) => {
      let [lo, hi] = [Infinity, -Infinity];
      for (const [a, b, c, name] of triangles(glb, skip)) if (name.startsWith(`${want}:`) || name.startsWith(`${want}_`)) for (const p of [a, b, c]) [lo, hi] = [Math.min(lo, p[2]), Math.max(hi, p[2])];
      return [lo, hi];
    };
    const [ft, rt, fc, rc] = ['truck_front', 'truck_rear', 'coupler_front', 'coupler_rear'].map(bounds);
    specs[file] = { frontTruckZ: (ft[0] + ft[1]) / 2, rearTruckZ: (rt[0] + rt[1]) / 2, frontCouplerZ: fc[1], rearCouplerZ: rc[0] };
  }
  const bins = Math.max(doors.length, rest.length);
  const halfWidth = Array.from({ length: bins }, (_, bin) => Math.max(rest[bin] ?? 0, doors[bin] === undefined ? 0 : doors[bin] + doorPush));
  const closedHalfWidth = Array.from({ length: bins }, (_, bin) => Math.max(rest[bin] ?? 0, doors[bin] ?? 0));
  return { halfWidth, closedHalfWidth, top: bins * HEIGHT_BIN_M, doorPush, bodyHalfWidth, specs };
}

// --- the stations ---------------------------------------------------------------------------

/** Track-frame lookups along one centreline: arclength, metres left of it and height over the rail, for a point (null when far from it). */
export function trackFrame(track, s0, s1) {
  // 1 m segments in a grid of CELL_M squares, each listed in its own and the neighbouring cells,
  // so a point only tests the few segments near it.
  const CELL_M = 8;
  const cells = new Map();
  const key = (x, z) => `${Math.floor(x / CELL_M)},${Math.floor(z / CELL_M)}`;
  for (let s = Math.max(track.start, s0); s < Math.min(track.length, s1); s += 1) {
    const segment = [s, track.at(s), track.at(s + 1)];
    const [cx, cz] = [Math.floor(segment[1][0] / CELL_M), Math.floor(segment[1][2] / CELL_M)];
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const k = `${cx + i},${cz + j}`;
      if (!cells.has(k)) cells.set(k, []);
      cells.get(k).push(segment);
    }
  }
  return (p) => {
    let best = null;
    for (const [s, a, b] of cells.get(key(p[0], p[2])) ?? []) {
      const dx = b[0] - a[0];
      const dz = b[2] - a[2];
      const t = Math.min(1, Math.max(0, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / (dx * dx + dz * dz)));
      const ex = p[0] - (a[0] + dx * t);
      const ez = p[2] - (a[2] + dz * t);
      const d = ex * ex + ez * ez;
      if (!best || d < best.d) {
        // metres left of the direction of travel (x east, z = -north)
        const left = (ex * dz - ez * dx) / Math.hypot(dx, dz);
        best = { d, s: s + t, l: left, h: p[1] - (a[1] + (b[1] - a[1]) * t) };
      }
    }
    return best;
  };
}

/** Whether a triangle faces up (its normal within about 25 degrees of straight up). */
function facesUp(a, b, c) {
  const [u, v] = [b.map((x, k) => x - a[k]), c.map((x, k) => x - a[k])];
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  return n[1] / Math.hypot(...n) > 0.9;
}

/**
 * How deep a flat top at height `top` is on one side: in each metre along the track, the spread across the track of its
 * up-facing points from EDGE_FROM_M out to NEAR_M; the median of those.
 */
function depthAt(points, side, top) {
  const spread = new Map();
  for (const p of points) {
    if (!p.flatUp || Math.sign(p.l) !== side || Math.abs(p.l) < EDGE_FROM_M || Math.abs(p.h - top) > 0.015) continue;
    const k = Math.floor(p.s), [lo, hi] = spread.get(k) ?? [Infinity, -Infinity];
    spread.set(k, [Math.min(lo, Math.abs(p.l)), Math.max(hi, Math.abs(p.l))]);
  }
  const depths = [...spread.values()].map(([lo, hi]) => hi - lo).sort((a, b) => a - b);
  return depths.length ? depths[depths.length >> 1] : 0;
}

/**
 * The platform edges beside the track, read from the station's own points: on each side, the top is the commonest height
 * (to the centimetre) of the up-facing points near the track that is a platform: at least PLATFORM_MIN_M long and
 * PLATFORM_DEEP_M deep, so a wall's ledge is not taken for one (Montgomery's dado, 7 cm deep). The edge's line in each
 * metre along the track is the nearest point from NOSE_M under that top up to it.
 */
export function platformEdges(points) {
  const edges = [];
  for (const side of [1, -1]) {
    const tops = points.filter((p) => p.flatUp && Math.sign(p.l) === side && Math.abs(p.l) >= EDGE_FROM_M && Math.abs(p.l) <= EDGE_TO_M && p.h >= EDGE_TOP_M[0] && p.h <= EDGE_TOP_M[1]);
    const count = new Map();
    for (const p of tops) count.set(Math.round(p.h * 100), (count.get(Math.round(p.h * 100)) ?? 0) + 1);
    const isPlatform = (top) => new Set(tops.filter((p) => Math.abs(p.h - top) <= 0.015).map((p) => Math.floor(p.s))).size >= PLATFORM_MIN_M
      && depthAt(points, side, top) >= PLATFORM_DEEP_M;
    const top = [...count].sort((x, y) => y[1] - x[1]).map(([cm]) => cm / 100).find(isPlatform);
    if (top === undefined) continue;
    const level = tops.filter((p) => Math.abs(p.h - top) <= 0.015);
    const [sFrom, sTo] = [Math.min(...level.map((p) => p.s)), Math.max(...level.map((p) => p.s))];
    const line = new Map();
    for (const p of points) {
      if (Math.sign(p.l) !== side || p.s < sFrom || p.s > sTo || p.h < top - NOSE_M || p.h > top + 0.005) continue;
      const k = Math.floor(p.s);
      if (!line.has(k) || Math.abs(p.l) < line.get(k).l) line.set(k, { s: p.s, l: Math.abs(p.l) });
    }
    edges.push({ side, top, sFrom, sTo, line: [...line.values()].sort((x, y) => x.s - y.s) });
  }
  return edges;
}

/** Whether a point is in a platform's edge-top band, where EDGE_CLEAR_M applies. */
const onEdgeTop = (edges, p) => edges.some((e) => Math.sign(p.l) === e.side && p.s >= e.sFrom - 0.5 && p.s <= e.sTo + 0.5
  && p.h >= e.top + EDGE_BAND_M[0] && p.h <= e.top + EDGE_BAND_M[1]);

/**
 * Points on the station's surfaces that lie within NEAR_M of the track, at car body height, each with its track coordinates
 * and whether it is in a platform's edge-top band; and the platform edges themselves.
 */
function stationPoints(tris, frame, top) {
  const points = [];
  for (const [a, b, c, name] of tris) {
    const corners = [a, b, c].map(frame);
    if (corners.some((q) => !q) || corners.every((q) => q.h > top) || corners.every((q) => q.h < LOWEST_M)) continue;
    const edge = Math.max(Math.hypot(...a.map((v, k) => v - b[k])), Math.hypot(...b.map((v, k) => v - c[k])), Math.hypot(...c.map((v, k) => v - a[k])));
    const n = Math.max(1, Math.ceil(edge / STEP_M));
    const flatUp = facesUp(a, b, c);
    for (let i = 0; i <= n; i++) {
      for (let j = 0; i + j <= n; j++) {
        const [u, v] = [i / n, j / n];
        const p = a.map((x, k) => x + (b[k] - x) * u + (c[k] - x) * v);
        const q = frame(p);
        if (q && Math.abs(q.l) < NEAR_M && q.h >= LOWEST_M && q.h <= top) points.push({ ...q, p, name, flatUp });
      }
    }
  }
  const edges = platformEdges(points);
  for (const point of points) point.edgeTop = onEdgeTop(edges, point);
  // Only the nearest point to the track matters in each slice along the track, height and side, and margin: an edge point
  // must not hide a wall just behind it, which needs the wider margin.
  const nearest = new Map();
  for (const point of points) {
    const key = `${Math.round(point.s / SLICE_M)},${Math.floor(point.h / HEIGHT_BIN_M)},${Math.sign(point.l)},${point.edgeTop}`;
    if (!nearest.has(key) || Math.abs(point.l) < Math.abs(nearest.get(key).l)) nearest.set(key, point);
  }
  return { points: [...nearest.values()].sort((x, y) => x.s - y.s), edges };
}

/** Index of the first point whose s is at least s (points are sorted by s). */
function firstAtOrAfter(points, s) {
  let [lo, hi] = [0, points.length];
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (points[mid].s < s) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/**
 * Sweep a train along one track through one station; returns the closest approach of a car body
 * (metres of clear gap, negative inside the car) and where it is, and in `hits` every part of the
 * station that comes within CLEAR_M, with the stretch of track where it does.
 */
function sweep(track, points, car, s0, s1, fold) {
  const [cab, middle = cab] = Object.values(car.specs); // in the order carOutline was given the models; a single model makes the whole train
  const train = [{ spec: cab }, ...Array.from({ length: CARS - 2 }, () => ({ spec: middle })), { spec: cab, turned: true }];
  const lengthM = CARS * 21.336;
  for (const point of points) {
    point.halfWidth = car.halfWidth[Math.floor(point.h / HEIGHT_BIN_M)] ?? 0;
    point.clear = point.edgeTop ? EDGE_CLEAR_M : CLEAR_M;
  }
  let worst = { gap: Infinity, clear: CLEAR_M };
  const hits = new Map();
  for (let nose = s0; nose <= s1 + lengthM; nose += STEP_M) {
    if (nose > track.length || nose - lengthM < track.start) continue;
    // At SFO a train stops STOP.stubStopM short of the buffers and leaves from there the other way round.
    if (nose > fold - STOP.stubStopM && nose - lengthM < fold + STOP.stubStopM) continue;
    for (const [i, placed] of placeConsist(track, nose, train).entries()) {
      const { spec, turned } = train[i];
      const [zLow, zHigh] = [spec.rearCouplerZ, spec.frontCouplerZ];
      const { origin, forward } = placed;
      const left = [forward[2], 0, -forward[0]].map((v, _, a) => v / Math.hypot(a[0], a[2]));
      // only the points along this car: its coupler faces bound it along the track, give or take a metre
      const sFront = nose - i * 21.336 + 1.5;
      for (let k = firstAtOrAfter(points, sFront - 21.336 - 3); k < points.length && points[k].s <= sFront; k++) {
        const point = points[k];
        const [dx, dy, dz] = [point.p[0] - origin[0], point.p[1] - origin[1], point.p[2] - origin[2]];
        const z = dx * forward[0] + dy * forward[1] + dz * forward[2];
        if (z < zLow || z > zHigh) continue;
        const gap = Math.abs(dx * left[0] + dz * left[2]) - point.halfWidth;
        // the worst is the one with the least room to spare over its own margin
        if (gap - point.clear < worst.gap - worst.clear) worst = { gap, clear: point.clear, s: point.s, l: point.l, h: point.h, name: point.name, nose, car: i, turned: !!turned };
        if (gap < point.clear) {
          // every part that comes too close, with the stretch of track where it does
          const hit = hits.get(point.name) ?? { name: point.name, gap, clear: point.clear, sFrom: point.s, sTo: point.s, l: point.l, h: point.h };
          if (gap < hit.gap) Object.assign(hit, { gap, l: point.l, h: point.h });
          hit.sFrom = Math.min(hit.sFrom, point.s);
          hit.sTo = Math.max(hit.sTo, point.s);
          hits.set(point.name, hit);
        }
      }
    }
  }
  return { ...worst, hits: [...hits.values()].sort((a, b) => a.gap - b.gap) };
}

/** What a sweep's result means: a station that nothing was found of near the track was not checked. */
export function verdict({ gap, clear = CLEAR_M }) {
  if (!Number.isFinite(gap)) return 'NOT SEEN';
  return gap >= clear ? 'ok' : 'TOO CLOSE';
}

/** How far a track bends at s: radius in metres from the turn of its heading over 10 m on either side (Infinity when straight). */
function radiusAt(track, s) {
  const at = (x) => track.at(Math.min(track.length, Math.max(track.start, x)));
  const [p0, p1, p2] = [at(s - 10), at(s), at(s + 10)];
  const turn = Math.atan2(p2[2] - p1[2], p2[0] - p1[0]) - Math.atan2(p1[2] - p0[2], p1[0] - p0[0]);
  const angle = Math.abs(Math.atan2(Math.sin(turn), Math.cos(turn)));
  return angle < 1e-9 ? Infinity : 10 / angle;
}

/**
 * The gap between a shut door at rest and each platform edge, in every metre of edge: the edge's distance from the track
 * less the car's shut half width from NOSE_M under the platform's top to NOSE_M over it. The largest on straight and on
 * curved stretches, with where.
 */
function doorGaps(track, edges, car) {
  const widest = (top) => Math.max(...car.closedHalfWidth.slice(Math.floor((top - NOSE_M) / HEIGHT_BIN_M), Math.floor((top + NOSE_M) / HEIGHT_BIN_M) + 1));
  const out = { straight: null, curved: null };
  for (const e of edges) {
    const shut = widest(e.top);
    for (const { s, l } of e.line) {
      const kind = radiusAt(track, s) >= STRAIGHT_R_M ? 'straight' : 'curved';
      const gap = l - shut;
      if (!out[kind] || gap > out[kind].gap) out[kind] = { gap, s, side: e.side, top: e.top, edge: l };
    }
  }
  return out;
}

/** The door gap's verdict: on straight platforms no more than DOOR_GAP_MAX_M; a track with no platform beside it has none. */
export function doorVerdict({ straight }) {
  if (!straight) return 'no straight platform';
  return straight.gap <= DOOR_GAP_MAX_M ? 'ok' : 'TOO WIDE';
}

const readSf = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, ASSETS)));

/** One track: where it lies, where it folds back on itself, and its own arclength at a point of the northbound track. */
async function sweptTrack(name, file) {
  const data = await loadChained(`/${file}`, async (url) => readSf(url.slice(1)));
  const fold = data.stations.find((st) => st.reverse)?.reverse.fold_s ?? Infinity;
  // a track that runs the other way carries the northbound arclength as its points' fifth column
  const ownS = (sNorth) => (data.points[0].length < 5 ? sNorth
    : data.points.reduce((best, p) => (Math.abs(p[4] - sNorth) < Math.abs(best[4] - sNorth) ? p : best))[0]);
  return { name, data, track: createTrack(data), fold, ownS };
}

/** Every station model (or those named in `only`) against the tracks beside it: the closest approach to each of a car (carOutline's). */
export async function checkStations(only = null, car = carOutline()) {
  const yellow = [await sweptTrack('yellow north', 'centerline_west_oakland.json'), await sweptTrack('yellow toward Balboa Park', 'centerline_yellow_toward_balboa_park.json')];
  const red = [await sweptTrack('red north', 'centerline_red_millbrae.json'), await sweptTrack('red toward Millbrae', 'centerline_red_toward_millbrae.json')];
  // the elevated stations are listed as above_ground, for their light; their models lie in the same folder
  const stations = readSf('models.json').models.filter((m) => m.url.startsWith('sf/stations/'));
  const unknown = (only ?? []).find((name) => !stations.some((m) => m.name === name));
  if (unknown) throw new Error(`no station ${unknown} in assets/sf/models.json`);
  const results = [];
  const setting = hashOf(codeHash(import.meta.url), car, [...yellow, ...red].map(({ name, data }) => [name, data]));
  for (const entry of stations.filter((m, i) => (!only || only.includes(m.name)) && stations.findIndex((one) => one.name === m.name) === i)) {
    // a station in several models (SFO's terminal end is one of its own) is swept as one
    const parts = stations.filter((m) => m.name === entry.name).map((m) => new URL(m.url, ASSETS));
    results.push(...remember(hashOf(setting, entry, ...parts.map((file) => readFileSync(file))), () => sweepStation(entry, parts, entry.route === 'red' ? red : [...yellow, ...red], car)));
  }
  return { car, results };
}

/** One station, in one model or more, against each track beside it. */
function sweepStation(entry, parts, tracks, car) {
  const results = [];
  const tris = parts.flatMap((file) => triangles(readGlb(file)));
  for (const { name, track, fold, ownS } of tracks) {
    const [s0, s1] = [ownS(entry.s0), ownS(entry.s1)].sort((a, b) => a - b);
    const { points, edges } = stationPoints(tris, trackFrame(track, s0 - 5, s1 + 5), car.top);
    const platforms = edges.map(({ side, top, sFrom, sTo }) => ({ side, top, sFrom, sTo }));
    results.push({ station: entry.name, track: name, ...sweep(track, points, car, s0, s1, fold), platforms, door: doorGaps(track, edges, car) });
  }
  return results;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const { car, results } = await checkStations();
  console.log(`car: widest ${Math.max(...car.halfWidth).toFixed(3)} m from the centre with the doors ${car.doorPush.toFixed(3)} m out`);
  const cm = (m) => (m ? `${(m.gap * 100).toFixed(1)} cm at s ${m.s.toFixed(0)}` : '-');
  for (const r of results) {
    const where = Number.isFinite(r.gap) ? `at s ${r.s.toFixed(1)}, ${r.l.toFixed(2)} m left, ${r.h.toFixed(2)} m up, ${r.name}, car ${r.car + 1}` : '';
    console.log(`${verdict(r).padEnd(9)} ${r.station.padEnd(34)} ${r.track.padEnd(25)} gap ${Number.isFinite(r.gap) ? r.gap.toFixed(3) : 'none'} m (margin ${(r.clear * 100).toFixed(0)} cm) ${where}`);
    const tops = r.platforms.map((p) => `${p.side > 0 ? 'left' : 'right'} top ${p.top.toFixed(2)} m`).join(', ') || 'no platform';
    console.log(`          door at rest ${doorVerdict(r.door)}: straight ${cm(r.door.straight)}, curved ${cm(r.door.curved)}; ${tops}`);
    for (const hit of r.hits) console.log(`    ${hit.gap.toFixed(3)} m (margin ${(hit.clear * 100).toFixed(0)} cm)  s ${hit.sFrom.toFixed(1)} to ${hit.sTo.toFixed(1)}  ${hit.l.toFixed(2)} m left  ${hit.h.toFixed(2)} m up  ${hit.name}`);
  }
  if (results.some((r) => verdict(r) !== 'ok' || doorVerdict(r.door) === 'TOO WIDE')) process.exitCode = 1;
}
