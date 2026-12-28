// A near piece and its plain stand-in: one of the two is drawn at every moment, never both and never neither.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { closeSync, openSync, readSync, readdirSync } from 'node:fs';
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
globalThis.window ??= { location: { search: '' } };
const THREE = await import('three');
const { createModels } = await import('../src/models.js');
const flush = () => new Promise((resolve) => setImmediate(resolve));
const piece = (name, extras) => Object.assign(new THREE.Object3D(), { name, userData: extras });
const group = (...children) => new THREE.Group().add(...children);

test('a stand-in is drawn exactly while its near piece is not, in every frame of a run there and back', async () => {
  const near = [0, 500, 1000, 1500, 2000, 2500, 3000, 3500, 4000].map((s0) => ({ url: `near_${s0}.glb`, kind: 'above_ground', s0, s1: s0 + 500 }));
  const track = { url: 'track.glb', kind: 'track', s0: 0, s1: 4500 };
  const trackPieces = Array.from({ length: 18 }, (_, k) => ({ s0: k * 250, s1: (k + 1) * 250 }));
  const strip = { url: 'strip.glb', kind: 'terrain', s0: -1e6, s1: 1e6 };
  const standIns = [...near.map(({ url, s0, s1 }) => ({ standsFor: url, s0, s1 })), ...trackPieces.map((p) => ({ standsFor: 'track.glb', ...p }))];
  const waiting = []; // near files come in whenever the test lets them
  const roots = new Map();
  const load = (path) => {
    const url = path.slice(1);
    if (url === strip.url) return Promise.resolve(roots.set(url, group(...standIns.map((e) => piece('strip', e)))).get(url));
    const make = () => (url === track.url ? group(...trackPieces.map((p) => piece('track', p))) : group(piece('near', { s0: near.find((n) => n.url === url).s0, s1: near.find((n) => n.url === url).s1 }), piece('near_trees', { s0: near.find((n) => n.url === url).s0, s1: near.find((n) => n.url === url).s1 })));
    return new Promise((resolve) => waiting.push(() => { roots.set(url, make()); resolve(roots.get(url)); }));
  };
  const scene = new THREE.Scene();
  const models = createModels(scene, [...near, track, strip], assert.fail, undefined, undefined, load);
  models.update(-3000); await flush(); // only the strip is in reach
  let [plain, real, changes] = [0, 0, 0]; const last = new Map();
  for (const dir of [1, -1]) {
    for (let k = 0; k <= 240; k += 1) {
      const s = dir > 0 ? -3000 + k * 50 : 9000 - k * 50;
      if (k % 7 === 0) { waiting.splice(0).forEach((go) => go()); await flush(); await flush(); }
      models.update(s, null, dir); models.showStandIns(100);
      for (const stand of roots.get(strip.url).children) {
        const root = roots.get(stand.userData.standsFor);
        const drawn = Boolean(root?.parent) && root.children.some((o) => o.name !== 'near_trees' && o.userData.s0 === stand.userData.s0 && o.visible);
        assert.equal(stand.visible, !drawn, `s ${s}, dir ${dir}, piece ${stand.userData.s0} of ${stand.userData.standsFor}`);
        drawn ? (real += 1) : (plain += 1);
        if (last.has(stand) && last.get(stand) !== drawn) changes += 1;
        last.set(stand, drawn);
      }
    }
  }
  assert.ok(real > 500 && plain > 500 && changes >= 4 * standIns.length - 8, `${real} near, ${plain} plain, ${changes} changes`);
});

test('from the cab and the low views no stand-in is drawn, and between 12 and 15 m it stays as it was', async () => {
  const strip = { url: 'strip.glb', kind: 'terrain', s0: -1e6, s1: 1e6 };
  const root = group(piece('strip', { standsFor: 'near.glb', s0: 5000, s1: 5500 }));
  const models = createModels(new THREE.Scene(), [strip, { url: 'near.glb', kind: 'above_ground', s0: 5000, s1: 5500 }], assert.fail, undefined, undefined, (path) => (path === '/strip.glb' ? Promise.resolve(root) : new Promise(() => {})));
  models.update(0); await flush(); await flush();
  const seen = [3, 13, 14.9, 15.1, 13, 12.1, 11.9, 13, 16, 2500].map((aboveM) => { models.update(0); models.showStandIns(aboveM); return root.children[0].visible; });
  assert.deepEqual(seen, [false, false, false, true, true, true, false, false, true, true]);
});

/** The named nodes of a glb with their extras, from its JSON part alone. */
function nodesOf(path) {
  const file = openSync(path, 'r'); const head = Buffer.alloc(20); readSync(file, head, 0, 20, 0);
  const json = Buffer.alloc(head.readUInt32LE(12)); readSync(file, json, 0, json.length, 20); closeSync(file);
  return JSON.parse(json).nodes;
}

test('every stand-in of the far strips has the start of a piece of its near model, else the game would draw both', () => {
  const assets = new URL('../../assets/', import.meta.url).pathname, starts = new Map(), alone = [];
  let count = 0;
  for (const strip of readdirSync(`${assets}sf/far_world`).filter((f) => /^far_strip_-?\d+\.glb$/.test(f))) {
    for (const { name, extras } of nodesOf(`${assets}sf/far_world/${strip}`)) {
      if (!extras?.standsFor) continue;
      const url = extras.standsFor; count += 1;
      if (!starts.has(url)) starts.set(url, nodesOf(assets + url).map((node) => node.extras?.s0).filter(Number.isFinite));
      if (!starts.get(url).some((s0) => Math.abs(s0 - extras.s0) < 0.01)) alone.push(`${strip}: ${name} of ${url}`);
    }
  }
  assert.ok(count > 100, `${count} stand-ins read`);
  assert.deepEqual(alone, [], 'the near model was built again: make its stand-in again (pipeline/far_strip.py)');
});
