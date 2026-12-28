// Check: does any scenery stand inside the space a train drives through? For every line a player
// can drive (src/ui/routes.js, both directions), it takes the track the train runs on and every
// model the sim loads on that line (assets/sf/models.json: shared models and the line's own), and
// finds each surface that comes inside the train's envelope: the car's outline (from the car
// models, assets/train/fotf_*_car.glb) plus MARGIN_M either side, from LOWEST_M over the rail
// (below that are rails, ties and the third rail) to ROOF_MARGIN_M over the car roof. Pillars,
// poles, road decks, trees and walls that the track runs through all show up here.
// Models that belong above ground are also kept out of the whole inside of a covered box.
// Station models are left to scripts/clearance.mjs, which sweeps the whole train past their
// platform edges to the centimetre.
//
// The tracks laid beside the Red Line, which no train in the game runs on yet (sidings, yard leads, the second track to
// Millbrae), can be checked the same way: 'beside' in place of a line's name.
//
//   node scripts/intrusions.mjs           prints every intrusion, grouped by line, model and place
//   node scripts/intrusions.mjs beside    the same for the tracks beside the Red Line
//   test/intrusions.test.js               fails when there is any
//
// Reads the plain .glb files (no compression), so it runs in node with no browser. The answer for each model is kept
// (checkCache.mjs), so a run works out only the models that have changed since the last one.
import { readFileSync, readdirSync } from 'node:fs';
import { codeHash, hashOf, remember } from './checkCache.mjs';
import { carOutline, eachTriangle, readGlb } from './clearance.mjs';
import { createTrack, loadChained } from '../src/track.js';

const ASSETS = new URL('../../assets/', import.meta.url);
export const MARGIN_M = 0.05; // the least gap allowed either side of the car body, as clearance.mjs CLEAR_M
const LOWEST_M = 0.3; // as clearance.mjs: rails, ties and third rail lie below this
const ROOF_MARGIN_M = 0.2;
const BOX_IN = { half: 2.2, top: 4.4, end: 2 }; // the inside of the narrowest box tunnel (blender/tunnel_common.py BOX_RIGHT, BOX_TOP), from this far in from its ends
const POINT_M = 0.25; // triangles are split until their sides are this short, then tested at their corners and middle
const SPECK_M = 0.01; // triangles this small are left out: each tree has two clear ones, 1 to 3 mm wide, at the corners of its room (blender/tree_shapes.py corners)
const GROUP_M = 20; // hits of one mesh closer than this along the track are one intrusion

/** The tracks to check: each line's two directions, with the models each loads (as game.js picks them). */
export const LINES = [
  { route: 'yellow', centerlines: ['centerline_west_oakland.json', 'centerline_yellow_toward_balboa_park.json'] },
  { route: 'red', centerlines: ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json'] },
];

const CORRIDOR = new URL('../../data/red_line/corridor/', import.meta.url);

/** The tracks beside the Red Line (pipeline/red_corridor_tracks.py, pipeline/millbrae_second_track.py), by file name. They stop nowhere; a track needs two stations, so its ends stand in. */
export function tracksBeside() {
  return readdirSync(CORRIDOR).filter((name) => /^track_\w+\.json$/.test(name)).sort().map((name) => {
    const data = JSON.parse(readFileSync(new URL(name, CORRIDOR)));
    const ends = [data.points[0][0], data.points.at(-1)[0]].map((s) => ({ name: '', s_center: s, s_platform_start: s, s_platform_end: s }));
    return { name, data, track: createTrack({ ...data, stations: ends }) };
  });
}

const readJson = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, ASSETS)));

/** The car body's half width at each height over the rail, doors closed, and its roof height. */
function envelope(car) {
  const body = car.halfWidth.map((w) => w - car.doorPush);
  const widest = Math.max(...body);
  // The outline's half width at height h, plus the margin; a little above the roof counts as the roof.
  const half = (h) => (h < LOWEST_M || h > car.top + ROOF_MARGIN_M ? -1 : Math.max(body[Math.floor(h / 0.05)] ?? 0, h > car.top ? body.at(-1) : 0) + MARGIN_M);
  // The widest the envelope gets between two heights.
  const halfBetween = (h0, h1) => {
    let w = -1;
    for (let h = Math.max(h0, LOWEST_M); h <= Math.min(h1, car.top + ROOF_MARGIN_M) + 0.05; h += 0.05) w = Math.max(w, half(Math.min(h, h1)));
    return w;
  };
  return { half, halfBetween, widest: widest + MARGIN_M, top: car.top + ROOF_MARGIN_M };
}

/** The car's envelope widened to the whole inside of a box tunnel, for what belongs above ground:
 *  a root or a wall that comes through the ceiling shows from the cab even where it clears the train. */
function boxEnvelope(env) {
  const half = (h) => Math.max(env.half(h), h >= LOWEST_M && h <= BOX_IN.top ? BOX_IN.half : -1);
  return { half, halfBetween: (h0, h1) => Math.max(env.halfBetween(h0, h1), h1 >= LOWEST_M && h0 <= BOX_IN.top ? BOX_IN.half : -1), widest: Math.max(env.widest, BOX_IN.half), top: Math.max(env.top, BOX_IN.top) };
}

/**
 * Every point of a triangle inside the envelope along one track, found by splitting the triangle
 * until its pieces are POINT_M across. A piece is dropped as soon as it is clearly outside: none of
 * its corners near the track, or every corner below the rail band or above the roof.
 */
function triangleHits(t, env, a, b, c, out, depth = 0) {
  if (cellsMiss(t.cells, env, a, b, c)) return;
  const frame = t.frame;
  const size = Math.max(dist(a, b), dist(b, c), dist(c, a));
  const corners = [a, b, c].map(frame);
  const near = corners.filter(Boolean);
  // With every corner beyond the frame's reach, no point of a piece this small comes within the envelope.
  if (!near.length && size < FRAME_REACH_M - env.widest) return;
  {
    if (near.length === 3) {
      // Over a piece this small the track is nearly straight, so the piece's offsets and heights lie
      // between its corners' (give or take the slack).
      // The slack is a chord's bow on the tightest curve, about 140 m (src/config.js).
      const slack = 0.02 + (size * size) / (8 * 120);
      const hs = near.map((q) => q.h);
      const reach = env.halfBetween(Math.min(...hs) - slack, Math.max(...hs) + slack) + slack;
      if (reach < 0 || near.every((q) => q.l > reach) || near.every((q) => q.l < -reach)) return;
    }
  }
  if (size <= POINT_M || depth > 14) {
    const mid = [0, 1, 2].map((k) => (a[k] + b[k] + c[k]) / 3);
    for (const q of [...near, frame(mid)]) if (q && Math.abs(q.l) < env.half(q.h)) out.push(q);
    return;
  }
  const [ab, bc, ca] = [mid2(a, b), mid2(b, c), mid2(c, a)];
  for (const [p, q, r] of [[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]]) triangleHits(t, env, p, q, r, out, depth + 1);
}
const dist = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
const mid2 = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2];

const cellKey = (i, j) => i * 262144 + j; // a number, faster than a string key; |i|, |j| stay far under 131072
const FRAME_CELL_M = 2;
const FRAME_REACH_M = 4; // the frame answers for points this close to the track, null further out

/**
 * Track-frame lookups along one centreline, as clearance.mjs trackFrame gives (s, metres left, height
 * over the rail) but faster, and only for points within FRAME_REACH_M of the track (null further).
 */
function nearFrame(track) {
  const seg = [];
  for (let s = track.start; s < track.length; s += 1) seg.push([s, track.at(s), track.at(Math.min(s + 1, track.length))]);
  const cells = new Map();
  seg.forEach(([, a, b], k) => {
    const [i0, i1] = [Math.floor((Math.min(a[0], b[0]) - FRAME_REACH_M) / FRAME_CELL_M), Math.floor((Math.max(a[0], b[0]) + FRAME_REACH_M) / FRAME_CELL_M)];
    const [j0, j1] = [Math.floor((Math.min(a[2], b[2]) - FRAME_REACH_M) / FRAME_CELL_M), Math.floor((Math.max(a[2], b[2]) + FRAME_REACH_M) / FRAME_CELL_M)];
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) {
      const key = cellKey(i, j);
      const list = cells.get(key);
      if (list) list.push(k);
      else cells.set(key, [k]);
    }
  });
  return (p) => {
    let best = null;
    let bestD = FRAME_REACH_M * FRAME_REACH_M;
    for (const k of cells.get(cellKey(Math.floor(p[0] / FRAME_CELL_M), Math.floor(p[2] / FRAME_CELL_M))) ?? []) {
      const [s, a, b] = seg[k];
      const dx = b[0] - a[0];
      const dz = b[2] - a[2];
      const t = Math.min(1, Math.max(0, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / (dx * dx + dz * dz || 1)));
      const ex = p[0] - (a[0] + dx * t);
      const ez = p[2] - (a[2] + dz * t);
      const d = ex * ex + ez * ez;
      if (d < bestD) {
        bestD = d;
        best = { s: s + t, l: (ex * dz - ez * dx) / (Math.hypot(dx, dz) || 1), h: p[1] - (a[1] + (b[1] - a[1]) * t) };
      }
    }
    return best;
  };
}

const CELLS_M = [32, 1]; // a coarse grid to drop far-off triangles fast, then a fine one

/**
 * A quick reject: the squares (CELLS_M on a side) within the envelope's reach of the track, with
 * the rail's lowest and highest point in each. A triangle whose box meets no such square, or lies
 * wholly below the rail band or over the roof in every square it meets, cannot reach the envelope.
 */
function envelopeCells(track, env) {
  const grids = CELLS_M.map((size) => ({ size, cells: new Map() }));
  const reach = env.widest + 1;
  for (let s = track.start; s <= track.length; s += 0.5) {
    const [x, y, z] = track.at(s);
    const [x2, , z2] = track.at(Math.min(s + 1, track.length));
    const len = Math.hypot(x2 - x, z2 - z) || 1;
    const [nx, nz] = [(z2 - z) / len, -(x2 - x) / len];
    for (let d = -reach; d <= reach; d += 0.5) {
      for (const { size, cells } of grids) {
        const key = cellKey(Math.floor((x + nx * d) / size), Math.floor((z + nz * d) / size));
        const c = cells.get(key);
        if (c) [c[0], c[1]] = [Math.min(c[0], y), Math.max(c[1], y)];
        else cells.set(key, [y, y]);
      }
    }
  }
  return grids;
}

function cellsMiss(grids, env, a, b, c) {
  const [y0, y1] = [Math.min(a[1], b[1], c[1]), Math.max(a[1], b[1], c[1])];
  for (const { size, cells } of grids) {
    const [i0, i1] = [Math.floor(Math.min(a[0], b[0], c[0]) / size), Math.floor(Math.max(a[0], b[0], c[0]) / size)];
    const [j0, j1] = [Math.floor(Math.min(a[2], b[2], c[2]) / size), Math.floor(Math.max(a[2], b[2], c[2]) / size)];
    if ((i1 - i0 + 1) * (j1 - j0 + 1) > 400) return false; // a big triangle: split it instead
    let hit = false;
    for (let i = i0; i <= i1 && !hit; i++) {
      for (let j = j0; j <= j1 && !hit; j++) {
        const rail = cells.get(cellKey(i, j));
        hit = !!rail && y1 > rail[0] + LOWEST_M - 0.1 && y0 < rail[1] + env.top + 0.1;
      }
    }
    if (!hit) return true;
  }
  return false;
}

/**
 * Every intrusion on the lines (or those named in `only`): for each, the line, the centerline, the
 * model and mesh, the stretch of track (s on that centerline), how far from the centre and how high.
 * `beside` checks the tracks laid beside the Red Line instead of the line's own.
 * `models` limits the check to index entries whose url matches. A name that matches nothing is an
 * error, so that a typing mistake does not read as "0 intrusions".
 */
// staged: a model's url in models.json to a file to read in its place, to check a model before it is installed.
export async function checkIntrusions({ only = null, beside = false, models = null, staged = new Map(), progress = () => {}, car = carOutline() } = {}) {
  const unknown = (only ?? []).find((name) => !LINES.some(({ route }) => route === name));
  if (unknown) throw new Error(`no line called ${unknown}: use ${LINES.map(({ route }) => route).join(' or ')}`);
  const index = readJson('models.json').models.filter((m) => m.kind !== 'station' && (!models || models.test(m.url)));
  if (!index.length) throw new Error(models ? `no model matches ${models}` : 'assets/sf/models.json lists no models');
  const env = envelope(car);
  const inBox = boxEnvelope(env);
  const found = [];
  const code = codeHash(import.meta.url);
  for (const line of LINES.filter((l) => (beside ? l.route === 'red' : !only || only.includes(l.route)))) {
    const tracks = [];
    const own = () => Promise.all(line.centerlines.map(async (name) => {
      const data = await loadChained(`/${name}`, async (url) => readJson(url.slice(1)));
      return { name, data, track: createTrack(data) };
    }));
    const laid = beside ? tracksBeside() : await own();
    const setting = hashOf(code, car, line, laid.map(({ name, data }) => [name, data]));
    const lookUp = () => { // only once a model has to be worked out
      if (!tracks.length) for (const { name, track } of laid) tracks.push({ name, track, frame: nearFrame(track), cells: envelopeCells(track, inBox) });
    };
    for (const entry of index.filter((m) => !m.route || m.route === line.route)) {
      const started = Date.now();
      const file = staged.get(entry.url) ?? new URL(entry.url, ASSETS);
      found.push(...remember(hashOf(setting, entry.url, entry.kind, readFileSync(file)), () => {
        lookUp();
        const groups = new Map();
        const outdoors = entry.kind === 'above_ground';
        eachTriangle(readGlb(file), (a, b, c, mesh) => {
          if (Math.max(Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), Math.hypot(b[0] - c[0], b[1] - c[1], b[2] - c[2])) < SPECK_M) return;
          for (const t of tracks) {
            const hits = [];
            triangleHits(t, outdoors ? inBox : env, a, b, c, hits);
            for (const q of hits) {
              if (outdoors && Math.abs(q.l) >= env.half(q.h) && ![-BOX_IN.end, BOX_IN.end].every((d) => t.track.kindAt(q.s + d) === 'tunnel')) continue;
              const key = `${t.name}|${mesh}|${Math.floor(q.s / GROUP_M)}`;
              const g = groups.get(key) ?? { route: line.route, centerline: t.name, url: entry.url, mesh, sFrom: q.s, sTo: q.s, l: q.l, hLow: q.h, hHigh: q.h, points: 0 };
              g.sFrom = Math.min(g.sFrom, q.s);
              g.sTo = Math.max(g.sTo, q.s);
              if (Math.abs(q.l) < Math.abs(g.l)) g.l = q.l;
              g.hLow = Math.min(g.hLow, q.h);
              g.hHigh = Math.max(g.hHigh, q.h);
              g.points += 1;
              groups.set(key, g);
            }
          }
        }, { instanced: true, wanted: (lo, hi) => tracks.some((t) => !cellsMiss(t.cells, outdoors ? inBox : env, lo, hi, hi)) });
        return mergeGroups([...groups.values()]);
      }));
      progress(`${line.route} ${entry.url} ${((Date.now() - started) / 1000).toFixed(1)} s`);
    }
  }
  return found;
}

/** Neighbouring groups of one mesh on one track (GROUP_M bins in a row) become one intrusion. */
function mergeGroups(groups) {
  const out = [];
  for (const g of groups.sort((x, y) => `${x.centerline}${x.mesh}`.localeCompare(`${y.centerline}${y.mesh}`) || x.sFrom - y.sFrom)) {
    const last = out.at(-1);
    if (last && last.centerline === g.centerline && last.mesh === g.mesh && g.sFrom - last.sTo < GROUP_M) {
      Object.assign(last, { sTo: Math.max(last.sTo, g.sTo), l: Math.abs(g.l) < Math.abs(last.l) ? g.l : last.l, hLow: Math.min(last.hLow, g.hLow), hHigh: Math.max(last.hHigh, g.hHigh), points: last.points + g.points });
    } else out.push({ ...g });
  }
  return out;
}

export const describe = (i) => `${i.route} ${i.centerline} s ${i.sFrom.toFixed(0)} to ${i.sTo.toFixed(0)}: ${i.url} ${i.mesh}, ${i.l.toFixed(2)} m left, ${i.hLow.toFixed(1)} to ${i.hHigh.toFixed(1)} m up (${i.points} points)`;

if (import.meta.url === `file://${process.argv[1]}`) {
  const [only, pattern] = process.argv.slice(2);
  // STAGE_GLB='sf/ground_red/near_s17500.glb=/abs/file.glb;...' checks staged files in those models' places
  const staged = new Map((process.env.STAGE_GLB ?? '').split(';').filter(Boolean).map((pair) => pair.split('=')));
  const found = await checkIntrusions({ beside: only === 'beside', only: only && !['all', 'beside'].includes(only) ? only.split(',') : null, models: pattern ? new RegExp(pattern) : null, staged, progress: (m) => process.stderr.write(`${m}\n`) });
  for (const i of found) console.log(describe(i));
  console.log(`${found.length} intrusions`);
}
