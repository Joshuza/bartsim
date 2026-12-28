// Daylight must not show through the slits between two pieces of a tunnel's lining. North of Millbrae the right wall steps
// in 3 cm at s -18245, and the sky stood in the step as a bright white line. blender/close_wall_joints.py closes the joints listed in
// data/tunnel_kit/wall_joints.json; a tunnel that is built anew loses its lips, and fails here until that has been run on it again.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { eachTriangle, readGlb } from '../scripts/clearance.mjs';

const TUNNELS = new URL('../../assets/sf/tunnels/', import.meta.url);
const JOINTS = JSON.parse(readFileSync(new URL('../../data/tunnel_kit/wall_joints.json', import.meta.url)));
const LINING = /tunnel_(berkeley|box|concrete|peninsula|steel_v|portal|headwall|seam)/;
const STEP = { file: 'tunnel_millbrae_s-18500_s-17000.glb', s: -18245 };
const EYE = { right: 0.95, up: 2.24 };

const minus = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** Whether a sight line meets the front of one of these triangles. */
export function meets(eye, way, triangles) {
  return triangles.some(([a, b, c]) => {
    const [e1, e2] = [minus(b, a), minus(c, a)];
    const p = cross(way, e2);
    const det = dot(e1, p);
    if (det < 1e-12) return false; // seen from behind, where nothing is drawn
    const t = minus(eye, a);
    const [u, q] = [dot(t, p) / det, cross(t, e1)];
    const v = dot(way, q) / det;
    return u >= 0 && v >= 0 && u + v <= 1 && dot(e2, q) / det > 0;
  });
}

test('a triangle is met from its front only', () => {
  const wall = [[[0, 0, 0], [1, 0, 0], [0, 1, 0]]];
  assert.ok(meets([0.2, 0.2, 5], [0, 0, -1], wall));
  assert.ok(!meets([0.2, 0.2, -5], [0, 0, 1], wall));
  assert.ok(!meets([2, 2, 5], [0, 0, -1], wall));
});

test('no daylight in the wall step north of Millbrae', () => {
  const joint = JOINTS.filter((j) => j.files.includes(STEP.file)).sort((a, b) => Math.abs(a.s - STEP.s) - Math.abs(b.s - STEP.s))[0];
  const [at, ahead] = [joint.at, joint.ahead];
  const right = [-ahead[2], 0, ahead[0]];
  const point = (s, r, u) => at.map((v, k) => v + ahead[k] * s + right[k] * r + (k === 1 ? u : 0));
  const wall = [];
  eachTriangle(readGlb(new URL(STEP.file, TUNNELS)), (a, b, c, name) => {
    if (LINING.test(name) && [a, b, c].some((p) => Math.hypot(...minus(p, at)) < 25)) wall.push([a, b, c]);
  });
  const open = [];
  for (const back of [10, 15, 20]) for (const up of [0.5, 1.5, 2.5, 3.5]) for (let mm = 2205; mm <= 2265; mm += 2) {
    const eye = point(-back, EYE.right, EYE.up);
    if (!meets(eye, minus(point(0, mm / 1000, up), eye), wall)) open.push(`${back} m before it, ${mm} mm right, ${up} m up`);
  }
  assert.deepEqual(open, []);
});

test('every listed joint has its lips', () => {
  const bare = [...new Set(JOINTS.flatMap((j) => j.files))].filter((file) => !readGlb(new URL(file, TUNNELS)).json.meshes.some((m) => m.primitives.some((p) => p.extras?.lips)));
  assert.deepEqual(bare, [], 'run blender/close_wall_joints.py on these');
});

// pipeline/tunnel_plates.py: from the driver's eye to the middle of each hole
const HOLES = {
  'behind the wall at the end of 16th St': [[1359.519, 0.945, -3280.149], [1363.316, 0.221, -3272.416]],
  'in the floor south of San Bruno': [[1734.317, 5.103, 11155.598], [1732.635, 2.390, 11147.572]],
  'round the bore of steel after Glen Park': [[1009.829, 25.044, -338.153], [1006.476, 23.566, -337.034]],
  'round the same bore, the other track': [[1004.166, 25.042, -342.796], [1002.941, 27.040, -339.937]],
};

test('the plates close the larger holes', () => {
  const plates = [];
  eachTriangle(readGlb(new URL('tunnel_seams.glb', TUNNELS)), (a, b, c) => plates.push([a, b, c], [a, c, b])); // drawn from both sides
  for (const [where, [eye, aim]] of Object.entries(HOLES)) assert.ok(meets(eye, minus(aim, eye), plates), `open ${where}`);
});
