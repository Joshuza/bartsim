// Escalator steps that move, on a flight built as blender/station_fittings.py escalator() builds one: steps and
// their steel noses, the comb plate at the foot and the skirt beside them. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BufferAttribute, BufferGeometry, Group, Mesh, MeshBasicMaterial, Vector3 } from 'three';
import { MOVE_MPS, cornerAt, escalatorClock, escalatorWays, feetOnSteps, findFlights, joinTreads, moveEscalatorSteps } from '../src/escalatorSteps.js';

const STEP = 0.4;
const RISE = STEP * Math.tan(Math.PI / 6);
const LANE = [-0.5, 0.5];

/**
 * A flight of n steps climbing toward d in x from x = front, with these rises (the platform fit stretches some). trimmed: as
 * in the web copies, each tread's top stops where its nose covers it and is split in two across.
 */
function flight({ n = 20, d = 1, front = 3, rises = Array(n).fill(RISE), trimmed = false } = {}) {
  const heights = [0];
  for (const r of rises) heights.push(heights.at(-1) + r);
  const line = (u) => {
    const k = Math.min(Math.max(Math.floor(u / STEP), 0), n - 1);
    return heights[k] + ((heights[k + 1] - heights[k]) * (u - k * STEP)) / STEP;
  };
  const position = [];
  const quad = (a, b, c, e) => position.push(...a, ...b, ...c, ...a, ...c, ...e);
  const X = (u) => front + d * u;
  const box = (u0, u1, y0, y1, [z0, z1] = LANE, cut = false) => {
    if (cut) for (const [a, b] of [[z0, -0.2], [-0.2, z1]]) quad([X(u0 + 0.03), y1, a], [X(u1), y1, a], [X(u1), y1, b], [X(u0 + 0.03), y1, b]);
    else quad([X(u0), y1, z0], [X(u1), y1, z0], [X(u1), y1, z1], [X(u0), y1, z1]); // top
    quad([X(u0), y0, z0], [X(u0), y1, z0], [X(u0), y1, z1], [X(u0), y0, z1]); // front (riser)
    quad([X(u1), y0, z0], [X(u1), y1, z0], [X(u1), y1, z1], [X(u1), y0, z1]); // back
  };
  for (let k = 0; k < n; k += 1) {
    box(k * STEP, (k + 1) * STEP, heights[k] - 0.1, heights[k + 1], LANE, trimmed);
    box(k * STEP - 0.004, k * STEP + 0.03, heights[k + 1] - 0.03, heights[k + 1] + 0.004);
  }
  const steps = position.length / 9;
  box(-2.2, 0, -0.01, 0.012, [-0.6, 0.6]); // the comb plate
  for (let k = 0; k < n; k += 1) quad([X(k * STEP), line(k * STEP) - 0.75, LANE[0]], [X((k + 1) * STEP), line((k + 1) * STEP) - 0.75, LANE[0]], [X((k + 1) * STEP), line((k + 1) * STEP) + 0.22, LANE[0]], [X(k * STEP), line(k * STEP) + 0.22, LANE[0]]); // the skirt
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(position), 3));
  geometry.setAttribute('uv', new BufferAttribute(new Float32Array((position.length / 3) * 2).map((_, i) => i % 7), 2));
  return { geometry, heights, steps, all: position.length / 9 };
}

const degenerate = (p, t) => [0, 1, 2].every((k) => p.getX(3 * t + k) === p.getX(3 * t) && p.getY(3 * t + k) === p.getY(3 * t) && p.getZ(3 * t + k) === p.getZ(3 * t));

/**
 * The level tops of the moving treads, as [from, to] along the flight and height, without those of no length. pieces: the
 * noses' tops and the parts of a split tread as well, which a trimmed flight needs to be whole.
 */
function treadTops(moving, front, d, pieces = false) {
  const p = moving.geometry.attributes.position;
  const out = [];
  for (let t = 0; t < p.count / 3; t += 1) {
    const ys = [0, 1, 2].map((k) => p.getY(3 * t + k));
    const us = [0, 1, 2].map((k) => d * (p.getX(3 * t + k) - front));
    const zs = [0, 1, 2].map((k) => p.getZ(3 * t + k));
    if (Math.max(...ys) - Math.min(...ys) > 1e-6 || Math.max(...zs) - Math.min(...zs) < (pieces ? 0.25 : 0.9)) continue; // a riser, or of no width
    const top = ys[0];
    const long = Math.max(...us) - Math.min(...us);
    if (long < (pieces ? 1e-4 : 0.05)) continue; // a nose, or a tread of no length
    out.push([Math.min(...us), Math.max(...us), top]);
  }
  return out.sort((a, b) => a[0] - b[0] || a[2] - b[2]);
}

async function moved(options) {
  const made = flight(options);
  const piece = new Mesh(made.geometry, new MeshBasicMaterial());
  const root = new Group();
  root.add(piece);
  const count = await moveEscalatorSteps(root, 1e9);
  return { ...made, piece, count, moving: piece.children[0] };
}

test('a flight is found from its treads, either way it climbs, and a stair is not', () => {
  for (const [d, trimmed] of [[1, false], [-1, false], [1, true], [-1, true]]) {
    const { geometry } = flight({ n: 12, d, trimmed });
    const p = geometry.attributes.position;
    const pieces = [];
    for (let t = 0; t < p.count; t += 3) {
      const xs = [0, 1, 2].map((k) => p.getX(t + k));
      const ys = [0, 1, 2].map((k) => p.getY(t + k));
      const zs = [0, 1, 2].map((k) => p.getZ(t + k));
      if (Math.max(...ys) - Math.min(...ys) < 1e-6 && Math.max(...xs) - Math.min(...xs) < 0.42) pieces.push([Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs), ys[0]]);
    }
    const found = findFlights(joinTreads(pieces));
    assert.equal(found.length, 1, `d ${d}, trimmed ${trimmed}`);
    assert.equal(found[0].n, 12);
    assert.equal(found[0].d, d);
    assert.ok(Math.abs(found[0].front - 3) < 1e-6);
  }
  const stair = Array.from({ length: 12 }, (_, k) => [k * 0.28, k * 0.28 + STEP, -0.5, 0.5, k * 0.17]);
  assert.equal(findFlights(joinTreads(stair)).length, 0);
});

test('the standing steps leave the draw, and the comb plate and skirt stay', async () => {
  const { piece, steps, all, count, moving } = await moved({ n: 20 });
  assert.equal(count, 1);
  const p = piece.geometry.attributes.position;
  for (let t = 0; t < all; t += 1) assert.equal(degenerate(p, t), t < steps, `triangle ${t}`);
  assert.ok(moving?.isMesh, 'a moving copy is drawn');
  assert.equal(moving.material, piece.material, "in the piece's own material, so it is lit as it was");
});

test('at the start the moving steps stand where the standing ones stood', async () => {
  const { moving, heights } = await moved({ n: 20 });
  const tops = treadTops(moving, 3, 1);
  assert.equal(tops.length, 2 * 20); // two triangles a tread; the one step more is under the comb plate
  tops.forEach(([from, to, y], i) => {
    const k = Math.floor(i / 2);
    assert.ok(Math.abs(from - k * STEP) < 1e-4 && Math.abs(to - (k + 1) * STEP) < 1e-4 && Math.abs(y - heights[k + 1]) < 1e-4, `tread ${k}: ${from} ${to} ${y}`);
  });
});

test('as they move, the treads cover the whole flight with no gap and never stand over the top or under the foot', async () => {
  const stretched = [...Array(6).fill(RISE), ...Array(6).fill(0.25), ...Array(8).fill(RISE)];
  for (const rises of [undefined, stretched]) {
    for (const [d, trimmed] of [[1, false], [-1, false], [1, true], [-1, true]]) {
      const { moving, heights } = await moved({ n: 20, d, rises, trimmed });
      for (const phase of [0.13, 0.5, 0.87, 3.3, -0.4, -7.71]) {
        moving.userData.place(phase);
        let reach = 0;
        for (const [from, to, y] of treadTops(moving, 3, d, true)) {
          assert.ok(from <= reach + 1e-4, `gap at ${reach.toFixed(3)} m, phase ${phase}, d ${d}`);
          reach = Math.max(reach, to);
          assert.ok(y >= heights[0] - 1e-4 && y <= heights.at(-1) + 0.005, `a tread at ${y} m`); // a nose stands 4 mm proud
        }
        assert.ok(Math.abs(reach - 20 * STEP) < 1e-4, `the treads reach ${reach}, phase ${phase}, d ${d}`);
      }
    }
  }
});

test('a step that goes into the top comes back under the comb plate: one step on, all stand as they began', async () => {
  const { moving } = await moved({ n: 20 });
  moving.userData.place(0);
  const start = treadTops(moving, 3, 1);
  for (const phase of [1 - 1e-7, 1, 5, -3]) {
    moving.userData.place(phase);
    const now = treadTops(moving, 3, 1);
    assert.equal(now.length, start.length, `phase ${phase}`);
    now.forEach((t, i) => assert.ok(t.every((v, k) => Math.abs(v - start[i][k]) < 1e-4), `phase ${phase}: ${t} for ${start[i]}`));
  }
  assert.ok([...moving.geometry.attributes.position.array].every(Number.isFinite));
});

test('a corner moves on smoothly within a step of travel', () => {
  const heights = Array.from({ length: 21 }, (_, k) => k * RISE);
  for (const [du, dh, top] of [[0, 0, true], [STEP, 0, true], [0, -0.1, false], [-0.004, -0.03, true]]) {
    for (let slot = 0; slot <= 20; slot += 1) {
      let was = cornerAt(heights, slot, 0, du, dh, top);
      for (let phase = 0.001; phase < 1; phase += 0.001) {
        const now = cornerAt(heights, slot, phase, du, dh, top);
        assert.ok(Math.hypot(now[0] - was[0], now[1] - was[1]) < 0.01, `slot ${slot} at ${phase.toFixed(3)}`);
        was = now;
      }
    }
  }
});

// One standing on the steps rides on the tread drawn under them, the steps and the feet on one clock, and goes over from the
// floor's line at each comb plate without a jump. Before, they rose by the standing steps and bobbed 17 cm against their own.
test('a rider standing on the moving steps keeps their feet on the drawn tread over a whole ride, up and down', async () => {
  const FPS = 60;
  const stretched = [...Array(6).fill(RISE), ...Array(6).fill(0.25), ...Array(8).fill(RISE)];
  let front = 100; // away from the other tests' flights, which stay loaded
  for (const rises of [undefined, stretched]) {
    for (const [d, down] of [[1, false], [-1, false], [1, true]]) {
      front += 30;
      const { moving, heights } = await moved({ n: 20, d, rises, front });
      const length = 20 * STEP;
      const line = (u) => { const k = Math.min(Math.floor(u / STEP), 19); return heights[k] + ((heights[k + 1] - heights[k]) * (u - k * STEP)) / STEP; };
      escalatorWays.length = 0;
      if (down) escalatorWays.push({ at: new Vector3(front, heights[0], 0), down: true });
      const sign = down ? -1 : 1;
      const start = 1000 + Math.random() * 10; // somewhere in the steps' cycle
      let was = null;
      let checked = 0;
      for (let i = 0; ; i += 1) {
        const t = i / FPS;
        const u = down ? length - MOVE_MPS * t : MOVE_MPS * t;
        if (u < 0 || u > length) break;
        escalatorClock.s = start + t;
        const feet = feetOnSteps(new Vector3(front + d * u, 0, 0), line(u));
        assert.ok(feet, `on the steps at ${u.toFixed(2)} m`);
        moving.userData.place((sign * MOVE_MPS * escalatorClock.s) / STEP);
        const under = treadTops(moving, front, d).filter(([from, to]) => from <= u + 1e-6 && u < to);
        if (u > 0.6 && u < length - 0.6 && under.length) {
          const drawn = Math.max(...under.map(([, , y]) => y));
          assert.ok(Math.abs(feet.y - drawn) < 0.02, `d ${d}, ${down ? 'down' : 'up'}, ${u.toFixed(2)} m: feet at ${feet.y.toFixed(3)}, tread at ${drawn.toFixed(3)}`);
          checked += 1;
        }
        if (was !== null) assert.ok(Math.abs(feet.y - was) < 0.02, `a jump of ${(feet.y - was).toFixed(3)} m at ${u.toFixed(2)} m`);
        was = feet.y;
      }
      assert.ok(checked > 500, `${checked} frames on the treads`);
      moving.geometry.dispose(); // as models.js unloads a station: the flight is no longer looked up
      assert.equal(feetOnSteps(new Vector3(front + d * 4, 0, 0), line(4)), null);
    }
  }
  escalatorWays.length = 0;
  escalatorClock.s = null;
});

test('a piece that shares its index with the steps keeps its triangles', async () => {
  // The web copies store one index for meshes of the same shape: a poster at Embarcadero went when the steps were taken out.
  const { geometry } = flight();
  const count = geometry.attributes.position.count;
  geometry.setIndex(new BufferAttribute(new Uint16Array(count).map((_, i) => i), 1));
  const poster = new BufferGeometry();
  poster.setAttribute('position', new BufferAttribute(geometry.attributes.position.array.map((v, i) => (i % 3 === 0 ? v + 40 : v * 7)), 3));
  poster.setIndex(geometry.index);
  const before = [...poster.index.array];
  const root = new Group();
  root.add(new Mesh(geometry, new MeshBasicMaterial()), new Mesh(poster, new MeshBasicMaterial()));
  assert.equal(await moveEscalatorSteps(root), 1);
  assert.deepEqual([...poster.index.array], before);
  assert.notDeepEqual([...geometry.index.array], before);
});
