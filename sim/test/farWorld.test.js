// The far world in bins of 3 km of track: what the start waits for, what is there when the train comes, and what is let go.
import { test } from 'node:test';
import assert from 'node:assert/strict';
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
globalThis.window ??= { location: { search: '' } };
const THREE = await import('three');
const { FAR_WORLD_M } = await import('../src/config.js');
const { createModels } = await import('../src/models.js');
const { inFirstView, tripModels } = await import('../src/tripStart.js');
const flush = async () => { for (let k = 0; k < 4; k += 1) await new Promise((resolve) => setImmediate(resolve)); };

const BIN_M = 3000;
const BINS = Array.from({ length: 12 }, (_, k) => k * BIN_M);
const SIZE_MB = { ground: 0.6, inner: 2.8, outer: 2.5 }; // packed: the biggest bins of the plan
const world = BINS.flatMap((s0) => ['ground', 'inner', 'outer'].map((part) => ({ url: `${part}_${s0}.glb`, kind: 'terrain', part, s0, s1: s0 + BIN_M })));
const urls = (list) => list.map((m) => m.url).sort();
const track = { start: 0, length: 36000, modelS: (s) => s, stations: [{ s_platform_start: 300, s_platform_end: 500 }, { s_platform_start: 35000, s_platform_end: 35200 }] };
const open = [[0, 36000]];

test('the start waits for the near half of the bins in view, and for the bare ground farther out', () => {
  const trip = tripModels(world, track, 'red');
  assert.equal(trip.length, world.length);
  assert.deepEqual(urls(trip.filter((m) => inFirstView(m, track, 13000))), ['ground_12000.glb', 'ground_15000.glb', 'ground_9000.glb', 'inner_12000.glb']);
  assert.deepEqual(urls(trip.filter((m) => inFirstView(m, track, 14800))).filter((u) => u.startsWith('inner')), ['inner_12000.glb', 'inner_15000.glb']);
});

test('a trip takes along the bins one sees past its last station, and none farther off', () => {
  const short = { ...track, length: 12000, stations: [track.stations[0], { s_platform_start: 11000, s_platform_end: 11200 }] };
  const trip = urls(tripModels(world, short, 'red'));
  assert.ok(trip.includes('ground_18000.glb') && trip.includes('inner_18000.glb') && trip.includes('outer_15000.glb'));
  assert.ok(!trip.includes('ground_21000.glb') && !trip.includes('outer_18000.glb'));
});

/** A run at a steady speed over a line of so many megabits a second, a step a second; look(s, files in the scene) after each. */
async function drive({ from, to, mps = 35.8, mbits = 8, look }) {
  const scene = new THREE.Scene();
  const coming = [];
  const load = (path) => new Promise((resolve) => coming.push({ left: SIZE_MB[path.slice(1).split('_')[0]] * 8, resolve, root: Object.assign(new THREE.Group(), { name: path.slice(1) }) }));
  const models = createModels(scene, world, assert.fail, undefined, undefined, load);
  const dir = Math.sign(to - from);
  models.update(from, null, dir, true); // the loading screen
  let most = 0;
  for (const file of coming.splice(0)) file.resolve(file.root);
  await flush();
  for (let s = from; dir * (to - s) >= 0; s += dir * mps) {
    models.update(s, null, dir);
    most = Math.max(most, coming.length);
    let budget = mbits; // shared out in the order asked
    while (budget > 0 && coming.length) {
      const used = Math.min(budget, coming[0].left);
      coming[0].left -= used; budget -= used;
      if (coming[0].left <= 1e-9) { const { resolve, root } = coming.shift(); resolve(root); }
    }
    await flush();
    look?.(s, new Set(scene.children.map((o) => o.name)));
  }
  return { scene, models, most };
}

test('at the top speed over a slow line every bin is there before it is 5 km away, either way along the line', async () => {
  for (const [from, to] of [[1000, 35000], [35000, 1000]]) {
    const dir = Math.sign(to - from);
    const { most } = await drive({ from, to, look: (s, there) => {
      if (Math.abs(s - from) < 2500) return; // the first 70 s: the ground is there, the rest is still coming
      for (const { url, part, s0, s1 } of world) {
        const ahead = dir > 0 ? s0 - s : s - s1;
        const behind = dir > 0 ? s - s1 : s0 - s;
        const seen = part === 'outer' ? ahead < 3500 && behind < 3000 : ahead < 5000 && behind < 5000;
        if (seen) assert.ok(there.has(url), `${url} missing at s ${s.toFixed(0)}, dir ${dir}`);
      }
    } });
    assert.ok(most <= 2, `${most} files of the far world at once: they would hold up the track`);
  }
});

test('nearest first once the train is under way', async () => {
  const asked = [];
  const models = createModels(new THREE.Scene(), world, assert.fail, undefined, undefined, (path) => { asked.push(path.slice(1)); return Promise.resolve(Object.assign(new THREE.Group(), { name: path.slice(1) })); });
  models.update(13000, null, 1, true); await flush();
  const first = asked.length;
  for (let k = 0; k < 30; k += 1) { models.update(13000); await flush(); }
  const away = (url) => { const s0 = Number(url.match(/\d+/)[0]); return Math.max(0, s0 - 13000, 13000 - s0 - BIN_M); };
  const later = asked.slice(first);
  assert.equal(later[0], 'outer_12000.glb');
  assert.deepEqual(later.map(away), later.map(away).sort((a, b) => a - b));
  assert.equal(new Set(asked).size, asked.length);
});

test('bins behind are let go, with their shapes, and come back when the train does', async () => {
  let shapes = 0;
  const load = (path) => {
    const mesh = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3)), new THREE.MeshStandardMaterial());
    shapes += 1; mesh.geometry.addEventListener('dispose', () => { shapes -= 1; });
    return Promise.resolve(Object.assign(new THREE.Group().add(mesh), { name: path.slice(1) }));
  };
  const scene = new THREE.Scene();
  const models = createModels(scene, world, assert.fail, undefined, undefined, load);
  const settle = async (s) => { for (let k = 0; k < 40; k += 1) { models.update(s); await flush(); } return scene.children.map((o) => o.name).sort(); };
  const here = await settle(4500);
  assert.ok(here.includes('outer_3000.glb'));
  const away = await settle(30000);
  assert.ok(away.every((name) => Number(name.match(/\d+/)[0]) >= 21000), away.join(' '));
  assert.equal(shapes, away.length);
  assert.deepEqual(await settle(4500), here);
  assert.equal(shapes, here.length);
});

test('a file at the edge of its reach is not freed and fetched in turns', async () => {
  const asked = [];
  const models = createModels(new THREE.Scene(), world, assert.fail, undefined, undefined, (path) => { asked.push(path); return Promise.resolve(new THREE.Group()); });
  for (let k = 0; k < 60; k += 1) { models.update(14000 + (k % 2) * 900); await flush(); }
  assert.equal(new Set(asked).size, asked.length);
});

test('deep in a tunnel none of it is fetched for the start, nor drawn', async () => {
  const scene = new THREE.Scene(); const asked = [];
  const models = createModels(scene, world, assert.fail, undefined, undefined, (path) => { asked.push(path); return Promise.resolve(new THREE.Group()); });
  models.update(13000, null, 1, true, false, false); await flush();
  assert.equal(asked.length, 0);
  for (let k = 0; k < 10; k += 1) { models.update(13000, null, 1, false, false, true); await flush(); } // the mouth is near: fetched, not drawn yet
  models.update(13000, null, 1, false, false, true);
  assert.ok(asked.length > 4 && scene.children.every((o) => !o.visible));
  models.update(13000, null, 1, false, true, true);
  assert.ok(scene.children.every((o) => o.visible));
});

test('every part of the far world reaches farther under way than at the start', () => {
  for (const { first, ahead, behind } of Object.values(FAR_WORLD_M)) if (first) assert.ok(first.ahead <= ahead && first.behind <= behind);
});
