// Check: does the ground close up round every tunnel mouth?
// At each place where a track of the Red Line goes into a tunnel it makes small pictures of the scenery in
// memory, one from the cab 30 m out and two from the air either side, and looks at what each ray meets first:
//   gap        the ray goes into the hill beside or over the mouth and meets nothing there: the ground and
//              the concrete face do not touch, and the sky or the inside of the hill shows through
//   underside  the ray meets level ground from below: a torn edge, or the hill seen from inside
// A patch thinner than 3 pixels counts as a seam, however long.
//   hole       the ray comes down beside the track, where there should be ground, and there is none
// Each is given as the area it covers where it lies, in square metres. Less than LEAST_M2 is a seam.
//
//   node scripts/mouth-gaps.mjs [from s] [to s] [assets folder] [picture folder]
//   With a picture folder it writes what it saw (.ppm): ground green, tunnel grey, the rest white, sky blue;
//   gaps pink, undersides red, holes yellow.
//   node scripts/mouth-gaps.mjs --check    the self-check only
//
// Reads the plain .glb files, as stray-triangles.mjs does, so it needs no browser. Run it after each line build.
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES } from './intrusions.mjs';

const EYES = [['cab', -30, 0, 2.6], ['left', -22, 14, 16], ['right', -22, -14, 16]]; // along the track into the tunnel, left, up
const WIDE = 480, HIGH = 300, TAN = 0.8; // the pictures, and half their width over the distance (77 degrees across)
const NEAR_M = 90; // scenery farther from the mouth than this is left out
const BESIDE_M = 14, OVER_M = 12; // how far beside the track and over the rail the face is looked at
const THICK_M = 8; // a ray that meets nothing this far into the hill has gone through a gap
const LEAST_M2 = 0.25;
const KINDS = ['gap', 'underside', 'hole'];
const RAIL_M = 0.87; // each rail from the track centre: 1.74 m between rail centres in the live models
const OPEN_TOP_M = 4.45, OPEN_SIDE_M = 1.9; // a tunnel's inside over the rail, and past each rail (blender/tunnel_common.py BOX_TOP, BOX_LEFT)
const GROUND = /ground_red\/near|red_(north|south|millbrae)_s|west_oakland|above_ground\.glb/;
const LEAVES = /(?<!s)tree|leaf|leaves|crown|foliage|bush|shrub|grass|wire|fence|chainlink|ivy/i; // see-through or thin: the chain-link fence on the cut walls; "street" is not a tree, as in see-through.mjs (Balboa's street deck)

/** Every mouth of the Red Line: where a centerline changes between tunnel and open track. into is 1 when the tunnel lies ahead. */
export function mouths(line, name) {
  const at = (s) => {
    const i = Math.max(1, line.points.findIndex((p) => p[0] >= s));
    const [a, b] = [line.points[i - 1], line.points[i]];
    const t = (s - a[0]) / (b[0] - a[0]);
    const n = Math.hypot(b[1] - a[1], b[2] - a[2]);
    const main = a.length > 4 ? a[4] + (b[4] - a[4]) * t : s; // the other track's list also gives the place along ours
    return { s: main, p: [1, 2, 3].map((k) => a[k] + (b[k] - a[k]) * t), d: [(b[1] - a[1]) / n, (b[2] - a[2]) / n] };
  };
  const out = [];
  for (let i = 1; i < line.segments.length; i++) {
    const [a, b] = [line.segments[i - 1], line.segments[i]];
    if ((a.kind === 'tunnel') === (b.kind === 'tunnel')) continue;
    const into = b.kind === 'tunnel' ? 1 : -1;
    const { p, d, s } = at(b.s0);
    out.push({ name, s, into, rail: [p[0], p[2], -p[1]], ahead: [d[0] * into, -d[1] * into] });
  }
  return out;
}

/** A point in the mouth's own frame: along the track into the tunnel, left, and over the rail. */
const local = (m, [x, y, z]) => {
  const [dx, dz] = [x - m.rail[0], z - m.rail[2]];
  return [dx * m.ahead[0] + dz * m.ahead[1], dx * m.ahead[1] - dz * m.ahead[0], y - m.rail[1]];
};

/** The first surface along each ray from eye: its distance, whether seen from its front, and which kind it is. */
function picture(tris, eye, look) {
  const depth = new Float32Array(WIDE * HIGH).fill(Infinity);
  const what = new Int32Array(WIDE * HIGH).fill(-1);
  const f = [look[0] - eye[0], look[1] - eye[1], look[2] - eye[2]];
  const n = Math.hypot(...f);
  f.forEach((v, i) => { f[i] = v / n; });
  const r = [f[1] / Math.hypot(f[0], f[1]), -f[0] / Math.hypot(f[0], f[1]), 0];
  const u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  const size = WIDE / 2 / TAN;
  const ray = (i, j) => [0, 1, 2].map((k) => f[k] + (r[k] * (i + 0.5 - WIDE / 2) + u[k] * (HIGH / 2 - j - 0.5)) / size);
  tris.forEach((t, index) => {
    const v = t.p.map((p) => {
      const q = [p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]];
      return [q[0] * r[0] + q[1] * r[1], q[0] * u[0] + q[1] * u[1] + q[2] * u[2], q[0] * f[0] + q[1] * f[1] + q[2] * f[2]];
    });
    for (const [a, b, c] of cut(v)) {
      const [A, B, C] = [a, b, c].map(([x, y, w]) => [WIDE / 2 + (x / w) * size, HIGH / 2 - (y / w) * size, 1 / w]);
      const area = (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]);
      if (Math.abs(area) < 1e-9) continue;
      const front = area < 0; // the picture's y goes down
      if (!front && !t.both) continue;
      for (let j = Math.max(0, Math.ceil(Math.min(A[1], B[1], C[1]) - 0.5)); j < Math.min(HIGH, Math.max(A[1], B[1], C[1])); j++) {
        for (let i = Math.max(0, Math.ceil(Math.min(A[0], B[0], C[0]) - 0.5)); i < Math.min(WIDE, Math.max(A[0], B[0], C[0])); i++) {
          const [x, y] = [i + 0.5, j + 0.5];
          const wb = ((x - A[0]) * (C[1] - A[1]) - (y - A[1]) * (C[0] - A[0])) / area;
          const wc = ((B[0] - A[0]) * (y - A[1]) - (B[1] - A[1]) * (x - A[0])) / area;
          if (wb < 0 || wc < 0 || wb + wc > 1) continue;
          const d = 1 / (A[2] + wb * (B[2] - A[2]) + wc * (C[2] - A[2]));
          if (d < depth[j * WIDE + i]) { depth[j * WIDE + i] = d; what[j * WIDE + i] = index * 2 + (front ? 0 : 1); }
        }
      }
    }
  });
  return { depth, what, ray, size };
}

/** The part of a triangle in front of the eye, as triangles. */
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

/** How many metres left of ours each rail passes into the mouth. */
function railsAt(tris) {
  const out = [-RAIL_M, RAIL_M]; // the mouth's own track, which may have no rail triangles before it
  for (const { p, rail } of tris) {
    if (!rail) continue;
    const [a, b] = [p.reduce((x, y) => (y[0] < x[0] ? y : x)), p.reduce((x, y) => (y[0] > x[0] ? y : x))];
    if (a[0] < 0 && b[0] > -8) out.push(b[0] > 0 ? a[1] + ((b[1] - a[1]) * -a[0]) / (b[0] - a[0]) : b[1]); // OSM's extra tracks stop a little short
  }
  return [...new Set(out.map((l) => Math.round(l * 2) / 2))];
}

/** How high the ground lies over the rail just inside the mouth, by metres left of the track: the least of a few places (null where there is none). */
function hilltop(tris) {
  const at = (into, left) => {
    let top = null;
    for (const { p: [a, b, c], ground } of tris) {
      if (!ground) continue;
      const area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
      if (Math.abs(area) < 1e-6) continue;
      const [x, y] = [into, left];
      const wb = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area;
      const wc = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area;
      if (wb < 0 || wc < 0 || wb + wc > 1) continue;
      top = Math.max(top ?? -Infinity, a[2] + wb * (b[2] - a[2]) + wc * (c[2] - a[2]));
    }
    return top;
  };
  return (left) => {
    const tops = [2, THICK_M - 1].flatMap((x) => [-1, 0, 1].map((d) => at(x, left + d))).filter((z) => z != null);
    return tops.length ? Math.min(...tops) : null;
  };
}

/** A plain colour for a triangle, lighter the more it faces up. */
function shade({ p: [a, b, c], ground, tunnel }) {
  const [u, v] = [b, c].map((q) => q.map((x, k) => x - a[k]));
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const light = 0.35 + (0.45 * Math.abs(n[2]) + 0.2 * Math.abs(n[0])) / (Math.hypot(...n) || 1);
  return (ground ? [120, 200, 110] : tunnel ? [150, 150, 160] : [250, 245, 235]).map((x) => x * light);
}

/** Whether the eye is under a triangle that lies mostly level, so that it sees that ground from below. A side of a
 * kerb or a cut seen from behind is no underside. */
function below({ p: [a, b, c] }, eye) {
  const [u, v] = [b, c].map((q) => q.map((x, k) => x - a[k]));
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]].map((x, k, all) => (all[2] < 0 ? -x : x));
  return n[2] > 0.5 * Math.hypot(...n) && n.reduce((sum, x, k) => sum + x * (eye[k] - a[k]), 0) < 0;
}

/** { gap, underside, hole }: square metres of each seen at one mouth, the most from any eye, and where. */
export function look(tris, save = () => {}) {
  const found = {};
  const top = hilltop(tris);
  const rails = railsAt(tris);
  const hill = Array.from({ length: 2 * BESIDE_M + 1 }, (_, k) => top(k - BESIDE_M));
  for (const [name, along, left, up] of EYES) {
    const eye = [along, left, up];
    const { depth, what, ray, size } = picture(tris, eye, [0, 0, 3]);
    const sum = {};
    const seen = new Uint8Array(WIDE * HIGH * 3);
    const paint = (k, colour) => seen.set(colour, k * 3);
    const mark = new Uint8Array(WIDE * HIGH), spot = new Float64Array(WIDE * HIGH * 4); // what each pixel saw, where and how big
    const note = (k, kind, at, area) => { mark[k] = KINDS.indexOf(kind) + 1; spot.set([...at, area], k * 4); };
    for (let j = 0; j < HIGH; j++) for (let i = 0; i < WIDE; i++) {
      const k = j * WIDE + i, d = ray(i, j), far = depth[k];
      const face = -eye[0] / d[0]; // where the ray passes the plane of the mouth
      const p = d.map((v, n) => eye[n] + v * face);
      const t = what[k] >= 0 ? tris[what[k] >> 1] : null;
      paint(k, t ? shade(t) : [120, 170, 230]);
      const through = p[2] < OPEN_TOP_M && rails.some((l) => Math.abs(l - p[1]) < OPEN_SIDE_M); // into a tunnel
      const inHill = face > 0 && !through && Math.abs(p[1]) < BESIDE_M && p[2] > 0.5 && p[2] < Math.min(OVER_M, (hill[Math.round(p[1]) + BESIDE_M] ?? -9) - 0.3);
      if (inHill && far > face + THICK_M && !(t && t.tunnel)) { note(k, 'gap', p, (face / size) ** 2); paint(k, [255, 60, 220]); }
      else if (t && t.ground && below(t, eye) && far < 60) { note(k, 'underside', d.map((v, n) => eye[n] + v * far), (far / size) ** 2); paint(k, [230, 30, 20]); }
      else if (!t && d[2] < 0) {
        const down = (-1.5 - eye[2]) / d[2];
        const q = d.map((v, n) => eye[n] + v * down);
        if (Math.hypot(q[0], q[1]) < 30) { note(k, 'hole', q, (down / size) ** 2); paint(k, [250, 230, 20]); }
      }
    }
    save(name, seen);
    // A slit thinner than 3 pixels (8 to 25 cm from these eyes) is a seam, however long: only pixels in a patch of
    // at least 3 by 3 of one kind count (hairlines along San Bruno's slabs, projected onto the mouth, read as m2)
    const nine = (k) => [-1, 0, 1].flatMap((b) => [-1, 0, 1].map((a) => [k % WIDE + a, Math.floor(k / WIDE) + b]))
      .filter(([i, j]) => i >= 0 && i < WIDE && j >= 0 && j < HIGH).map(([i, j]) => j * WIDE + i);
    const core = mark.map((m, k) => m && nine(k).length === 9 && nine(k).every((n) => mark[n] === m));
    mark.forEach((m, k) => {
      if (!m || !nine(k).some((n) => core[n] && mark[n] === m)) return;
      const s = (sum[KINDS[m - 1]] ??= { m2: 0, at: [0, 0, 0] }), area = spot[k * 4 + 3];
      s.m2 += area;
      for (let n = 0; n < 3; n++) s.at[n] += spot[k * 4 + n] * area;
    });
    for (const [kind, s] of Object.entries(sum)) {
      if (s.m2 > LEAST_M2 && s.m2 > (found[kind]?.m2 ?? 0)) found[kind] = { m2: s.m2, at: s.at.map((v) => v / s.m2), from: name };
    }
  }
  return found;
}

/** Every mouth between two places on the line, with what is open round it. */
export function checkMouths(from = -Infinity, to = Infinity, assets = new URL('../../assets/', import.meta.url), pictures = null) {
  const readJson = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, assets)));
  if (pictures) mkdirSync(pictures, { recursive: true });
  const save = (m) => pictures && ((name, seen) => writeFileSync(`${pictures}/${m.name}_${Math.round(m.s)}_${name}.ppm`, Buffer.concat([Buffer.from(`P6 ${WIDE} ${HIGH} 255\n`), seen])));
  const files = ['centerline_red.json', 'centerline_red_other.json', 'centerline_red_millbrae.json'];
  const all = files.flatMap((f) => mouths(readJson(f), f.replace(/centerline_|\.json/g, ''))).filter((m) => m.s >= from && m.s <= to);
  const tris = all.map(() => []);
  const red = LINES.find((l) => l.route === 'red').route;
  for (const entry of readJson('models.json').models.filter((m) => !m.route || m.route === red)) {
    const reach = (m) => entry.s0 == null || (m.s > entry.s0 - 600 && m.s < entry.s1 + 600);
    if (!all.some(reach)) continue;
    const glb = readGlb(new URL(entry.url, assets));
    const both = new Map((glb.json.materials ?? []).map((m) => [m.name, !!m.doubleSided]));
    eachTriangle(glb, (a, b, c, mesh) => {
      all.forEach((m, k) => {
        if (Math.abs(a[0] - m.rail[0]) > 4 * NEAR_M || Math.abs(a[2] - m.rail[2]) > 4 * NEAR_M) return;
        const p = [a, b, c].map((q) => local(m, q));
        if (p.every((q) => q[0] > NEAR_M) || p.every((q) => q[0] < -NEAR_M) || p.every((q) => q[1] > NEAR_M) || p.every((q) => q[1] < -NEAR_M) || LEAVES.test(mesh)) return;
        tris[k].push({ p, both: both.get(mesh.slice(mesh.indexOf(':') + 1)) ?? true, rail: /steel_running/.test(mesh), ground: GROUND.test(entry.url) && /ground/i.test(mesh + entry.url) && !/wall|face|headwall/i.test(mesh), tunnel: entry.kind === 'tunnel' || entry.kind === 'station' || entry.kind === 'track' });
      });
    }, { instanced: true });
  }
  return all.map((m, k) => ({ ...m, found: look(tris[k], save(m) || undefined) }));
}

export const describe = (m) => Object.entries(m.found).map(([kind, f]) => `${m.name} s ${m.s.toFixed(0)} ${kind} ${f.m2.toFixed(1)} m2, about ${f.at[0].toFixed(0)} m in, ${f.at[1].toFixed(0)} m left, ${f.at[2].toFixed(0)} m up, from the ${f.from}`).join('\n');

/** A hill with a closed face passes; the same with the face cut short, or a hole in the ground, does not. */
export function selfCheck() {
  const quad = (a, b, c, d, more) => [{ p: [a, b, c], both: true, ...more }, { p: [a, c, d], both: true, ...more }];
  const ground = { ground: true };
  const flat = (x0, x1, y0, y1, z) => quad([x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z], ground);
  const face = (y0, y1, z0, z1) => quad([0, y0, z0], [0, y1, z0], [0, y1, z1], [0, y0, z1], {});
  const inside = quad([9, -5, 0], [9, 5, 0], [9, 5, 8], [9, -5, 8], { tunnel: true }); // the bore: its far end, its floor and its two walls
  inside.push(...quad([0, -3, 0.1], [9, -3, 0.1], [9, 3, 0.1], [0, 3, 0.1], { tunnel: true }));
  for (const y of [-3, 3]) inside.push(...quad([0, y, 0], [9, y, 0], [9, y, 5], [0, y, 5], { tunnel: true }));
  inside.push(...quad([-40, 0.8, 0.1], [40, 0.8, 0.1], [40, 0.9, 0.1], [-40, 0.9, 0.1], { tunnel: true, rail: true }));
  const hill = [...flat(0, 80, -80, 80, 8), ...flat(-80, 0, -80, 80, 0), ...flat(0, 80, -80, 80, 0), ...inside];
  const whole = [...hill, ...face(-80, -3, 0, 8), ...face(3, 80, 0, 8), ...face(-3, 3, 5, 8)];
  assert.ok(LEAVES.test('far_trees_inner') && !LEAVES.test('stn_cast_concrete_street'), 'trees are see-through, a street deck is not');
  assert.deepEqual(look(whole), {}, 'a closed mouth passes');
  const bore = inside.slice(2, 8); // its floor and walls: no far end, no rails in front of the mouth (Balboa's north end)
  assert.deepEqual(look([...flat(0, 80, -80, 80, 8), ...flat(-80, 0, -80, 80, 0), ...flat(0, 80, -80, 80, 0), ...bore, ...face(-80, -3, 0, 8), ...face(3, 80, 0, 8), ...face(-3, 3, OPEN_TOP_M, 8)]), {}, 'a long bore with no rails before it is still the track\'s own opening');
  assert.ok(below({ p: [[0, 0, 1], [1, 0, 1], [0, 1, 1]] }, [0, 0, 0]) && !below({ p: [[0, 0, 1], [1, 0, 1], [0, 1, 1]] }, [0, 0, 2]), 'level ground is seen from below only by an eye under it');
  assert.ok(!below({ p: [[0, 0, 0], [0, 1, 0], [0, 0, 1]] }, [-5, 0, 0.5]), 'a kerb\'s side seen from behind is no underside');
  assert.deepEqual(look([...hill, ...face(-80, -3, 0, 8), ...face(3.15, 80, 0, 8), ...face(-3, 3, 5, 8)]), {}, 'a 15 cm slit the height of the face is a seam');
  const open = look([...hill, ...face(-80, -3, 0, 8), ...face(5, 80, 0, 8), ...face(-3, 3, 5, 8)]);
  assert.ok(open.gap && open.gap.at[1] > 2.5 && open.gap.at[1] < 5.5, 'two metres without a wall on the left are a gap');
  const holed = look([...flat(0, 80, -80, 80, 8), ...face(-80, -3, 0, 8), ...face(3, 80, 0, 8), ...face(-3, 3, 5, 8), ...inside, ...flat(-80, 0, -80, -6, 0), ...flat(-80, 0, -4, 80, 0)]);
  assert.ok(holed.hole && Math.abs(holed.hole.at[1] + 5) < 3, 'a slot in the ground is a hole');
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  selfCheck();
  if (process.argv[2] === '--check') console.log('checks pass');
  else {
    const [from, to, folder, pictures] = process.argv.slice(2);
    const found = checkMouths(from == null ? -Infinity : Number(from), to == null ? Infinity : Number(to), folder ? pathToFileURL(`${folder.replace(/\/$/, '')}/`) : undefined, pictures);
    const bad = found.filter((m) => Object.keys(m.found).length);
    for (const m of bad) console.log(describe(m));
    console.log(`${found.length} mouths, ${bad.length} of them open somewhere`);
    process.exitCode = bad.length ? 1 : 0;
  }
}
