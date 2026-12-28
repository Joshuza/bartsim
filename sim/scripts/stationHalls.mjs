// Measures the hall round each station's reflection probe (src/stationProbe.js) and writes src/stationHalls.js.
// A polished floor reads the probe's picture as a box round the probe (placeLight.js). One box size for every station
// put Montgomery's ceiling 4 m over the probe where it is 2.3 m, so its lamps were mirrored as if far down the hall and
// barely moved on screen as the player walked. Here each station with a polished floor (config.js POLISHED_FLOORS) gets
// its own box: the sides across and the ceiling and floor where rays from the probe's spot meet the model, in a cone
// toward each, and the two ends where the polished floor ends. A ray is counted at the far quarter of its cone's hits, so
// a column or a lamp in the way moves a side little. Along the platform the rays met the stair cores that stand on it
// a few metres off, and a box can hold nothing inside it, so the ends are the platform's. The others keep the box
// placeLight.js assumes. The signs the probe leaves out (wetReflection.js) are left out here too.
//   node sim/scripts/stationHalls.mjs            from the repo root, after a station model or its probe's spot changed
//   ONLY=montgomery node sim/scripts/stationHalls.mjs   one station, printed and not written
import { readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { eachTriangle, readGlb } from './clearance.mjs';
import { directions, stationFiles } from './stationProbeSpots.mjs';
import { SPOTS } from '../src/stationProbeSpots.js';
import { leftOutOfProbe, polishOf } from '../src/wetReflection.js';

const CONE_DEG = 20; // the rays toward a side lie within this angle of it
const FAR_SHARE = 0.75; // a side is where this share of its rays have met something
const OPEN_M = 150; // a ray that meets nothing counts as meeting a side this far off
const OUT = new URL('../src/stationHalls.js', import.meta.url);
const MODELS = new URL('../../assets/sf/', import.meta.url);

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const share = (values, part) => [...values].sort((x, y) => x - y)[Math.floor((values.length - 1) * part)];

/** The station a model's pieces name (wetReflection.js stationKey). */
const stationOf = (json) => {
  const node = (json.nodes ?? []).find((n) => (n.name ?? '').startsWith('station_'));
  return node ? node.name.slice(8).replace(/_s-?\d+_s-?\d+$/, '') : '';
};

/** Whether a station's model has a polished floor. */
// Stations not measured, with why: their polished floors keep the probe as it was (placeLight.js).
export const LEFT_OUT = {
  red_san_francisco_international_airport: 'its probe hangs 0.5 m from a wall; SFO is the menu film lane\'s for now',
};
// Stations whose box is set by hand from the model's walls, with why: the ray cone can't find them.
export const BY_HAND = {
  red_san_francisco_international_airport_concourse: { box: { along: [-0.9563, 0.2923], min: [-7.7, -1.5, -12], max: [13.8, 2.7, 11.4] }, why: 'glass panes stand 1.9 m from the probe and the platform side is open; the box runs from the platform edge to the steel wall and from the doors to the bumpers (SFO lane, Dec 22)' },
};
export const hasPolishedFloor = (json) => (json.materials ?? []).some((m) => polishOf(stationOf(json), m.name ?? '') > 0);

/** The faces of a station's model that its probe sees (every one but the signs'), and the corners of its polished floor. */
export function probeFaces(glb) {
  const station = stationOf(glb.json), triangles = [], floor = [];
  eachTriangle(glb, (A, B, C, name) => {
    const material = name.slice(name.lastIndexOf(':') + 1);
    if (leftOutOfProbe(material)) return;
    if (polishOf(station, material) > 0) floor.push(A, B, C);
    const a = [...A], u = B.map((v, k) => v - a[k]), v = C.map((q, k) => q - a[k]);
    triangles.push({ a, u, v, n: cross(u, v) });
  }, { instanced: true });
  return { triangles, floor };
}

/** How far each ray goes from the eye before it meets a face, or OPEN_M (Moller and Trumbore, as stationProbeSpots.mjs). */
export function reach(triangles, eye, dirs) {
  const nearest = new Float64Array(dirs.length).fill(OPEN_M);
  for (const { a, u, v, n } of triangles) {
    const w = eye.map((q, k) => q - a[k]), h = dot(n, w);
    for (let i = 0; i < dirs.length; i++) {
      const d = dirs[i], nd = dot(n, d);
      if (Math.abs(nd) < 1e-12) continue;
      const t = -h / nd;
      if (t < 0 || t >= nearest[i]) continue;
      const q = cross(w, d), p = -dot(v, q) / nd, r = dot(u, q) / nd;
      if (p < 0 || r < 0 || p + r > 1) continue;
      nearest[i] = t;
    }
  }
  return nearest;
}

/** The way along the track at the spot, level, as [x, z] in the scene (as stationProbeSpots.mjs spotBeside finds it). */
function alongAt(points, [x, , z]) {
  const far = (p) => Math.hypot(p[1] - x, -p[2] - z); // a point of the line is [s, east, north, up, ...]
  const at = points.reduce((best, p, i) => (far(p) < far(points[best]) ? i : best), 0);
  const [p, q] = [points[Math.max(0, at - 1)], points[Math.min(points.length - 1, at + 1)]];
  const long = Math.hypot(q[1] - p[1], q[2] - p[2]);
  return [(q[1] - p[1]) / long, -(q[2] - p[2]) / long];
}

/**
 * The hall's box round the spot, its sides as [across, up, along] in metres from the spot, across = up x along as in
 * placeLight.js. @param {{triangles: object[], floor: number[][]}} faces @param {number[]} along [x, z]
 * @returns {{along: number[], min: number[], max: number[]}}
 */
export function measureHall({ triangles, floor }, spot, along) {
  const axes = [[along[1], 0, -along[0]], [0, 1, 0], [along[0], 0, along[1]]]; // across, up, along in the scene
  const all = directions(4000), cos = Math.cos((CONE_DEG * Math.PI) / 180);
  const side = (k, sign) => {
    const dirs = all.filter((d) => sign * dot(d, axes[k]) >= cos);
    const hits = reach(triangles, spot, dirs);
    return sign * share(dirs.map((d, i) => sign * dot(d, axes[k]) * hits[i]), FAR_SHARE); // how far off, then which way
  };
  const ends = floor.map((p) => dot(p.map((q, k) => q - spot[k]), axes[2]));
  const round = (v) => +v.toFixed(1);
  return {
    along: along.map((v) => +v.toFixed(4)),
    min: [side(0, -1), side(1, -1), Math.min(...ends)].map(round),
    max: [side(0, 1), side(1, 1), Math.max(...ends)].map(round),
  };
}

function main() {
  const points = ['centerline', 'centerline_red'].flatMap((f) => JSON.parse(readFileSync(new URL(`${f}.json`, MODELS))).points);
  const only = process.env.ONLY;
  const lines = [];
  for (const { key, file } of stationFiles()) {
    if ((only && key !== only) || !SPOTS[key] || LEFT_OUT[key]) continue;
    if (BY_HAND[key]) {
      const { along, min, max } = BY_HAND[key].box;
      lines.push(`  '${key}': { along: [${along.join(', ')}], min: [${min.join(', ')}], max: [${max.join(', ')}] },`);
      continue;
    }
    const glb = readGlb(file);
    if (!hasPolishedFloor(glb.json)) continue;
    const hall = measureHall(probeFaces(glb), SPOTS[key], alongAt(points, SPOTS[key]));
    console.log(`${key.padEnd(42)} across ${hall.min[0]} to ${hall.max[0]}, floor ${hall.min[1]}, ceiling ${hall.max[1]}, along ${hall.min[2]} to ${hall.max[2]}`);
    lines.push(`  '${key}': { along: [${hall.along.join(', ')}], min: [${hall.min.join(', ')}], max: [${hall.max.join(', ')}] },`);
  }
  if (only) return void console.log(lines.join('\n'));
  const text = readFileSync(OUT, 'utf8'), [from, to] = ['export const HALLS = {\n', '};\n'];
  const a = text.indexOf(from) + from.length;
  writeFileSync(OUT, text.slice(0, a) + lines.join('\n') + '\n' + text.slice(text.indexOf(to, a)));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();
