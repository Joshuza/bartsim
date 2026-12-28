// A plate on a tunnel wall must touch that wall. When the tunnels between North Berkeley and Downtown Berkeley became one hall
// without a middle wall, two milepost plates and two signs stayed where that wall had been, up to 7 m off the real one.
// Run pipeline/place_mileposts.py and blender/build_operator_signs.py again after a tunnel's walls have moved.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { eachTriangle, readGlb } from '../scripts/clearance.mjs';

const SF = new URL('../../assets/sf/', import.meta.url);
const CELL_M = 4;
const SHORT_M = 0.06; // how far the reach starts inside the wall that was measured, and how far past it still counts
const SIGN_REACH_M = 0.45; // from a sign's middle: half its width, its few centimetres off the wall and the depth of a steel lining
const json = (name) => JSON.parse(readFileSync(new URL(name, SF)));
const cell = (x, z) => `${Math.floor(x / CELL_M)},${Math.floor(z / CELL_M)}`;

/** The reaches to test, in the models' axes (east, up, south): from just before the wall to just past it. */
function reaches() {
  const out = [];
  const add = (what, at, ahead, left0, left1, up) => {
    const point = (l) => [at[0] - ahead[1] * l, at[2] + up, -(at[1] + ahead[0] * l)];
    out.push({ what, from: point(left0), to: point(left1) });
  };
  for (const p of json('mileposts.json').plates) {
    if (p.open) continue;
    const [name, wall] = [`plate ${p.rows.join(' ')} at ${p.s} (${p.track})`, p.brackets[1]];
    add(name, p.at, p.ahead, p.side * (wall - SHORT_M), p.side * (wall + SHORT_M), p.up - 0.15);
  }
  for (const p of json('operator_signs.json')) {
    if (!p.roofed || p.post) continue;
    const side = Math.sign(p.left);
    add(`sign ${p.text.join(' ')} at ${p.s} (${p.track})`, p.at, p.ahead, p.left, p.left + side * SIGN_REACH_M, p.up);
  }
  return out;
}

const minus = (a, b) => a.map((v, k) => v - b[k]);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** Whether the line from one point to another goes through the triangle, from either side. */
export function through(from, to, a, b, c) {
  const [way, e1, e2, t] = [minus(to, from), minus(b, a), minus(c, a), minus(from, a)];
  const p = cross(way, e2);
  const det = dot(e1, p);
  if (Math.abs(det) < 1e-12) return false;
  const [u, q] = [dot(t, p) / det, cross(t, e1)];
  const [v, far] = [dot(way, q) / det, dot(e2, q) / det];
  return u >= 0 && v >= 0 && u + v <= 1 && far >= 0 && far <= 1;
}

test('a wall is met only within reach', () => {
  const wall = [[1, -1, -1], [1, 2, -1], [1, -1, 2]];
  assert.ok(through([0, 0, 0], [1.1, 0, 0], ...wall));
  assert.ok(!through([0, 0, 0], [0.9, 0, 0], ...wall));
});

test('every plate and sign in the tunnels hangs on a wall', () => {
  const waiting = new Map();
  const all = reaches();
  for (const reach of all) {
    for (const key of new Set([cell(reach.from[0], reach.from[2]), cell(reach.to[0], reach.to[2])])) waiting.set(key, [...(waiting.get(key) ?? []), reach]);
  }
  for (const entry of readdirSync(new URL('models.d/', SF)).filter((f) => f.endsWith('.json'))) {
    const { url, kind } = json(`models.d/${entry}`);
    if (!['tunnel', 'station'].includes(kind) || /mileposts|operator_signs|seams|blue_lights/.test(url)) continue;
    eachTriangle(readGlb(new URL(url.replace(/^sf\//, ''), SF)), (a, b, c) => {
      const [x0, x1, z0, z1] = [Math.min(a[0], b[0], c[0]), Math.max(a[0], b[0], c[0]), Math.min(a[2], b[2], c[2]), Math.max(a[2], b[2], c[2])];
      for (let x = Math.floor(x0 / CELL_M); x <= Math.floor(x1 / CELL_M); x++) for (let z = Math.floor(z0 / CELL_M); z <= Math.floor(z1 / CELL_M); z++) {
        for (const reach of waiting.get(`${x},${z}`) ?? []) reach.met ||= through(reach.from, reach.to, a, b, c);
      }
    });
  }
  assert.ok(all.length > 1800, `only ${all.length} plates and signs`);
  assert.deepEqual(all.filter((r) => !r.met).map((r) => r.what), []);
});
