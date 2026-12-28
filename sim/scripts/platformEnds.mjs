// Check: past each end of an island platform in an underground station, is the space between the two
// tracks closed, and does the platform floor stop at the end wall?
//
// BART's underground islands end at a full-height wall that spans the island: brick at Downtown Berkeley's south end,
// service rooms with doors at Ashby (BART's 2025 Cab Cam, yYVpPqd66FA, the stopped frames at 364.5 s at Ashby and
// 378.5 s at Downtown Berkeley). Past it each track runs on in its own box. Nobody on a train sees an open room
// between the tracks past the platform, and no floor reaches through the wall.
//
// For each underground station model (kind "station" in assets/sf/models.json) with an island between the Red Line's
// two tracks, and each platform end, it looks sideways from 1.75 m off each track toward the middle between them, at
// 0.5 m and 1.5 m over the platform's floor, every metre from 2 m past the platform's end to the model's end. A look
// that reaches 2 cm past the middle without meeting a surface is open. The looks meet the tunnel models too (kind
// "tunnel"): where a track runs on in the tunnel kit's round bore, its lining closes them. It also finds the end wall, the
// first surface facing along the track across the middle of the island, and lists any piece of floor at the platform's
// height past it. And it lists where a lining passes through a side of the solid core platform_core.py builds there: a
// core standing in a round bore showed its side as a flat wall with the ring flanges through its top edge.
//
//   node scripts/platformEnds.mjs [station...]   prints both per station and end, and fails as the test does
//   PLATFORM_ENDS_TRIAL="glen_park.glb=/abs/x.glb,..." checks those files in place of the live models
//   test/platformEnds.test.js                    fails on any open metre past the end, any floor past the end wall, or any
//                                                lining through the core
import { readFileSync } from 'node:fs';
import { createTrack, loadChained } from '../src/track.js';
import { readGlb, trackFrame, triangles } from './clearance.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const OPEN_AIR = new Set(['Balboa Park']); // listed as underground for its light, but its platform lies in an open cut (platform_core.py)
const OFF_TRACK_M = 1.75; // where a look starts: just past a car's side (1.6 m) and the platform's edge (1.62 m)
const FROM_END_M = 2; // the first look past the platform's end: room for the end gate
const LOOKS_M = [0.5, 1.5]; // over the platform's floor: over a low parapet, and at a standing rider's eyes
const FLOOR_BAND_M = 0.06; // a piece of floor lies this close to the platform's top
const WALL_HIGH_M = [1.0, 2.4]; // the end wall must cover these points over the floor at the island's middle (an end gate is 1.1 m)
const WALL_THICK_M = 0.6; // and both within this of each other along the track
const WALL_WIDE_M = 1.5; // and it stands across at least this much of the island: Civic Center's columns down the middle do not end it
const WALL_AT_END_M = 1; // a wall further past the line's own platform end than this ends the platform when the floor runs on to it
const FOOT_M = 0.3; // where the wall stands across the island is read at this height over the floor
const OVER_GATE_M = 1.3; // and at this one, over an end gate across the walkway beside an end room (South San Francisco)
const POKE_M = 0.05; // floor this far past the wall's face toward the platform counts as through it
const BEHIND_M = 3; // and up to this far behind it
const EDGE_M = 0.4; // the island's edge lies this much nearer each track than OFF_TRACK_M (platform_core.EDGE_M)
const MID_M = 0.02; // a look must reach this far past the middle: a thin wall on the middle plane closes it from both tracks (platform_core.MID_M)
const CORE = 'platform_core:'; // the core's triangles, by node (pipeline/platform_body.py)
const THROUGH_M = 0.01; // a lining reaching this far into the core passes through its side

const readSf = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, ASSETS)));
const loadTrack = async (file) => createTrack(await loadChained(`/${file}`, async (url) => readSf(url.slice(1))));
const sub = (a, b) => a.map((v, k) => v - b[k]);
const cross = (u, v) => [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];

/** Triangles in track coordinates [s, l, h] with their unit normal, dropping any with a corner far from the track. */
function inFrame(tris, frame) {
  const out = [];
  for (const [a, b, c, name] of tris) {
    const q = [a, b, c].map(frame);
    if (q.some((p) => !p || p.d > 30 * 30)) continue;
    const corners = q.map((p) => [p.s, p.l, p.h]);
    const n = cross(sub(corners[1], corners[0]), sub(corners[2], corners[0]));
    const len = Math.hypot(...n);
    if (len < 1e-9) continue;
    out.push({ corners, n: n.map((v) => v / len), name, s0: Math.min(...q.map((p) => p.s)), s1: Math.max(...q.map((p) => p.s)) });
  }
  return out;
}

/** Where a triangle crosses the line through (s, ·, h) along l, as that l; null when it does not. */
function lAt(t, s, h) {
  const [[s0, l0, h0], [s1, l1, h1], [s2, l2, h2]] = t.corners;
  const det = (s1 - s0) * (h2 - h0) - (s2 - s0) * (h1 - h0);
  if (Math.abs(det) < 1e-12) return null;
  const u = ((s - s0) * (h2 - h0) - (s2 - s0) * (h - h0)) / det;
  const v = ((s1 - s0) * (h - h0) - (s - s0) * (h1 - h0)) / det;
  if (u < 0 || v < 0 || u + v > 1) return null;
  return l0 + (l1 - l0) * u + (l2 - l0) * v;
}

/** Where a triangle crosses the line through (·, l, h) along s, as that s; null when it does not. */
function sAt(t, l, h) {
  const [[s0, l0, h0], [s1, l1, h1], [s2, l2, h2]] = t.corners;
  const det = (l1 - l0) * (h2 - h0) - (l2 - l0) * (h1 - h0);
  if (Math.abs(det) < 1e-12) return null;
  const u = ((l - l0) * (h2 - h0) - (l2 - l0) * (h - h0)) / det;
  const v = ((l1 - l0) * (h - h0) - (l - l0) * (h1 - h0)) / det;
  if (u < 0 || v < 0 || u + v > 1) return null;
  return s0 + (s1 - s0) * u + (s2 - s0) * v;
}

/** The other track's distance left of the northbound one along the platform (its median), from its own centreline. */
function otherTrackL(other, frame, p0, p1) {
  const ls = [];
  for (let s = other.start; s < other.length; s += 2) {
    const q = frame(other.at(s));
    if (q && q.d < 20 * 20 && q.s >= p0 && q.s <= p1) ls.push(q.l); // Powell and Montgomery: 15.3 m apart
  }
  ls.sort((a, b) => a - b);
  return ls.length ? ls[Math.floor(ls.length / 2)] : null;
}

/** The island's floor height: the commonest height of the upward faces between the two tracks along the platform. */
function floorTop(tris, near, far, p0, p1) {
  const counts = new Map();
  for (const t of tris) {
    if (t.n[2] < 0.9 || t.s0 < p0 || t.s1 > p1) continue;
    const [l, h] = [t.corners.reduce((x, c) => x + c[1], 0) / 3, t.corners.reduce((x, c) => x + c[2], 0) / 3];
    if (l < near || l > far || h < 0.8 || h > 1.4) continue;
    const k = Math.round(h * 50);
    counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  const best = [...counts].sort((a, b) => b[1] - a[1])[0];
  return best ? best[0] / 50 : null;
}

/** The end wall's face nearest the platform: high enough at the island's middle, and wide enough. */
export function endWall(tris, { pEnd, way, sLast, side, sb, top }) {
  const at = (rise) => tris.map((t) => (Math.abs(t.n[0]) > 0.7 ? sAt(t, sb / 2, top + rise) : null))
    .filter((s) => s != null && way * (s - pEnd) >= -3 && way * (sLast - s) >= 0);
  const [low, high] = WALL_HIGH_M.map(at);
  const [lo, hi] = [side * OFF_TRACK_M, sb - side * OFF_TRACK_M].sort((a, b) => a - b);
  const wide = (wall) => {
    const faces = tris.filter((t) => Math.abs(t.n[0]) > 0.7 && t.s0 < wall + WALL_THICK_M && t.s1 > wall - WALL_THICK_M);
    let across = 0;
    for (let l = lo + 0.05; l < hi; l += 0.1) {
      if (faces.some((t) => Math.abs((sAt(t, l, top + FOOT_M) ?? Infinity) - wall) < WALL_THICK_M)) across += 0.1;
    }
    return across >= WALL_WIDE_M;
  };
  return low.filter((s) => high.some((x) => Math.abs(x - s) < WALL_THICK_M)).sort((a, b) => way * (a - b)).find(wide) ?? null;
}

/** Whether the island's floor runs on from s to the wall, one metre in from its edge. */
function floorRunsOn(tris, { pEnd, way, side, top }, wall) {
  const l = side * (OFF_TRACK_M + 1);
  const floor = tris.filter((t) => t.n[2] > 0.9 && t.corners.every((c) => Math.abs(c[2] - top) < FLOOR_BAND_M));
  for (let s = pEnd; way * (wall - s) > 0.5; s += way * 0.5) if (!floor.some((t) => covering(t, s, l))) return false;
  return true;
}

/** Whether a floor triangle lies under (s, l). */
function covering({ corners: [a, b, c] }, s, l) {
  const turn = (p, q) => (q[0] - p[0]) * (l - p[1]) - (q[1] - p[1]) * (s - p[0]);
  const turns = [turn(a, b), turn(b, c), turn(c, a)];
  return turns.every((x) => x >= 0) || turns.every((x) => x <= 0);
}

/**
 * Where a lining passes through a side of the core: a triangle with corners more than THROUGH_M on both sides of a
 * core side's plane, crossing it inside that side. tris: the core's triangles; lining: the tunnel models' and the
 * station's own bore (liningOf). Each crossing as { s, h, name }.
 */
export function throughCore(tris, lining) {
  const found = [];
  for (const side of tris.filter((t) => Math.abs(t.n[1]) > 0.99)) {
    const l = side.corners[0][1];
    const out = Math.sign(side.n[1]); // the core lies behind its side's face
    const [h0, h1] = [Math.min(...side.corners.map((c) => c[2])), Math.max(...side.corners.map((c) => c[2]))];
    for (const t of lining) {
      if (t.s1 < side.s0 || t.s0 > side.s1) continue;
      const d = t.corners.map((c) => out * (l - c[1])); // how far into the core
      if (Math.max(...d) <= THROUGH_M || Math.min(...d) >= -THROUGH_M) continue;
      for (const [i, j] of [[0, 1], [1, 2], [2, 0]]) {
        if (d[i] > 0 === d[j] > 0) continue;
        const k = d[i] / (d[i] - d[j]);
        const [s, h] = [0, 2].map((a) => t.corners[i][a] + (t.corners[j][a] - t.corners[i][a]) * k);
        if (s > side.s0 + 0.02 && s < side.s1 - 0.02 && h > h0 + 0.02 && h < h1 - 0.02) found.push({ s, h, name: t.name });
      }
    }
  }
  return found;
}

/** The lining beside a station: the tunnel models' surfaces running along the track (a bore's skin and the steps of its
 * ribs), and the station's own upright ones (its bore stubs, the holes through its headwalls). Plates and walls across the
 * track meet the core square, as they should, and fittings (the blue light boxes) are no lining. A core standing in a
 * bore has the skin through it where the bore's top curves in over it. */
function liningOf(tris, tunnels) {
  const along = (t) => Math.abs(t.n[0]) < 0.5;
  return [...tris.filter((t) => !t.name.startsWith(CORE) && along(t) && Math.abs(t.n[2]) < 0.7), ...tunnels.filter(along)];
}

/** One end of the island: the open metres past it, the end wall and the floor beyond that wall. scene: what a look from a
 * track meets, the model and the tunnels beside it. */
function checkEnd(tris, { pEnd: lineEnd, way, sLast, side, sb, top }, scene = tris) {
  const mid = sb / 2;
  const wall = endWall(tris, { pEnd: lineEnd, way, sLast, side, sb, top });
  const pEnd = wall != null && way * (wall - lineEnd) > WALL_AT_END_M && floorRunsOn(tris, { pEnd: lineEnd, way, side, top }, wall) ? wall : lineEnd;
  const open = [];
  for (let s = pEnd + way * FROM_END_M; way * (sLast - s) >= 0; s += way) {
    const near = scene.filter((t) => t.s0 <= s && t.s1 >= s);
    for (const rise of LOOKS_M) {
      const h = top + rise;
      for (const [from, toward] of [[side * OFF_TRACK_M, side], [sb - side * OFF_TRACK_M, -side]]) {
        const reach = mid + Math.sign(mid - from) * MID_M;
        const lo = Math.min(from, reach);
        const hi = Math.max(from, reach);
        const blocked = near.some((t) => {
          const l = lAt(t, s, h);
          return l != null && l >= lo && l <= hi;
        });
        if (!blocked) open.push({ s, h: rise, from: toward === side ? 'northbound track' : 'other track' });
      }
    }
  }
  if (wall == null) return { openMetres: new Set(open.map((o) => o.s)).size, open, wall, floor: [] };
  // floor through the wall: past it, just behind it, where the wall stands (a walkway beside an end room is not),
  const faces = tris.filter((t) => Math.abs(t.n[0]) > 0.7 && t.s0 < wall + WALL_THICK_M && t.s1 > wall - WALL_THICK_M);
  const covers = (l) => [FOOT_M, OVER_GATE_M].every((rise) => faces.some((t) => {
    const s = sAt(t, l, top + rise);
    return s != null && Math.abs(s - wall) < WALL_THICK_M;
  }));
  // and in sight from a track: inside an end room or a solid core it shows nowhere
  const seen = ([s, l]) => [[side * OFF_TRACK_M, l], [l, sb - side * OFF_TRACK_M]].some(([a, b]) => {
    const [lo, hi] = [Math.min(a, b), Math.max(a, b)];
    return !tris.some((t) => {
      if (t.s0 > s || t.s1 < s) return false;
      const x = lAt(t, s, top + FOOT_M);
      return x != null && x > lo + 0.02 && x < hi - 0.02;
    });
  });
  // on the island itself: a ledge along a track's far wall runs on past the end, as it should
  const [islandLo, islandHi] = [Math.min(side * OFF_TRACK_M, sb - side * OFF_TRACK_M) - EDGE_M, Math.max(side * OFF_TRACK_M, sb - side * OFF_TRACK_M) + EDGE_M];
  const onIsland = (l) => l > islandLo && l < islandHi;
  const floor = tris.filter((t) => t.n[2] > 0.9 && t.corners.every((c) => Math.abs(c[2] - top) < FLOOR_BAND_M)
    && t.corners.some((c) => way * (c[0] - wall) > POKE_M && way * (c[0] - wall) < BEHIND_M && onIsland(c[1]) && covers(c[1]) && seen(c)))
    .map((t) => ({ name: t.name, corners: t.corners, past: Math.max(...t.corners.map((c) => way * (c[0] - wall))) }));
  return { openMetres: new Set(open.map((o) => o.s)).size, open, wall, floor };
}

/** Every underground island station model (or those named in `only`): both ends, checked. */
export async function checkPlatformEnds(only = null) {
  const north = await loadTrack('centerline_red_millbrae.json');
  const other = await loadTrack('centerline_red_other.json'); // the southbound track as the station builders lay it
  const stations = readSf('models.json').models.filter((m) => m.url.startsWith('sf/stations/') && m.kind === 'station' && !OPEN_AIR.has(m.name));
  const results = [];
  for (const entry of stations.filter((m) => !only || only.includes(m.name))) {
    const st = north.stations.find((x) => x.s_platform_start >= entry.s0 - 1 && x.s_platform_end <= entry.s1 + 1);
    if (!st) {
      results.push({ station: entry.name, skipped: 'no platform on the Red Line track' });
      continue;
    }
    const [p0, p1] = [st.s_platform_start, st.s_platform_end];
    const frame = trackFrame(north, entry.s0 - 5, entry.s1 + 5);
    const sb = otherTrackL(other, frame, p0, p1);
    const trial = Object.fromEntries((process.env.PLATFORM_ENDS_TRIAL ?? '').split(',').filter(Boolean).map((x) => x.split('=')));
    const file = trial[entry.url.split('/').pop()] ?? new URL(entry.url, ASSETS);
    const tris = inFrame(triangles(readGlb(file)), frame);
    const beside = readSf('models.json').models.filter((m) => m.kind === 'tunnel' && m.s0 < entry.s1 && m.s1 > entry.s0)
      .map((m) => ({ url: m.url, tris: inFrame(triangles(readGlb(new URL(m.url, ASSETS))), frame) }));
    const scene = [...tris, ...beside.flatMap((m) => m.tris)];
    const tunnels = beside.filter((m) => m.url.startsWith('sf/tunnels/')).flatMap((m) => m.tris);
    const core = tris.filter((t) => t.name.startsWith(CORE));
    const side = Math.sign(sb);
    const between = [Math.min(side * OFF_TRACK_M, sb - side * OFF_TRACK_M), Math.max(side * OFF_TRACK_M, sb - side * OFF_TRACK_M)];
    const top = sb == null ? null : floorTop(tris, ...between, p0, p1);
    if (top == null || Math.abs(sb) < 2 * OFF_TRACK_M + 1) {
      results.push({ station: entry.name, skipped: 'no island between the tracks' });
      continue;
    }
    const ends = [
      { end: 'south', ...checkEnd(tris, { pEnd: p0, way: -1, sLast: entry.s0 + 0.5, side, sb, top }, scene) },
      { end: 'north', ...checkEnd(tris, { pEnd: p1, way: 1, sLast: entry.s1 - 0.5, side, sb, top }, scene) },
    ];
    const lining = throughCore(core, liningOf(tris, tunnels));
    results.push({ station: entry.name, p0, p1, sb, top, ends, lining });
  }
  return results;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const results = await checkPlatformEnds(process.argv.length > 2 ? process.argv.slice(2) : null);
  let bad = false;
  for (const r of results) {
    if (r.skipped) {
      console.log(`${r.station.padEnd(36)} skipped: ${r.skipped}`);
      continue;
    }
    for (const e of r.ends) {
      const ok = e.openMetres === 0 && e.floor.length === 0;
      bad ||= !ok;
      const wall = e.wall == null ? 'no end wall' : `end wall ${(e.wall - (e.end === 'north' ? r.p1 : r.p0)).toFixed(1)} m from the platform's end`;
      const floor = e.floor.length ? `, floor past it: ${e.floor.length} faces up to ${Math.max(...e.floor.map((f) => f.past)).toFixed(2)} m (${[...new Set(e.floor.map((f) => f.name))].slice(0, 3).join(', ')})` : '';
      console.log(`${ok ? 'ok      ' : 'FAIL    '} ${r.station.padEnd(36)} ${e.end.padEnd(5)} open ${String(e.openMetres).padStart(3)} m, ${wall}${floor}`);
    }
    if (r.lining.length) {
      bad = true;
      const [s0, s1] = [Math.min(...r.lining.map((x) => x.s)), Math.max(...r.lining.map((x) => x.s))];
      console.log(`FAIL     ${r.station.padEnd(36)} lining through the core at s ${s0.toFixed(1)} to ${s1.toFixed(1)} (${[...new Set(r.lining.map((x) => x.name))].slice(0, 3).join(', ')})`);
    }
  }
  if (bad) process.exitCode = 1;
}
