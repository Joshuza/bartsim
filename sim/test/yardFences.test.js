import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// The back-yard fences, what stands in the yards and the streets' wooden poles (pipeline/yard_fences.py): none may stand where a train runs,
// and no wire may cross the track.
const root = new URL('../../', import.meta.url);
const LEAST_M = 4.9;
const read = (path) => JSON.parse(readFileSync(new URL(path, root)));

for (const stretch of ['red_north', 'red_south', 'west_oakland']) {
  const file = `data/open_air/${stretch}/yard_fences.json`;
  test(`yard fences of ${stretch} keep clear of the track`, { skip: !existsSync(new URL(file, root)) && 'no plan data here' }, () => {
    const cells = new Map(); // the track's points by 10 m square
    for (const line of ['red', 'red_other', 'red_millbrae']) {
      for (const [, x, y] of read(`assets/sf/centerline_${line}.json`).points) {
        const key = `${Math.floor(x / 10)},${Math.floor(y / 10)}`;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push([x, y]);
      }
    }
    const nearest = (x, y) => {
      let least = Infinity;
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const [a, b] of cells.get(`${Math.floor(x / 10) + i},${Math.floor(y / 10) + j}`) ?? []) least = Math.min(least, Math.hypot(a - x, b - y));
      return least;
    };
    const fences = Object.values(read(file)).flat();
    assert.ok(fences.length > 10);
    for (const { p, q } of fences) {
      const n = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]));
      assert.ok(n >= 2 && n < 200, `a run of ${n} m at ${p}`);
      for (let k = 0; k <= n; k++) {
        const at = [0, 1].map((c) => p[c] + ((q[c] - p[c]) * k) / n);
        assert.ok(nearest(...at) >= LEAST_M, `${nearest(...at).toFixed(1)} m from the track at ${at}`);
      }
    }
    const things = Object.values(read(file.replace('fences', 'things'))).flat();
    assert.ok(things.length > 100);
    for (const thing of things) {
      const { a, b } = thing;
      const spots = a ? Array.from({ length: 41 }, (_, k) => [a.x + ((b.x - a.x) * k) / 40, a.y + ((b.y - a.y) * k) / 40]) : thing.tris ? thing.tris.flat() : [[thing.x, thing.y]];
      const reach = thing.radius ?? Math.hypot(thing.w ?? 0, thing.d ?? 0) / 2;
      for (const at of spots) assert.ok(nearest(...at) - reach >= LEAST_M, `a ${thing.k} ${(nearest(...at) - reach).toFixed(1)} m from the track at ${at}`);
    }
  });
}

// Nor along the front of a big building that has its own model: Daly City's cinema had a garden fence before its shops.
test('no yard fence runs along a big landmark', { skip: !existsSync(new URL('data/open_air/red_north/yard_fences.json', root)) && 'no plan data here' }, () => {
  const area = (ring) => Math.abs(ring.reduce((sum, [x, y], k) => sum + x * ring[(k + 1) % ring.length][1] - ring[(k + 1) % ring.length][0] * y, 0)) / 2;
  const rings = read('assets/landmarks/landmarks.json').landmarks.flatMap((mark) => mark.hide).filter((ring) => ring.length > 3 && area(ring) > 1000);
  assert.ok(rings.length > 20);
  const apart = ([x, y], [ax, ay], [bx, by]) => {
    const along = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2 || 1)));
    return Math.hypot(ax + along * (bx - ax) - x, ay + along * (by - ay) - y);
  };
  for (const stretch of ['red_north', 'red_south', 'west_oakland']) {
    for (const { p, q } of Object.values(read(`data/open_air/${stretch}/yard_fences.json`)).flat()) {
      const middle = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
      for (const ring of rings) ring.forEach((a, k) => assert.ok(apart(middle, a, ring[(k + 1) % ring.length]) > 1, `a fence at ${middle} along a landmark`));
    }
  }
});

// Nor may a shed or a wood pile stand inside a hedge of the verge (pipeline/verge_growth.py): its sides flickered in the leaves.
test('nothing in the yards stands inside a hedge', { skip: !existsSync(new URL('data/open_air/red_north/yard_things.json', root)) && 'no plan data here' }, () => {
  for (const [s0, things] of Object.entries(read('data/open_air/red_north/yard_things.json'))) {
    const hedges = read(`data/open_air/ground/near_s${s0}_growth.json`).shrubs.filter((shrub) => shrub.species === 'hedge');
    for (const thing of things) if ('x' in thing) for (const hedge of hedges) assert.ok(Math.hypot(thing.x - hedge.x, thing.y - hedge.y) > 0.75 * hedge.radius, `a ${thing.k} at ${thing.x}, ${thing.y} in a hedge`);
  }
});

// Neither may one stand on a street or off the ground, measured on the ground models the game loads.
const python = fileURLToPath(new URL('tools/lidar/.venv/bin/python', root));
const here = existsSync(python) && existsSync(new URL('data/open_air/red_north/yard_fences.json', root));
test('yard fences, yard things and poles stand off the streets and on the ground', { skip: !here && 'no plan data or no tools/lidar/.venv here' }, () => {
  const ran = spawnSync(python, [fileURLToPath(new URL('pipeline/yard_check.py', root))], { encoding: 'utf8' });
  assert.equal(ran.status, 0, `${ran.stdout}${ran.stderr}`);
});
