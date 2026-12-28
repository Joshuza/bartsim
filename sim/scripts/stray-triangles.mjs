// Check: does torn scenery hang over the track? Brown and grey sheets once hung in the sky where a
// freeway overbridge should be. For every red and yellow track in the open, it looks straight
// up from the trackway, and along the length of every triangle that passes over it, and finds
//   sheets   places where the first surface overhead is the top side of something. A real bridge
//            has an underside, so from below you always see a face that looks down. Seeing the back of a
//            road or a bank means its bridge is missing or torn open.
//   slivers  triangles over the trackway longer than SLIVER_LONG_M and thinner than SLIVER_WIDE_M: one
//            corner has been pulled away from its neighbours.
// Trees are left out (leaves are open sheets on purpose), and so are stations, tunnels and the track.
// It does not see a torn sheet that stands exactly upright, or one beside the trackway.
//
//   node scripts/stray-triangles.mjs [red|yellow|all] [url pattern] [assets folder]
//   node scripts/stray-triangles.mjs --check    the self-check only
//
// Reads the plain .glb files, as intrusions.mjs does, so it runs in node with no browser.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES } from './intrusions.mjs';
import { createTrack, loadChained } from '../src/track.js';

const CELL_M = 0.5;
const HALF_M = 1.7; // how far either side of the track's centre is looked at: the car's own width. Walls stand from about 2.3 m, with the ground behind them
const LOW_M = 3.6; // over the car's roof; anything lower than that is in the train's way, which intrusions.mjs finds
const HIGH_M = 60; // the highest flyover on the line stands about 20 m over the rail
const TUNNEL_END_M = 4; // the ground over a tunnel's mouth is seen from above only, up to this far outside it
const SOLID_M = 4; // a top side with its own underside this close above it is a beam modelled inside out, which still looks whole
const FLAT = 0.05; // a surface steeper than this (the upright part of its normal) is a wall, with no top side
const SLIVER_LONG_M = 25;
const SLIVER_WIDE_M = 0.25;
const GROUP_M = 20; // finds of one mesh closer than this along the track are one
const LEAST_CELLS = 4; // one square metre: less is a seam between two faces that a ray slips through
// Stations, and the shells that stand for them from far off: their ceilings are another model's.
const STATIONS = /stations\/|station_outside/;
// "street" is not a tree: plain /tree/ dropped every street, road and outer skin named *street*.
export const LEAFY = /(?<!s)tree|leaf|leaves|crown|foliage|bush|shrub|grass/i;

const key = (x, z) => Math.floor(x / CELL_M) * 1048576 + Math.floor(z / CELL_M);

/** The squares over the open trackway: key to { track, s, rail }, with a coarse grid to drop far triangles fast. */
export function trackway(tracks) {
  const cells = new Map();
  const coarse = new Set();
  for (const { name, track } of tracks) {
    for (let s = track.start; s <= track.length; s += CELL_M / 2) {
      if ([-TUNNEL_END_M, 0, TUNNEL_END_M].some((d) => track.kindAt(s + d) === 'tunnel')) continue;
      const [x, y, z] = track.at(s);
      const [x2, , z2] = track.at(Math.min(s + 1, track.length));
      const len = Math.hypot(x2 - x, z2 - z) || 1;
      for (let d = -HALF_M; d <= HALF_M; d += CELL_M / 2) {
        const [px, pz] = [x + ((z2 - z) / len) * d, z - ((x2 - x) / len) * d];
        if (!cells.has(key(px, pz))) cells.set(key(px, pz), { track: name, s, rail: y, over: [] });
        coarse.add(`${Math.floor(px / 32)},${Math.floor(pz / 32)}`);
      }
    }
  }
  return { cells, coarse };
}

const range = (a, b, c, size) => [Math.floor(Math.min(a, b, c) / size), Math.floor(Math.max(a, b, c) / size)];

function farOff({ coarse }, a, b, c) {
  const [i0, i1] = range(a[0], b[0], c[0], 32);
  const [j0, j1] = range(a[2], b[2], c[2], 32);
  for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) if (coarse.has(`${i},${j}`)) return false;
  return true;
}

/** Notes in each square under triangle abc how high it passes over the rail, and whether its top side looks up. */
function noteOver(way, a, b, c, what) {
  const [ux, uy, uz, vx, vy, vz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2], c[0] - a[0], c[1] - a[1], c[2] - a[2]];
  const [nx, ny, nz] = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
  const n = Math.hypot(nx, ny, nz);
  if (n < 1e-9 || Math.abs(ny) / n < FLAT) return;
  const [i0, i1] = range(a[0], b[0], c[0], CELL_M);
  const [j0, j1] = range(a[2], b[2], c[2], CELL_M);
  for (let i = i0; i <= i1; i++) {
    for (let j = j0; j <= j1; j++) {
      const cell = way.cells.get(i * 1048576 + j);
      if (!cell) continue;
      const [px, pz] = [(i + 0.5) * CELL_M - a[0], (j + 0.5) * CELL_M - a[2]];
      const v = (pz * ux - px * uz) / -ny;
      const w = (px * vz - pz * vx) / -ny;
      if (v < 0 || w < 0 || v + w > 1) continue;
      const h = a[1] + w * uy + v * vy - cell.rail;
      if (h > LOW_M && h < HIGH_M) cell.over.push({ h, up: ny > 0, what });
    }
  }
}

/** Where a long thin triangle passes over the trackway, or null. */
function sliver(way, a, b, c) {
  const sides = [[a, b], [b, c], [c, a]].map(([p, q]) => [Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]), p, q]).sort((x, y) => y[0] - x[0]);
  const [long, p, q] = sides[0];
  if (long < SLIVER_LONG_M) return null;
  const half = (sides[0][0] + sides[1][0] + sides[2][0]) / 2;
  const area = Math.sqrt(Math.max(0, half * (half - sides[0][0]) * (half - sides[1][0]) * (half - sides[2][0])));
  if ((2 * area) / long > SLIVER_WIDE_M) return null;
  for (let t = 0; t <= 1; t += CELL_M / long) {
    const cell = way.cells.get(key(p[0] + (q[0] - p[0]) * t, p[2] + (q[2] - p[2]) * t));
    const h = cell && p[1] + (q[1] - p[1]) * t - cell.rail;
    if (cell && h > LOW_M && h < HIGH_M) return { track: cell.track, s: cell.s, h };
  }
  return null;
}

/** Finds of one kind, mesh and track, joined along the track. */
function grouped(finds) {
  const out = [];
  for (const f of finds.sort((x, y) => `${x.kind}${x.track}${x.what}`.localeCompare(`${y.kind}${y.track}${y.what}`) || x.s - y.s)) {
    const last = out.at(-1);
    if (last && last.kind === f.kind && last.track === f.track && last.what === f.what && f.s - last.sTo < GROUP_M) {
      Object.assign(last, { sTo: f.s, low: Math.min(last.low, f.h), high: Math.max(last.high, f.h), n: last.n + 1 });
    } else out.push({ kind: f.kind, track: f.track, what: f.what, sFrom: f.s, sTo: f.s, low: f.h, high: f.h, n: 1 });
  }
  return out.filter((g) => g.kind === 'sliver' || g.n >= LEAST_CELLS);
}

/** Every torn place over the trackway; visit(fn) calls fn(a, b, c, what) for every triangle of the scenery. */
export function strays(way, visit) {
  const finds = [];
  visit((a, b, c, what) => {
    if (farOff(way, a, b, c)) return;
    noteOver(way, a, b, c, what);
    const thin = sliver(way, a, b, c);
    if (thin) finds.push({ kind: 'sliver', what, ...thin });
  });
  for (const { over, track, s } of way.cells.values()) {
    if (!over.length) continue;
    const low = over.reduce((x, y) => (y.h < x.h ? y : x));
    const solid = over.some((o) => !o.up && o.what === low.what && o.h > low.h && o.h - low.h < SOLID_M);
    if (low.up && !solid) finds.push({ kind: 'sheet', what: low.what, track, s, h: low.h });
  }
  return grouped(finds);
}

export async function checkStrays({ only = null, models = null, assets = new URL('../../assets/', import.meta.url) } = {}) {
  const readJson = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, assets)));
  const index = readJson('models.json').models.filter((m) => ['above_ground', 'terrain'].includes(m.kind) && !STATIONS.test(m.url) && (!models || models.test(m.url)));
  const unknown = (only ?? []).filter((name) => !LINES.some((line) => line.route === name));
  if (unknown.length) throw new Error(`no line called ${unknown.join(' or ')}`);
  if (!index.length) throw new Error('no model to look at');
  const found = [];
  for (const line of LINES.filter((l) => !only || only.includes(l.route))) {
    const tracks = [];
    for (const name of line.centerlines) tracks.push({ name, track: createTrack(await loadChained(`/${name}`, async (url) => readJson(url.slice(1)))) });
    const way = trackway(tracks);
    found.push(...strays(way, (fn) => {
      for (const entry of index.filter((m) => !m.route || m.route === line.route)) {
        eachTriangle(readGlb(new URL(entry.url, assets)), (a, b, c, mesh) => LEAFY.test(mesh) || fn(a, b, c, `${entry.url} ${mesh}`), { instanced: true });
      }
    }));
  }
  return found;
}

export const describe = (f) => `${f.kind} ${f.track} s ${f.sFrom.toFixed(0)} to ${f.sTo.toFixed(0)}, ${f.low.toFixed(1)} to ${f.high.toFixed(1)} m over the rail: ${f.what} (${f.n})`;

/** A bridge with an underside passes; the same road with none, and a spike, are found. */
export function selfCheck() {
  const track = { start: 0, length: 100, at: (s) => [s, 0, 0], kindAt: (s) => (s > 80 ? 'tunnel' : 'at_grade') };
  const road = (fn, h, up, x = 40) => {
    const [a, b, c, d] = [[x, h, -20], [x + 10, h, -20], [x + 10, h, 20], [x, h, 20]];
    for (const [p, q, r] of up ? [[a, c, b], [a, d, c]] : [[a, b, c], [a, c, d]]) fn(p, q, r, 'road');
  };
  const run = (visit) => strays(trackway([{ name: 't', track }]), visit);
  assert.deepEqual(run((fn) => { road(fn, 8, true); road(fn, 7, false); }), [], 'a deck with an underside is whole');
  const torn = run((fn) => road(fn, 8, true));
  assert.equal(torn.length, 1, 'a road with no underside is torn');
  assert.ok(torn[0].kind === 'sheet' && torn[0].sFrom > 38 && torn[0].sTo < 52 && Math.abs(torn[0].low - 8) < 1e-9);
  assert.deepEqual(run((fn) => { road(fn, 7, true); road(fn, 8, false); }), [], 'a beam modelled inside out still looks whole');
  assert.deepEqual(run((fn) => road(fn, 0.1, true)), [], 'the ground is not overhead');
  assert.deepEqual(run((fn) => road(fn, 8, true, 88)), [], 'the ground over a tunnel is not looked at');
  const spike = run((fn) => fn([20, 9, -20], [20, 9, 20], [20.1, 9, 20], 'wall'));
  assert.deepEqual(spike.map((f) => f.kind), ['sliver'], 'a long thin triangle is found');
  assert.ok(!LEAFY.test('oa_freeway_road_street_2') && LEAFY.test('tree_oak_far') && LEAFY.test('ag_leaf_street'), 'a street is not a tree');
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  selfCheck();
  if (process.argv[2] === '--check') console.log('checks pass');
  else {
    const [only, pattern, folder] = process.argv.slice(2);
    const found = await checkStrays({ only: only && only !== 'all' ? only.split(',') : null, models: pattern ? new RegExp(pattern) : null, ...(folder ? { assets: pathToFileURL(`${folder.replace(/\/$/, '')}/`) } : {}) });
    for (const f of found) console.log(describe(f));
    console.log(`${found.length} torn places`);
  }
}
