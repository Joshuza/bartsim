// Check: can the outside of a tunnel, box or wall be seen through, round every tunnel mouth of the Red Line?
// Tunnel linings and many walls are built to be seen from one side only; from the other side the renderer draws nothing,
// so where nothing else covers them their outside is missing and the inside or the sky shows through. Like
// mouth-gaps.mjs this makes small pictures of the scenery in memory, but from more places outside each mouth (beside it low
// and high on both sides, over the tunnel, and back over the hill toward the mouth), and looks at what each ray meets first:
//   through    the back of a one-sided face: a wall, roof or side that is missing from here
//   hole       nothing at all where the ray comes down near the track: no ground
// Each is given as the area it covers where it lies, in square metres; less than LEAST_M2 is a seam.
//
//   node scripts/see-through.mjs [from s] [to s] [picture folder]
//   With a picture folder it writes what it saw (.ppm): seen surfaces grey, sky blue, see-through magenta, holes yellow.
//   node scripts/see-through.mjs --check    the self-check only
//   TRIAL=folder node scripts/see-through.mjs ...    models in that folder (by file name) in place of the live ones
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES } from './intrusions.mjs';
import { mouths } from './mouth-gaps.mjs';

// [name, eye, looking at], in the mouth's frame: metres along the track into the tunnel, left of it, and over the rail.
const SIDES = [['left', 1], ['right', -1]];
const EYES = [
  ['cab', [-30, 0, 2.6], [0, 0, 3]],
  ...SIDES.flatMap(([side, y]) => [
    [`low_${side}`, [-35, 12 * y, 4], [10, 0, 3]], // beside the open track, as the Trackside camera stands
    [`high_${side}`, [-25, 25 * y, 18], [15, 0, 2]],
    [`over_${side}`, [20, 18 * y, 22], [25, 0, 0]], // over the tunnel just past the mouth
    [`back_${side}`, [60, 20 * y, 15], [0, 0, 2]], // back over the hill toward the mouth
  ]),
];
const WIDE = 360, HIGH = 225, TAN = 0.8; // the pictures, and half their width over the distance (77 degrees across)
const NEAR_M = 140; // scenery farther from the mouth than this is left out
const SEEN_M = 120; // see-through farther from the eye than this is not counted: it is a few pixels
const LEAST_M2 = 0.5;
const SKIN_M = 0.6; // a drawn face this close behind a culled one, square to it, covers it, as a wall's outer skin covers the back of its inner one
const EYE_OVER_M = 1.7; // an eye stands at least this high over what is under it
const INSIDE_ONLY = /stn_sb_sky|oa_mouth_dark/; // cards made to be seen from inside only: from outside the real sky or hill shows
const LEAVES = /(?<!s)tree|leaf|leaves|crown|foliage|bush|shrub|grass|wire|fence|chainlink|ivy/i; // see-through by design ("street" is not a tree)

const local = (m, [x, y, z]) => {
  const [dx, dz] = [x - m.rail[0], z - m.rail[2]];
  return [dx * m.ahead[0] + dz * m.ahead[1], dx * m.ahead[1] - dz * m.ahead[0], y - m.rail[1]];
};

/** The part of a triangle in front of the eye, as triangles (as mouth-gaps.mjs cut()). */
function cut(v, near = 0.2) {
  if (v.every((p) => p[2] >= near)) return [v];
  const out = [];
  v.forEach((a, i) => {
    const b = v[(i + 1) % 3];
    if (a[2] >= near) out.push(a);
    if ((a[2] >= near) !== (b[2] >= near)) out.push(a.map((x, k) => x + ((near - a[2]) / (b[2] - a[2])) * (b[k] - x)));
  });
  return out.slice(2).map((c, i) => [out[0], out[i + 1], c]);
}

/** Along each ray from eye: the first surface the game draws (depth, what) and the first back of a one-sided face (backDepth, backWhat), which it does not. */
function picture(tris, eye, look) {
  const depth = new Float32Array(WIDE * HIGH).fill(Infinity);
  const what = new Int32Array(WIDE * HIGH).fill(-1);
  const backDepth = new Float32Array(WIDE * HIGH).fill(Infinity);
  const backWhat = new Int32Array(WIDE * HIGH).fill(-1);
  const f = look.map((v, k) => v - eye[k]);
  const n = Math.hypot(...f);
  f.forEach((v, k) => { f[k] = v / n; });
  const r = [f[1] / Math.hypot(f[0], f[1]), -f[0] / Math.hypot(f[0], f[1]), 0];
  const u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  const size = WIDE / 2 / TAN;
  const ray = (i, j) => [0, 1, 2].map((k) => f[k] + (r[k] * (i + 0.5 - WIDE / 2) + u[k] * (HIGH / 2 - j - 0.5)) / size);
  tris.forEach((t, index) => {
    const v = t.p.map((p) => {
      const q = p.map((x, k) => x - eye[k]);
      return [q[0] * r[0] + q[1] * r[1], q[0] * u[0] + q[1] * u[1] + q[2] * u[2], q[0] * f[0] + q[1] * f[1] + q[2] * f[2]];
    });
    for (const [a, b, c] of cut(v)) {
      const [A, B, C] = [a, b, c].map(([x, y, w]) => [WIDE / 2 + (x / w) * size, HIGH / 2 - (y / w) * size, 1 / w]);
      const area = (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]);
      if (Math.abs(area) < 1e-9) continue;
      const back = area > 0 && !t.both; // the picture's y goes down
      for (let j = Math.max(0, Math.ceil(Math.min(A[1], B[1], C[1]) - 0.5)); j < Math.min(HIGH, Math.max(A[1], B[1], C[1])); j++) {
        for (let i = Math.max(0, Math.ceil(Math.min(A[0], B[0], C[0]) - 0.5)); i < Math.min(WIDE, Math.max(A[0], B[0], C[0])); i++) {
          const [x, y] = [i + 0.5, j + 0.5];
          const wb = ((x - A[0]) * (C[1] - A[1]) - (y - A[1]) * (C[0] - A[0])) / area;
          const wc = ((B[0] - A[0]) * (y - A[1]) - (B[1] - A[1]) * (x - A[0])) / area;
          if (wb < 0 || wc < 0 || wb + wc > 1) continue;
          const d = 1 / (A[2] + wb * (B[2] - A[2]) + wc * (C[2] - A[2]));
          const [near, which] = back ? [backDepth, backWhat] : [depth, what];
          if (d < near[j * WIDE + i]) { near[j * WIDE + i] = d; which[j * WIDE + i] = index; }
        }
      }
    }
  });
  return { depth, what, backDepth, backWhat, ray, size };
}

/** A plain grey for a face, lighter the more it faces up (as mouth-gaps.mjs shade()). */
function shade({ p: [a, b, c] }) {
  const [u, v] = [b, c].map((q) => q.map((x, k) => x - a[k]));
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const light = 0.35 + (0.45 * Math.abs(n[2]) + 0.2 * Math.abs(n[0])) / (Math.hypot(...n) || 1);
  return [230, 228, 220].map((x) => x * light);
}

/** How far behind a culled face, square to it, the drawn surface lies, given the ray (forward part 1) and the depth between them. */
function behind({ p: [a, b, c] }, ray, gap) {
  if (gap === Infinity) return Infinity;
  const [u, v] = [b, c].map((q) => q.map((x, k) => x - a[k]));
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  return (gap * Math.abs(n[0] * ray[0] + n[1] * ray[1] + n[2] * ray[2])) / (Math.hypot(...n) || 1);
}

/** The highest surface over a place, or -Infinity: an eye is kept above it, as the free camera is kept out of the ground. */
function topAt(tris, x, y) {
  let top = -Infinity;
  for (const { p: [a, b, c] } of tris) {
    const area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (Math.abs(area) < 1e-6) continue;
    const wb = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area;
    const wc = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area;
    if (wb >= 0 && wc >= 0 && wb + wc <= 1) top = Math.max(top, a[2] + wb * (b[2] - a[2]) + wc * (c[2] - a[2]));
  }
  return top;
}

/** { through, hole }: square metres of each seen at one mouth, the most from any eye, where, and in which model.
 * `worst` gathers, for every model:material seen through, the most square metres from any one eye; `eyes` where each eye stood. */
export function look(tris, save = () => {}, worst = {}, eyes = {}) {
  const found = {};
  for (const [name, [x, y, z], at] of EYES) {
    const eye = [x, y, Math.max(z, topAt(tris, x, y) + EYE_OVER_M)];
    eyes[name] = { eye, at };
    const { depth, what, backDepth, backWhat, ray, size } = picture(tris, eye, at);
    const sum = {};
    const seen = new Uint8Array(WIDE * HIGH * 3);
    const note = (kind, p, area, model) => {
      const s = (sum[kind] ??= { m2: 0, at: [0, 0, 0], models: {} });
      s.m2 += area;
      p.forEach((v, k) => { s.at[k] += v * area; });
      if (model) s.models[model] = (s.models[model] ?? 0) + area;
    };
    for (let j = 0; j < HIGH; j++) for (let i = 0; i < WIDE; i++) {
      const k = j * WIDE + i, d = ray(i, j), far = backDepth[k];
      const t = what[k] >= 0 ? tris[what[k]] : null;
      let colour = t ? shade(t) : [120, 170, 230];
      if (backWhat[k] >= 0 && far < SEEN_M && behind(tris[backWhat[k]], d, depth[k] - far) > SKIN_M) {
        note('through', d.map((v, c) => eye[c] + v * far), (far / size) ** 2, tris[backWhat[k]].model);
        colour = [255, 40, 220];
      } else if (!t && d[2] < 0) {
        const down = (-1.5 - eye[2]) / d[2];
        const q = d.map((v, c) => eye[c] + v * down);
        if (Math.hypot(q[0], q[1]) < 40) { note('hole', q, (down / size) ** 2); colour = [250, 230, 20]; }
      }
      seen.set(colour, k * 3);
    }
    save(name, seen);
    for (const [model, area] of Object.entries(sum.through?.models ?? {})) worst[model] = Math.max(worst[model] ?? 0, area);
    for (const [kind, s] of Object.entries(sum)) {
      if (s.m2 > LEAST_M2 && s.m2 > (found[kind]?.m2 ?? 0)) {
        const model = Object.entries(s.models).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([m, a]) => `${m} ${a.toFixed(1)}`).join('; ');
        found[kind] = { m2: s.m2, at: s.at.map((v) => v / s.m2), from: name, model };
      }
    }
  }
  return found;
}

/** Every mouth between two places on the line, with what can be seen through round it. */
export function checkMouths(from = -Infinity, to = Infinity, pictures = null) {
  const assets = new URL('../../assets/', import.meta.url);
  const readJson = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, assets)));
  if (pictures) mkdirSync(pictures, { recursive: true });
  const files = ['centerline_red.json', 'centerline_red_other.json', 'centerline_red_millbrae.json'];
  const all = files.flatMap((f) => mouths(readJson(f), f.replace(/centerline_|\.json/g, ''))).filter((m) => m.s >= from && m.s <= to);
  const tris = all.map(() => []);
  const red = LINES.find((l) => l.route === 'red').route;
  for (const entry of readJson('models.json').models.filter((m) => !m.route || m.route === red)) {
    if (!all.some((m) => entry.s0 == null || (m.s > entry.s0 - 600 && m.s < entry.s1 + 600))) continue;
    const trial = process.env.TRIAL && `${process.env.TRIAL}/${entry.url.split('/').pop()}`; // TRIAL=folder: models there in place of the live ones
    const glb = readGlb(trial && existsSync(trial) ? pathToFileURL(trial) : new URL(entry.url, assets));
    const both = new Map((glb.json.materials ?? []).map((m) => [m.name, !!m.doubleSided]));
    const model = entry.url.split('/').pop();
    eachTriangle(glb, (a, b, c, mesh) => {
      if (LEAVES.test(mesh) || INSIDE_ONLY.test(mesh)) return;
      all.forEach((m, k) => {
        if (Math.abs(a[0] - m.rail[0]) > 2 * NEAR_M || Math.abs(a[2] - m.rail[2]) > 2 * NEAR_M) return;
        const p = [a, b, c].map((q) => local(m, q));
        if ([0, 1].some((x) => p.every((q) => q[x] > NEAR_M) || p.every((q) => q[x] < -NEAR_M))) return;
        tris[k].push({ p, both: both.get(mesh.slice(mesh.indexOf(':') + 1)) ?? true, model: `${model}:${mesh.slice(mesh.indexOf(':') + 1)}` });
      });
    }, { instanced: true });
  }
  return all.map((m, k) => {
    const save = pictures ? (name, seen) => writeFileSync(`${pictures}/${m.name}_${Math.round(m.s)}_${name}.ppm`, Buffer.concat([Buffer.from(`P6 ${WIDE} ${HIGH} 255\n`), seen])) : undefined;
    const worst = {}, eyes = {};
    return { ...m, found: look(tris[k], save, worst, eyes), worst, eyes };
  });
}

export const describe = (m) => Object.entries(m.found).map(([kind, f]) => `${m.name} s ${m.s.toFixed(0)} ${kind} ${f.m2.toFixed(1)} m2, about ${f.at[0].toFixed(0)} m in, ${f.at[1].toFixed(0)} m left, ${f.at[2].toFixed(0)} m up, from ${f.from}${f.model ? `, ${f.model}` : ''}`).join('\n');

/** A box seen from outside passes when its outside is built or both-sided, and not when only its inside is. */
export function selfCheck() {
  const quad = (a, b, c, d, more) => [{ p: [a, b, c], ...more }, { p: [a, c, d], ...more }];
  const ground = quad([-200, -200, -0.2], [200, -200, -0.2], [200, 200, -0.2], [-200, 200, -0.2], { both: true });
  // A box 6 m wide and 6 m high from the mouth on: its walls and roof facing in (seen from inside only).
  const inside = (more) => [
    ...quad([0, 3, 0], [100, 3, 0], [100, 3, 6], [0, 3, 6], more),
    ...quad([0, -3, 6], [100, -3, 6], [100, -3, 0], [0, -3, 0], more),
    ...quad([0, -3, 6], [0, 3, 6], [100, 3, 6], [100, -3, 6], more),
  ];
  assert.deepEqual(look([...ground, ...inside({ both: true })]), {}, 'a both-sided box passes');
  const open = look([...ground, ...inside({ both: false, model: 'box' })]);
  assert.ok(open.through && open.through.model.startsWith('box '), 'an inside-only box is seen through from outside');
  const flip = ([a, b, c]) => [a, c, b];
  const outside = inside({ both: false }).map((t) => ({ ...t, p: flip(t.p).map(([x, y, z]) => [x, y * 1.05, z + 0.1]) }));
  const headwall = [[3, 20, 0, 12], [-20, -3, 0, 12], [-3, 3, 6, 12]].flatMap(([y0, y1, z0, z1]) => quad([0, y0, z0], [0, y1, z0], [0, y1, z1], [0, y0, z1], { both: true }));
  assert.deepEqual(look([...ground, ...inside({ both: false }), ...outside, ...headwall]), {}, 'an inside-only box with its outside and headwall built passes');
  const skinBehind = inside({ both: false }).map((t) => ({ ...t, p: flip(t.p).map(([x, y, z]) => [x, y * 0.98, z - 0.05]) }));
  const farEnd = quad([100, -3, 0], [100, 3, 0], [100, 3, 6], [100, -3, 6], { both: true }); // the tunnel goes on: its far end is no opening
  assert.deepEqual(look([...ground, ...inside({ both: false }), ...skinBehind, ...headwall, ...farEnd]), {}, 'an outer skin a few cm behind the inner one covers it, as the game culls the inner one\'s back');
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  selfCheck();
  if (process.argv[2] === '--check') console.log('checks pass');
  else {
    const [from, to, pictures] = process.argv.slice(2);
    const found = checkMouths(from == null ? -Infinity : Number(from), to == null ? Infinity : Number(to), pictures);
    const bad = found.filter((m) => Object.keys(m.found).length);
    for (const m of bad) console.log(describe(m));
    if (pictures) writeFileSync(`${pictures}/found_${from}_${to}.json`, JSON.stringify(found.map(({ name, s, rail, ahead, found: f, worst, eyes }) => ({ name, s, rail, ahead, found: f, worst, eyes })), null, 1));
    console.log(`${found.length} mouths, ${bad.length} of them seen through somewhere`);
    process.exitCode = bad.length ? 1 : 0;
  }
}
