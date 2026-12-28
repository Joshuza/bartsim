// Finds where each station's reflection probe (src/stationProbe.js) hangs and writes src/stationProbeSpots.js.
// The spot is over the middle of the station's model, 2.5 m over the rail. Where a stair, a room or a floor fills that
// place it moves along the track, as little as it can, until the probe is in open air.
//   node sim/scripts/stationProbeSpots.mjs            from the repo root, after a station model changed (about a minute)
// test-models/stationProbe.test.js checks every station's spot against its model with the same functions.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { STATION_PROBE } from '../src/config.js';
import { eachTriangle, readGlb } from './clearance.mjs';

const STEP_M = 2, FAR_M = 80;
/** A good spot sees next to no backs of faces (those draw as nothing: it would be inside a solid), has air round it and
 * looks far down the platform in part of its view (in a closed room it would not). */
export const GOOD = { inside: 0.12, nearM: 0.4, farShare: 0.04 };
const FAR_VIEW_M = 12;

/** @param {number} count @returns {number[][]} directions spread evenly over the whole sphere (Fibonacci spiral) */
export const directions = (count) => Array.from({ length: count }, (_, i) => {
  const y = 1 - 2 * (i + 0.5) / count, r = Math.sqrt(1 - y * y), a = i * 2.39996;
  return [r * Math.cos(a), y, r * Math.sin(a)];
});

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** @param {string} file a station's glb @returns {{triangles: object[], centre: number[]}} and the middle of its box */
export function readStation(file) {
  const glb = readGlb(file);
  const open = new Set((glb.json.materials ?? []).filter((m) => m.doubleSided).map((m) => m.name));
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity], triangles = [];
  eachTriangle(glb, (A, B, C, name) => {
    const a = [...A], u = B.map((v, k) => v - a[k]), v = C.map((q, k) => q - a[k]);
    for (const p of [A, B, C]) p.forEach((q, k) => { lo[k] = Math.min(lo[k], q); hi[k] = Math.max(hi[k], q); });
    triangles.push({ a, u, v, n: cross(u, v), twoSided: open.has(name.slice(name.lastIndexOf(':') + 1)) });
  }, { instanced: true });
  return { triangles, centre: lo.map((v, k) => (v + hi[k]) / 2) };
}

/** @returns {{inside: number, nearM: number, farShare: number}} the share of the view that meets a face from behind, the
 * nearest face, and the share of the view with nothing nearer than FAR_VIEW_M */
export function look(triangles, eye, dirs) {
  const nearest = new Float64Array(dirs.length).fill(Infinity), behind = new Uint8Array(dirs.length);
  for (const { a, u, v, n, twoSided } of triangles) {
    const w = eye.map((q, k) => q - a[k]), h = dot(n, w);
    for (let i = 0; i < dirs.length; i++) {
      const d = dirs[i], nd = dot(n, d);
      if (Math.abs(nd) < 1e-12) continue;
      const t = -h / nd; // Moller and Trumbore's test, with the plane's distance first
      if (t < 0 || t >= nearest[i]) continue;
      const q = cross(w, d), p = -dot(v, q) / nd, r = dot(u, q) / nd;
      if (p < 0 || r < 0 || p + r > 1) continue;
      nearest[i] = t;
      behind[i] = nd > 0 && !twoSided ? 1 : 0;
    }
  }
  return { inside: behind.reduce((sum, b) => sum + b, 0) / dirs.length, nearM: Math.min(...nearest), farShare: nearest.filter((m) => m > FAR_VIEW_M).length / dirs.length };
}

export const isGood = ({ inside, nearM, farShare }) => inside <= GOOD.inside && nearM >= GOOD.nearM && farShare >= GOOD.farShare;

/** The shortest move along the track that gives a good spot. place(m) is the spot after a move of m metres. */
export function findMove(triangles, place, dirs) {
  for (let m = 0; m <= FAR_M; m += STEP_M) {
    for (const move of m ? [m, -m] : [0]) if (isGood(look(triangles, place(move), dirs))) return move;
  }
  return null;
}

const MODELS = new URL('../../assets/sf/', import.meta.url), OUT = new URL('../src/stationProbeSpots.js', import.meta.url);

/** Every station model, by its file's name without the ending. */
export const stationFiles = () => readdirSync(new URL('stations/', MODELS)).filter((f) => f.endsWith('.glb') && !f.endsWith('.web.glb'))
  .map((f) => ({ key: f.slice(0, -4), file: new URL(`stations/${f}`, MODELS) }));

/** The spot after a move of m metres along the track beside the station: [x, y, z] as in the scene, to the 0.1 m the table keeps. */
function spotBeside(points, [x, , z]) {
  const far = (p) => Math.hypot(p[1] - x, -p[2] - z); // a point of the line is [s, east, north, up, ...]
  const at = points.reduce((best, p, i) => (far(p) < far(points[best]) ? i : best), 0);
  const [p, q] = [points[Math.max(0, at - 1)], points[Math.min(points.length - 1, at + 1)]];
  const long = Math.hypot(q[1] - p[1], q[2] - p[2]), [east, north] = [(q[1] - p[1]) / long, (q[2] - p[2]) / long];
  return (m) => [x + m * east, points[at][3] + STATION_PROBE.heightM, z - m * north].map((v) => +v.toFixed(1));
}

function main() {
  const points = ['centerline', 'centerline_red'].flatMap((f) => JSON.parse(readFileSync(new URL(`${f}.json`, MODELS))).points);
  const say = (r) => `${(100 * r.inside).toFixed(0)} % inside a solid, nearest face ${r.nearM.toFixed(2)} m, far view ${(100 * r.farShare).toFixed(0)} %`;
  const dirs = directions(400), lines = stationFiles().map(({ key, file }) => {
    const { triangles, centre } = readStation(file), place = spotBeside(points, centre), move = findMove(triangles, place, dirs);
    if (move === null) throw new Error(`${key}: no open air within ${FAR_M} m of the middle`);
    console.log(`${key.padEnd(42)} middle ${say(look(triangles, place(0), dirs))}; moved ${move} m: ${say(look(triangles, place(move), dirs))}`);
    return `  '${key}': [${place(move).map((v) => v.toFixed(1)).join(', ')}],`;
  });
  const text = readFileSync(OUT, 'utf8'), [from, to] = ['export const SPOTS = {\n', '};\n'];
  const a = text.indexOf(from) + from.length;
  writeFileSync(OUT, text.slice(0, a) + lines.join('\n') + '\n' + text.slice(text.indexOf(to, a)));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();
