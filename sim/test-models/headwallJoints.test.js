// Every station whose bore is pinned to the tunnel kit (blender/tunnel_common.py RINGS_TO_HEADWALL and RINGS_FROM_HEADWALL:
// the kit's ring lining runs up to that s and stops) must end its trackside walls there, within 1 m. Walls that
// run on into the kit's bore are cut by the rings into dark teeth. A station that was not rebuilt after its joint moved fails here.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { readGlb, trackFrame, triangles } from '../scripts/clearance.mjs';
import { createTrack, loadChained } from '../src/track.js';

const ASSETS = new URL('../../assets/', import.meta.url);
const KIT = new URL('../../blender/tunnel_common.py', import.meta.url);
const SLACK_M = 1; // the walls may run this far past the joint (a headwall is 0.4 m thick; the kit's last ring sits on its face)
const SIDE_M = [1.6, 3.0]; // a trackside wall stands this far off its track: past a car's side, inside the bore's skin
const UP_M = [0.3, 3.0]; // and this high over the rail: under the bore's crown, where a pipe or cable may run on
const readSf = (name) => JSON.parse(readFileSync(new URL(`sf/${name}`, ASSETS)));

/** The pinned joints, { name, s, way }: way -1 where the kit's bore lies south of the station, +1 where it lies north. */
export function pinnedJoints(text) {
  return [['RINGS_TO_HEADWALL', -1], ['RINGS_FROM_HEADWALL', 1]].flatMap(([table, way]) => {
    const body = text.match(new RegExp(`${table} = \\{([^}]*)\\}`))?.[1] ?? '';
    return [...body.matchAll(/"([^"]+)": ([\d.]+)/g)].map(([, name, s]) => ({ name, s: Number(s), way }));
  });
}

/** How far the trackside walls among some triangles ([s, l, h] corners, unit normal n) reach past a joint into the bore,
 * beside a track at l = track (0 for the one the frame follows). -Infinity when none stand within 40 m. */
export function wallReach(tris, { s, way, track = 0 }) {
  let reach = -Infinity;
  for (const t of tris) {
    if (Math.abs(t.n[1]) < 0.9) continue; // upright, facing across the track
    const [l, h] = [t.corners.reduce((x, c) => x + c[1], 0) / 3 - track, t.corners.reduce((x, c) => x + c[2], 0) / 3];
    if (Math.abs(l) < SIDE_M[0] || Math.abs(l) > SIDE_M[1] || h < UP_M[0] || h > UP_M[1]) continue;
    for (const c of t.corners) if (Math.abs(c[0] - s) < 40) reach = Math.max(reach, way * (c[0] - s));
  }
  return reach;
}

/** How far a point lies along the track's direction from a, the direction being a to b, in plan (x, z). */
const along = (p, a, b) => ((p[0] - a[0]) * (b[0] - a[0]) + (p[2] - a[2]) * (b[2] - a[2])) / Math.hypot(b[0] - a[0], b[2] - a[2]);

/** Where another track crosses the plane square to a track at a (heading to b), as that track's own s; null if not within 40 m. */
export function crossing(track, a, b) {
  let best = null;
  for (let q = track.start; q < track.length; q += 0.25) {
    const p = track.at(q);
    if (Math.hypot(p[0] - a[0], p[2] - a[2]) > 40) continue;
    const d = Math.abs(along(p, a, b));
    if (!best || d < best.d) best = { q, d };
  }
  return best && best.d < 0.25 ? best.q : null;
}

function inFrame(tris, frame) {
  const out = [];
  for (const [a, b, c] of tris) {
    const q = [a, b, c].map(frame);
    if (q.some((p) => !p || p.d > 30 * 30)) continue;
    const corners = q.map((p) => [p.s, p.l, p.h]);
    const [u, v] = [corners[1].map((x, k) => x - corners[0][k]), corners[2].map((x, k) => x - corners[0][k])];
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    const len = Math.hypot(...n);
    if (len > 1e-9) out.push({ corners, n: n.map((x) => x / len) });
  }
  return out;
}

test('every station pinned to the tunnel kit ends its trackside walls at the joint, on both tracks',
  { skip: !existsSync(KIT) && 'no tunnel kit source', timeout: 300_000 }, async () => {
    const load = async (file) => createTrack(await loadChained(`/${file}`, async (url) => readSf(url.slice(1))));
    const [north, other] = [await load('centerline_red_millbrae.json'), await load('centerline_red_other.json')];
    const models = readSf('models.json').models.filter((m) => m.kind === 'station');
    const trial = Object.fromEntries((process.env.PLATFORM_ENDS_TRIAL ?? '').split(',').filter(Boolean).map((x) => x.split('=')));
    const joints = pinnedJoints(readFileSync(KIT, 'utf8'));
    assert.ok(joints.length >= 9, `only ${joints.length} pinned joints read from tunnel_common.py`);
    const bad = [];
    for (const { name, s, way } of joints) {
      const st = north.stations.find((x) => x.name.startsWith(name));
      const entry = st && models.find((m) => m.s0 <= st.s_platform_start + 1 && m.s1 >= st.s_platform_end - 1);
      assert.ok(entry, `no station model for ${name}`);
      const file = trial[entry.url.split('/').pop()] ?? new URL(entry.url, ASSETS);
      const all = triangles(readGlb(file));
      const frame = trackFrame(north, s - 50, s + 50);
      // the southbound side in its own frame: its walls stand 12 to 17 m off the northbound track, too far for that frame's
      // nearby segments. Its s runs the other way, from Richmond.
      const q0 = crossing(other, north.at(s), north.at(s + 1));
      const sides = [['northbound', inFrame(all, frame), s, way]];
      if (q0 != null) {
        const turn = Math.sign(along(other.at(q0 + 1), north.at(s), north.at(s + 1)) - along(other.at(q0), north.at(s), north.at(s + 1)));
        sides.push(['southbound', inFrame(all, trackFrame(other, q0 - 50, q0 + 50)), q0, way * turn]);
      }
      for (const [label, tris, at, toward] of sides) {
        const reach = wallReach(tris, { s: at, way: toward });
        if (reach > SLACK_M) bad.push(`${entry.name} ${way < 0 ? 'south' : 'north'} end, ${label}: walls run ${reach.toFixed(2)} m past the joint at s ${s}`);
      }
    }
    assert.deepEqual(bad, [], 'rebuild these stations, or cut their walls back to the joint');
  });

test('wallReach counts trackside walls past the joint and nothing else, and crossing finds the other track', () => {
  const wall = (s0, s1, l) => ({ corners: [[s0, l, 0.5], [s1, l, 0.5], [s1, l, 2.5]], n: [0, Math.sign(l), 0] });
  const pipe = { corners: [[9530, 0.8, 4], [9545, 0.8, 4], [9545, 1.2, 4]], n: [0, 0, -1] };
  const across = { corners: [[9534, -2, 1], [9534, 2, 1], [9534, 2, 3]], n: [1, 0, 0] };
  // Montgomery before the fix: the box's wall from 9534.83, the joint at 9542.39 with the bore to the south
  assert.equal(wallReach([wall(9534.83, 9570, -1.85)], { s: 9542.39, way: -1 }).toFixed(2), '7.56');
  assert.ok(wallReach([wall(9542.39, 9570, -1.85)], { s: 9542.39, way: -1 }) <= 0);
  assert.equal(wallReach([pipe, across], { s: 9542.39, way: -1 }), -Infinity, 'a crown pipe and a headwall are no trackside wall');
  assert.equal(wallReach([wall(9534.83, 9570, 15.3 - 1.85)], { s: 9542.39, way: -1, track: 15.3 }).toFixed(2), '7.56');
  // a southbound track 15 m to the side, its own s running the other way from 1000: it crosses the square at s 100 at its s 900
  const southbound = { start: 0, length: 1000, at: (q) => [1000 - q, 0, -15] };
  assert.equal(crossing(southbound, [100, 0, 0], [101, 0, 0]), 900);
  assert.deepEqual(pinnedJoints('RINGS_TO_HEADWALL = {"A": 1.5, "B C": 20.0}\nRINGS_FROM_HEADWALL = {"D": 3.25}'),
    [{ name: 'A', s: 1.5, way: -1 }, { name: 'B C', s: 20, way: -1 }, { name: 'D', s: 3.25, way: 1 }]);
});
