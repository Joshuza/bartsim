// A model whose fetch fails is asked for again later, and reported only once.
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';

// scene.js, which models.js loads its files through, starts decoder workers and reads the page's
// address when it is imported; these stand-ins let node import it. The test passes its own loader.
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
globalThis.window ??= { location: { search: '' } };
const THREE = await import('three');
const { MODELS } = await import('../src/config.js');
const { createModels, loadModelIndex, gainPaint, liftDecals, softCutouts, dimDaylight, holdStill, underHallRoof, lampLitInHall } = await import('../src/models.js');
const { setDetail } = await import('../src/qualityLevels.js');
const { leavesLast } = await import('../src/scene.js');
const { mirrorsHall } = await import('../src/stationProbe.js');

const flush = () => new Promise((resolve) => setImmediate(resolve));
const fakeScene = () => ({ added: [], add(o) { this.added.push(o); } });
const fakeRoot = () => new THREE.Group();

test('a failed fetch is retried after a wait, and reported only once', async () => {
  mock.timers.enable({ apis: ['Date'], now: 0 });
  try {
    const fail = () => Promise.reject(new Error('dropped'));
    const answers = [fail, fail, () => Promise.resolve(fakeRoot())];
    const asked = [];
    const load = (url) => { asked.push(url); return answers.shift()(); };
    const errors = [];
    const scene = fakeScene();
    const models = createModels(scene, [{ url: 'sf/track.glb', kind: 'track' }], (entry, error) => errors.push(error.message), undefined, undefined, load);

    models.update(0);
    await flush();
    assert.equal(asked.length, 1);
    assert.deepEqual(errors, ['dropped']);

    models.update(0); // still waiting
    mock.timers.tick(900);
    models.update(0);
    assert.equal(asked.length, 1);

    mock.timers.tick(100); // 1 s after the first failure
    models.update(0);
    await flush();
    assert.equal(asked.length, 2);
    assert.deepEqual(errors, ['dropped'], 'a repeat failure is not reported again');

    mock.timers.tick(1_000); // the second wait is twice as long
    models.update(0);
    assert.equal(asked.length, 2);
    mock.timers.tick(1_000);
    models.update(0);
    await flush();
    assert.equal(asked.length, 3);
    assert.equal(models.loaded, 1);
    assert.equal(scene.added.length, 1);

    models.update(0); // loaded: never asked for again
    assert.equal(asked.length, 3);
  } finally {
    mock.timers.reset();
  }
});

test('the first tunnel and underground station ahead are made ready early, then let go until the train nears them', async () => {
  const range = (url, kind, s0, s1) => ({ url: `sf/${url}.glb`, kind, s0, s1 });
  const near = range('tunnels/tunnel_a', 'tunnel', 9_000, 9_500);
  const station = range('stations/a', 'station', 10_000, 10_300);
  const entries = [range('stations/in_the_open', 'above_ground', 0, 500), range('tunnels/tunnel_behind', 'tunnel', -9_000, -8_000), range('stations/b', 'station', 12_000, 12_300), station, range('tunnels/tunnel_b', 'tunnel', 9_500, 11_000), near];
  const asked = [];
  let finish;
  const prepared = new Promise((resolve) => (finish = resolve));
  const roots = [];
  const load = (url) => { asked.push(url.slice(1)); roots.push(fakeRoot()); return Promise.resolve(roots.at(-1)); };
  const scene = { ...fakeScene(), remove(o) { this.added.splice(this.added.indexOf(o), 1); } };
  const prepare = (root) => (root === roots[0] ? Promise.resolve() : prepared);
  const models = createModels(scene, entries, () => {}, undefined, prepare, load);

  models.update(0, null, 1, true);
  assert.deepEqual(asked, ['sf/stations/in_the_open.glb'], 'the loading screen waits for neither');
  await flush();
  models.update(0);
  await flush();
  assert.deepEqual(asked.slice(1).sort(), [station.url, near.url], 'the nearest of each ahead');
  models.update(0);
  assert.equal(scene.added.length, 3, 'kept while they are made ready');
  assert.ok(scene.added.slice(1).every((root) => !root.visible), 'and not drawn, so far from the train');
  finish();
  await flush();
  for (let i = 0; i < 3; i++) { models.update(0); await flush(); }
  assert.equal(scene.added.length, 1, 'then let go');
  assert.equal(asked.length, 3, 'and not asked for again from here');
  models.update(9_200);
  await flush();
  assert.equal(asked.filter((url) => url === near.url).length, 2, 'until the train comes near');
});

test('each kind of tree takes its own leaf colour, and street trees the one for all leaves', () => {
  const gainOf = (name) => MODELS.paintGain.find(([pattern]) => pattern.test(name))[1];
  const shared = gainOf('ag_leaf_street');
  for (const kind of ['eucalyptus', 'oak', 'pine', 'cypress', 'shrub']) assert.notEqual(gainOf(`ag_leaf_${kind}`), shared, kind);
  assert.equal(gainOf('far_tree.001'), shared);
});

test("open-air paint is brought to the daylight's level by material name, once, and nothing else is", () => {
  const material = (name) => Object.assign(new THREE.MeshStandardMaterial({ color: new THREE.Color().setRGB(0.2, 0.2, 0.2) }), { name });
  const ground = material('red_ground_near_s-1000');
  const root = new THREE.Group();
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), ground), new THREE.Mesh(new THREE.BufferGeometry(), ground));
  const other = material('oa_pole_wood');
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), other));
  gainPaint(root, [[/^red_ground/, [2, 1.5, 1]]]);
  assert.deepEqual(ground.color.toArray().map((v) => +v.toFixed(6)), [0.4, 0.3, 0.2]);
  assert.deepEqual(other.color.toArray(), [0.2, 0.2, 0.2]);
});

test('street paint is a decal: drawn after the road, writing no depth, casting nothing', () => {
  const paint = Object.assign(new THREE.MeshStandardMaterial(), { name: 'street_paint_white' });
  const road = Object.assign(new THREE.MeshStandardMaterial(), { name: 'red_ground_near_street_s-1000' });
  const root = new THREE.Group();
  const lines = [new THREE.Mesh(new THREE.BufferGeometry(), paint), new THREE.Mesh(new THREE.BufferGeometry(), paint)];
  const ground = new THREE.Mesh(new THREE.BufferGeometry(), road);
  root.add(...lines, ground);
  gainPaint(root, []);
  assert.deepEqual(lines.map((m) => [m.renderOrder > ground.renderOrder, m.castShadow]), [[true, false], [true, false]]);
  assert.equal(paint.depthWrite, false);
  assert.equal(road.depthWrite, true);
  assert.ok(paint.polygonOffsetFactor < road.polygonOffsetFactor);
});

test('street paint is a decal: drawn after the road, writing no depth, casting nothing', () => {
  const paint = Object.assign(new THREE.MeshStandardMaterial(), { name: 'street_paint_white' });
  const lot = Object.assign(new THREE.MeshStandardMaterial(), { name: 'lineside_line' });
  const road = Object.assign(new THREE.MeshStandardMaterial(), { name: 'red_ground_near_street_s-1000' });
  const root = new THREE.Group();
  const lines = [new THREE.Mesh(new THREE.BufferGeometry(), paint), new THREE.Mesh(new THREE.BufferGeometry(), paint), new THREE.Mesh(new THREE.BufferGeometry(), lot)];
  const ground = new THREE.Mesh(new THREE.BufferGeometry(), road);
  root.add(...lines, ground);
  gainPaint(root, []);
  assert.deepEqual(lines.map((m) => [m.renderOrder > ground.renderOrder, m.castShadow]), [[true, false], [true, false], [true, false]]);
  assert.deepEqual([paint.depthWrite, lot.depthWrite, road.depthWrite], [false, false, true]);
  assert.ok(paint.polygonOffsetFactor < road.polygonOffsetFactor);
});

test('leaves let the sun through, other cut-outs do not', () => {
  const named = (name, alphaTest) => Object.assign(new THREE.MeshStandardMaterial({ alphaTest }), { name });
  const materials = [named('ag_leaf_pine', 0.5), named('fence_mesh', 0.5), named('leaf_solid', 0)];
  const root = new THREE.Group();
  for (const m of materials) root.add(new THREE.Mesh(new THREE.BoxGeometry(), m));
  softCutouts(root);
  assert.deepEqual(materials.map((m) => Boolean(m.defines?.LEAF_GLOW)), [true, false, false]);
});

test('scenery is shown farther than tunnel pieces, its trees less far, and all of it less with a shorter Model distance', async () => {
  const piece = (name, s0) => Object.assign(new THREE.Object3D(), { name, userData: { s0, s1: s0 + 100 } });
  const pieces = { 'tile.glb': [piece('tile_walls', 1200), piece('tile_trees', 1200), piece('tile_trees3', 700), piece('tile_roofs', -800)], 'tunnel.glb': [piece('lining', 700)] };
  const entries = [{ url: 'tile.glb', kind: 'above_ground', s0: -800, s1: 1300 }, { url: 'tunnel.glb', kind: 'tunnel', s0: 700, s1: 800 }];
  const load = async (url) => new THREE.Group().add(...pieces[url.slice(1)]);
  const models = createModels(new THREE.Scene(), entries, (entry, error) => assert.fail(error), undefined, undefined, load);
  const shown = () => Object.values(pieces).flat().filter((o) => o.visible).map((o) => o.name);
  models.update(0);
  await new Promise((done) => setTimeout(done, 10));
  models.update(0);
  assert.deepEqual(shown(), ['tile_walls', 'tile_trees3', 'tile_roofs']);
  models.update(0, null, -1); // driven the other way, ahead is toward smaller s
  assert.deepEqual(shown(), ['tile_roofs']);
  const full = MODELS.showAheadM;
  MODELS.showAheadM = full / 2;
  models.update(0);
  assert.deepEqual(shown(), []);
  MODELS.showAheadM = full;
});

// Every tunnel mouth showed as a black slab in full sun.
test('the face of a tunnel mouth takes the whole sun, the lining behind it a share', () => {
  const [face, lining] = ['tunnel_headwall', 'tunnel_box_tint1'].map((name) => Object.assign(new THREE.MeshStandardMaterial(), { name }));
  const root = new THREE.Group();
  for (const m of [face, lining]) root.add(new THREE.Mesh(new THREE.BufferGeometry(), m));
  dimDaylight(root, 0.18, 0.2);
  assert.equal(face.defines?.BAKED_SUN, undefined);
  assert.equal(lining.defines.BAKED_SUN, '0.18');
});

// San Bruno's hall stood dark grey on its street: the line is a tunnel under it.
test('what an underground station shows to the street is lit as the open air, the rest as tunnel', async () => {
  const names = ['stn_sb_hall_roof_street', 'stn_plain_3.san_bruno_4_crisp_street', 'stn_sb_panes_street.001', 'stn_sb_hall_roof', 'stn_street_sign'];
  const root = new THREE.Group();
  const materials = names.map((name) => Object.assign(new THREE.MeshStandardMaterial(), { name }));
  for (const m of materials) root.add(new THREE.Mesh(new THREE.BufferGeometry(), m));
  const models = createModels(new THREE.Scene(), [{ url: 'sf/stations/a.glb', kind: 'station' }], assert.fail, undefined, undefined, () => Promise.resolve(root));
  models.update(0);
  await flush();
  const outside = materials.filter((m) => m.defines?.OUTDOORS !== undefined).map((m) => m.name);
  assert.deepEqual(outside, names.slice(0, 3));
  assert.deepEqual(materials.map((m) => m.defines?.BAKED_SUN), [undefined, undefined, undefined, '0.18', '0.18']);
  assert.deepEqual(materials.map(mirrorsHall), [false, false, false, true, true]);
});

// Three tracks cross over our tunnel north of MacArthur in full sun, and lay pitch black there.
test('a side track over our tunnel is lit as the open air, and our own track as its tunnel', async () => {
  for (const [url, open] of [['sf/track_red_corridor_12.glb', true], ['sf/track_red_corridor_02.glb', false], ['sf/track_red_s25000.glb', false]]) {
    const ballast = Object.assign(new THREE.MeshStandardMaterial(), { name: 'ballast' });
    const root = new THREE.Group().add(new THREE.Mesh(new THREE.BufferGeometry(), ballast));
    createModels(new THREE.Scene(), [{ url, kind: 'track' }], assert.fail, undefined, undefined, () => Promise.resolve(root)).update(0);
    await flush();
    assert.equal(ballast.defines?.OUTDOORS !== undefined, open, url);
  }
});

test('a loaded model keeps its place without being worked out again on every frame', () => {
  const scene = new THREE.Scene();
  const root = new THREE.Group();
  const wall = new THREE.Mesh();
  root.position.x = 100;
  wall.position.x = 5;
  scene.add(root.add(wall));
  holdStill(root);
  assert.equal(wall.matrixWorld.elements[12], 105);
  let worked = 0;
  wall.updateMatrix = () => (worked += 1);
  scene.updateMatrixWorld();
  assert.equal(worked, 0);
  assert.equal(wall.matrixWorld.elements[12], 105);
});

test('a piece shows only near the train, trees from less far, and on either leg of a line that folds back', async () => {
  const piece = (name, s0) => Object.assign(new THREE.Mesh(), { name, userData: { s0, s1: s0 + 10 } });
  const root = new THREE.Group();
  const [house, tree, next] = [piece('tile_houses', 1200), piece('tile_trees3', 1200), piece('tile_houses', -800)];
  root.add(house, tree, next);
  const models = createModels(new THREE.Scene(), [{ url: 'a.glb', kind: 'above_ground' }], assert.fail, undefined, undefined, () => Promise.resolve(root));
  models.update(0);
  for (let i = 0; i < 4; i++) await flush();
  const shown = (...at) => (models.update(...at), [house, tree, next].map((o) => o.visible));
  assert.deepEqual(shown(0), [true, false, true]);
  assert.deepEqual(shown(400), [true, true, false]);
  assert.deepEqual(shown(0, null, -1), [false, false, true], 'driven the other way, ahead is toward smaller s');
  assert.deepEqual(shown(5000, 400), [true, true, false], 'near the mirrored place');
});

// Coming from Millbrae, the rails at the SFO wye were hidden while the train was over 300 m away.
test('the track of the other leg shows as far behind the mirrored place as ahead of it, both ways', async () => {
  const root = new THREE.Group();
  const rails = Object.assign(new THREE.Mesh(), { name: 'track', userData: { s0: -15250, s1: -15000 } });
  root.add(rails);
  const models = createModels(new THREE.Scene(), [{ url: 'track.glb', kind: 'track' }], assert.fail, undefined, undefined, () => Promise.resolve(root));
  models.update(-15100);
  for (let i = 0; i < 4; i++) await flush();
  const shown = (...at) => (models.update(...at), rails.visible);
  assert.equal(shown(-16600, -14696, 1), true, 'from Millbrae');
  assert.equal(shown(-16600, -14696, -1), true, 'to Millbrae');
  assert.equal(shown(-16600, null, 1), false, 'no other leg in sight');
  assert.equal(shown(-16950, -14346, 1), false, 'farther than showAheadM from either place');
});

test('leaves are drawn after everything solid, nearest first', () => {
  const item = (id, materialId, z, alphaTest = 0) => ({ id, z, groupOrder: 0, renderOrder: 0, materialVariant: 0, material: { id: materialId, alphaTest } });
  const order = [item(1, 1, 50, 0.3), item(2, 9, 10), item(3, 2, 5, 0.3), item(4, 4, 80), item(5, 4, 20)].sort(leavesLast);
  assert.deepEqual(order.map((o) => o.id), [5, 4, 2, 3, 1]);
});

test('deep in a tunnel the scenery above is not drawn, and the tunnel is', async () => {
  const roots = {};
  const load = async (url) => (roots[url] = new THREE.Group());
  const entries = [{ url: 'houses.glb', kind: 'above_ground' }, { url: 'ground.glb', kind: 'terrain' }, { url: 'tunnel.glb', kind: 'tunnel' }];
  const models = createModels(new THREE.Scene(), entries, assert.fail, undefined, undefined, load);
  models.update(0);
  for (let i = 0; i < 4; i++) await flush();
  const shown = (openInView) => (models.update(0, null, 1, false, openInView), entries.map(({ url }) => roots[`/${url}`].visible));
  assert.deepEqual(shown(true), [true, true, true]);
  assert.deepEqual(shown(false), [false, false, true]);
  assert.equal(models.obstacles().length, 1, 'nor is it in the way of the outside camera');
  assert.deepEqual(shown(true), [true, true, true]);
});

test('while driving a few files are on their way at a time, the nearest first and ahead before behind', async () => {
  const asked = [];
  const places = [[1200, 1300], [900, 1000], [-200, -100], [150, 250], [-20, 80], ...Array.from({ length: 8 }, () => [1400, 1500])];
  const entries = places.map(([s0, s1], i) => ({ url: `${i}.glb`, kind: 'track', s0, s1 }));
  const models = createModels(new THREE.Scene(), entries, assert.fail, undefined, undefined, (url) => (asked.push(url), new Promise(() => {})));
  models.update(0);
  assert.deepEqual(asked.slice(0, 5), ['/4.glb', '/3.glb', '/2.glb', '/1.glb', '/0.glb']);
  assert.equal(asked.length, 8);
  models.update(0);
  assert.equal(asked.length, 8, 'no more until one is in');
});

test('files left behind by a far jump hold no place', () => {
  const asked = [];
  const entries = Array.from({ length: 11 }, (_, i) => (i < 8 ? { url: `${i}.glb`, kind: 'track', s0: 0, s1: 100 } : { url: `${i}.glb`, kind: 'track', s0: 20000, s1: 20100 }));
  const models = createModels(new THREE.Scene(), entries, assert.fail, undefined, undefined, (url) => (asked.push(url), new Promise(() => {})));
  models.update(0);
  models.update(20050);
  models.update(20050);
  assert.deepEqual(asked.slice(8), ['/8.glb', '/9.glb', '/10.glb']);
});

test('a jump back along the line lets go of what is now far ahead', async () => {
  const entry = { url: 'tunnel.glb', kind: 'tunnel', s0: 20000, s1: 20250 };
  const models = createModels(new THREE.Scene(), [entry], assert.fail, undefined, undefined, async () => new THREE.Group());
  models.update(20000);
  for (let i = 0; i < 4; i++) await flush();
  assert.equal(models.loaded, 1);
  models.update(20000 - MODELS.loadAheadM); // just out of reach: kept, so it is not fetched twice
  assert.equal(models.loaded, 1);
  models.update(0);
  assert.equal(models.loaded, 0);
});

test('the scenery is freed while the graphics context is lost, not after, and none is asked for until it is back', async () => {
  const freed = [];
  const root = new THREE.Group().add(new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial()));
  root.children[0].geometry.addEventListener('dispose', () => freed.push('geometry'));
  let asked = 0;
  const models = createModels(new THREE.Scene(), [{ url: 'tunnel.glb', kind: 'tunnel', s0: 0, s1: 100 }], assert.fail, undefined, undefined, async () => ((asked += 1), root));
  models.update(50);
  for (let i = 0; i < 4; i++) await flush();
  models.letGo();
  assert.deepEqual([freed, models.loaded, models.busy], [['geometry'], 0, true]);
  models.update(50);
  assert.equal(asked, 1);
  models.fetchAgain();
  assert.equal(freed.length, 1);
  assert.deepEqual([models.loaded, models.busy], [0, true], 'the loading screen waits: nothing is asked for yet, but it will be');
  models.update(50);
  assert.equal(asked, 2);
  for (let i = 0; i < 4; i++) await flush();
  models.update(50);
  assert.deepEqual([models.loaded, models.busy], [1, false]);
});

test('a model list that is missing, empty or not a list stops the start instead of giving an empty world', async () => {
  const track = '{"models": [{"url": "a.glb", "kind": "track"}]}';
  const answer = (status, type, body = track) => mock.method(globalThis, 'fetch', async () => new Response(body, { status, headers: { 'content-type': type } }));
  try {
    for (const args of [[404, 'text/html'], [503, 'text/html'], [200, 'text/html', '<!doctype html>'], [200, 'application/json', '{"models": []}'], [200, 'application/json', '{"models": [{"url": "s.glb", "kind": "station"}]}'], [200, 'application/json', 'null']]) {
      answer(...args);
      await assert.rejects(loadModelIndex(), /models\.json did not load/, args.join(' '));
    }
    answer(200, 'text/plain'); // a host that names every file so
    assert.deepEqual(await loadModelIndex(), [{ url: 'a.glb', kind: 'track' }]);
  } finally {
    mock.restoreAll();
  }
});

test('a load dropped by a lost graphics context hands its part of the loading bar to the one that replaces it', async () => {
  for (const oldEnds of ['rejects', 'resolves', 'never']) {
    const loads = [];
    const load = () => new Promise((resolve, reject) => loads.push({ resolve, reject }));
    const tasks = [];
    const track = () => { const task = { ended: [], progress() {}, done() { this.ended.push('done'); }, fail() { this.ended.push('fail'); } }; tasks.push(task); return task; };
    const models = createModels(fakeScene(), [{ url: 't.glb', kind: 'tunnel', s0: 0, s1: 100 }], assert.fail, track, undefined, load);
    models.update(50, null, 1, true);
    models.fetchAgain();
    models.update(50, null, 1, true);
    if (oldEnds === 'rejects') loads[0].reject(new Error('dropped'));
    if (oldEnds === 'resolves') loads[0].resolve(fakeRoot());
    await flush();
    assert.equal(tasks.length, 1, 'one part on the bar');
    assert.deepEqual(tasks[0].ended, [], `the bar waits for the new load (the old one ${oldEnds})`);
    loads[1].resolve(fakeRoot());
    await flush();
    assert.deepEqual(tasks[0].ended, ['done']);
  }
});

test('a model lost while it was being made ready keeps its part of the bar open until it is back', async () => {
  const prepares = [];
  const prepare = () => new Promise((resolve) => prepares.push(resolve));
  const ended = [];
  const scene = Object.assign(fakeScene(), { remove() {} });
  const models = createModels(scene, [{ url: 't.glb', kind: 'tunnel', s0: 0, s1: 100 }], assert.fail, () => ({ progress() {}, done: () => ended.push('done'), fail: assert.fail }), prepare, async () => fakeRoot());
  models.update(50, null, 1, true);
  await flush();
  models.fetchAgain();
  models.update(50, null, 1, true);
  prepares[0]();
  await flush();
  assert.deepEqual(ended, []);
  prepares[1]();
  await flush();
  assert.deepEqual(ended, ['done']);
});

test('a file that loaded, was freed and fails again is reported again, after the first wait', async () => {
  mock.timers.enable({ apis: ['Date'], now: 0 });
  try {
    const fail = () => Promise.reject(new Error('dropped'));
    const answers = [fail, () => Promise.resolve(fakeRoot()), fail, () => Promise.resolve(fakeRoot())];
    const errors = [];
    const scene = { ...fakeScene(), remove() {} };
    const models = createModels(scene, [{ url: 'a.glb', kind: 'station', s0: 0, s1: 100 }], (entry, error) => errors.push(error.message), undefined, undefined, () => answers.shift()());
    const step = async (s) => { models.update(s); await flush(); await flush(); };
    await step(0);
    mock.timers.tick(1_000);
    await step(0);
    assert.equal(models.loaded, 1);
    await step(90_000); // far past it: freed
    assert.equal(models.loaded, 0);
    await step(0);
    assert.equal(errors.length, 2);
    mock.timers.tick(1_000);
    await step(0);
    assert.equal(models.loaded, 1);
  } finally {
    mock.timers.reset();
  }
});

test('a model is dressed before it joins the scene, and one no longer wanted by then never does', async () => {
  for (const isDropped of [false, true]) {
    const scene = Object.assign(fakeScene(), { remove() {} });
    let finish;
    const dress = () => new Promise((resolve) => (finish = resolve));
    const models = createModels(scene, [{ url: 'a.glb', kind: 'track' }], assert.fail, undefined, undefined, async () => fakeRoot(), dress);
    models.update(0);
    for (let i = 0; i < 4; i++) await flush();
    assert.equal(scene.added.length, 0, 'not while it is being dressed');
    if (isDropped) models.fetchAgain();
    finish();
    for (let i = 0; i < 4; i++) await flush();
    assert.equal(scene.added.length, isDropped ? 0 : 1);
  }
});

test('scenery is not drawn while its pictures are still going up, and a tunnel is', async () => {
  const roots = {};
  const load = async (url) => (roots[url] = new THREE.Group());
  let finish = null;
  const prepare = (root) => new Promise((resolve) => (root === roots['/houses.glb'] ? (finish = resolve) : resolve()));
  const entries = [{ url: 'houses.glb', kind: 'above_ground' }, { url: 'tunnel.glb', kind: 'tunnel' }];
  const models = createModels(new THREE.Scene(), entries, assert.fail, undefined, prepare, load);
  models.update(0);
  for (let i = 0; i < 4; i++) await flush();
  const shown = () => (models.update(0), ['/houses.glb', '/tunnel.glb'].map((url) => roots[url].visible));
  assert.deepEqual(shown(), [false, true], 'the houses wait for prepare');
  finish();
  for (let i = 0; i < 4; i++) await flush();
  assert.deepEqual(shown(), [true, true]);
});

test('a file of trees that is still being made ready does not stop the frame', async () => {
  const errors = [];
  const root = fakeRoot();
  const tree = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ name: 'ag_leaf_oak' }), 1);
  tree.userData = { tree: 'oak', aspect: 1.3, level: 0 };
  root.add(tree);
  let models = null;
  const scene = { add: () => models.thinTrees(new THREE.Vector3()) }; // a frame drawn after the trees are found and before the file is ready
  models = createModels(scene, [{ url: 'sf/open_air/a.glb', kind: 'above_ground', s0: 0, s1: 500 }], (entry, error) => errors.push(error.message), undefined, undefined, () => Promise.resolve(root));
  models.update(0);
  await flush();
  assert.deepEqual(errors, []);
  assert.equal(models.loaded, 1);
});

test('a model that is ready lets go of its decoded pictures, and is fetched again after a lost graphics context', async () => {
  const closed = [];
  let asked = 0;
  const load = async () => {
    const n = (asked += 1);
    const map = new THREE.Texture({ width: 4, height: 4, close: () => closed.push(n) });
    const root = fakeRoot();
    root.add(new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ map })));
    return root;
  };
  const scene = Object.assign(fakeScene(), { remove(o) { this.added.splice(this.added.indexOf(o), 1); } });
  let ready;
  const prepare = () => new Promise((resolve) => (ready = resolve));
  const models = createModels(scene, [{ url: 'sf/a.glb', kind: 'track' }], assert.fail, undefined, prepare, load);
  models.update(0);
  await flush();
  assert.deepEqual(closed, [], 'not while it is still on its way to the GPU');
  ready();
  await flush();
  assert.deepEqual(closed, [1]);

  models.fetchAgain();
  assert.equal(scene.added.length, 0);
  models.update(0);
  await flush();
  ready();
  await flush();
  assert.equal(asked, 2);
  assert.equal(scene.added.length, 1);
  assert.deepEqual(closed, [1, 2]);
});

test('after a lost graphics context the nearest files come back first, two at a time, and done() is called once what is in view is back', async () => {
  const asked = [];
  const waiting = new Map(); // url -> resolve of its prepare
  const load = async (url) => (asked.push(url), Object.assign(fakeRoot(), { name: url }));
  const prepare = (root) => new Promise((resolve) => waiting.set(root.name, resolve));
  const at = (s0) => ({ url: `t${s0}.glb`, kind: 'track', s0, s1: s0 + 100 });
  // In list order the far files come first; t1200 lies past what is drawn (showAheadM) but within what is fetched ahead.
  const entries = [at(500), at(300), at(100), at(0), at(1200)];
  const scene = Object.assign(fakeScene(), { remove(o) { this.added.splice(this.added.indexOf(o), 1); } });
  const models = createModels(scene, entries, assert.fail, undefined, prepare, load);
  const settle = async () => { for (let i = 0; i < 4; i++) await flush(); };
  const finish = async (url) => { waiting.get(url)(); waiting.delete(url); await settle(); models.update(50); };
  models.update(50);
  await settle();
  for (const url of [...waiting.keys()]) await finish(url);
  asked.length = 0;

  let done = 0;
  models.fetchAgain(() => (done += 1));
  models.update(50);
  await settle();
  assert.deepEqual(asked, ['/t0.glb', '/t100.glb'], 'the two nearest first');
  await finish('/t0.glb');
  assert.deepEqual(asked.slice(2), ['/t300.glb'], 'one more as one is ready');
  await finish('/t100.glb');
  await finish('/t300.glb');
  assert.deepEqual(asked.slice(3), ['/t500.glb'], 'the far one beyond view waits');
  assert.equal(done, 0);
  await finish('/t500.glb');
  assert.equal(done, 1, 'done once what is drawn is back');
  await settle();
  models.update(50);
  await settle();
  assert.deepEqual(asked.slice(4), ['/t1200.glb'], 'then the rest is fetched as usual');
  assert.equal(done, 1);
});

test('after a lost graphics context, of files as near, the station the camera stands in comes back first', async () => {
  const asked = [];
  const load = async (url) => (asked.push(url), fakeRoot());
  const entries = [{ url: 'water.glb', kind: 'terrain', s0: -1e6, s1: 1e6 }, { url: 'track.glb', kind: 'track', s0: 0, s1: 500 }, { url: 'station.glb', kind: 'station', s0: 0, s1: 250 }];
  const models = createModels(fakeScene(), entries, assert.fail, undefined, () => new Promise(() => {}), load);
  models.fetchAgain();
  models.update(100);
  await flush();
  assert.deepEqual(asked, ['/station.glb', '/track.glb']);
});

test('a load still on its way when the graphics context is lost is dropped, so the restore picks the order and is not held up', async () => {
  const asked = [];
  const pending = {}; // url -> resolve of its load
  const load = (url) => (asked.push(url), new Promise((resolve) => (pending[url] = resolve)));
  const entries = [{ url: 'far.glb', kind: 'track', s0: 500, s1: 600 }, { url: 'near.glb', kind: 'track', s0: 0, s1: 100 }, { url: 'mid.glb', kind: 'track', s0: 200, s1: 300 }];
  const scene = fakeScene();
  const models = createModels(scene, entries, assert.fail, undefined, () => Promise.resolve(), load);
  models.update(50); // all three asked for, none come yet
  asked.length = 0;
  let done = 0;
  models.fetchAgain(() => (done += 1));
  models.update(50);
  await flush();
  assert.deepEqual(asked, ['/near.glb', '/mid.glb'], 'asked again, nearest first, though all three were on their way');
  pending['/far.glb'](fakeRoot()); // the old load of far lands: dropped
  await flush();
  assert.equal(scene.added.length, 0);
  assert.equal(models.loaded, 0);
});

test('after a lost graphics context, line that fails to load is waited for and tried again, and holds the ride if it does not come', async () => {
  mock.timers.enable({ apis: ['Date'], now: 0 });
  try {
    let answer = () => Promise.reject(new Error('dropped'));
    const entries = [{ url: 'tunnel.glb', kind: 'tunnel', s0: 0, s1: 500 }];
    const run = async (models, s) => { for (let t = 0; t < 4; t++) { models.update(s); await flush(); mock.timers.tick(500); } };
    const models = createModels(fakeScene(), entries, () => {}, undefined, undefined, () => answer());
    let done = 0;
    models.fetchAgain(() => (done += 1));
    await run(models, 100);
    assert.equal(done, 0, 'the tunnel is not back');
    assert.equal(models.missing, true);
    answer = () => Promise.resolve(fakeRoot());
    await run(models, 100);
    assert.deepEqual([done, models.loaded, models.missing], [1, 1, false]);

    let stuck = 0;
    answer = () => Promise.reject(new Error('404'));
    const broken = createModels(fakeScene(), entries, () => {}, undefined, undefined, () => answer());
    broken.fetchAgain(() => (done += 1), () => (stuck += 1));
    for (let i = 0; i < 5; i++) await run(broken, 100);
    assert.deepEqual([done, stuck, broken.missing], [1, 1, true], 'the train is not sent onto line that is not there; told once');
    broken.tryNow();
    assert.equal(broken.missing, true, 'the notice stays while it is asked for');
    for (let i = 0; i < 5; i++) await run(broken, 100);
    assert.deepEqual([done, stuck], [1, 2], 'told again after Try again did not help');
    answer = () => Promise.resolve(fakeRoot());
    broken.tryNow();
    await run(broken, 100);
    assert.deepEqual([done, broken.missing], [2, false], 'it comes: the ride goes on');

    answer = () => Promise.reject(new Error('404'));
    const passed = createModels(fakeScene(), entries, () => {}, undefined, undefined, () => answer());
    passed.fetchAgain(() => (done += 1), () => (stuck += 1));
    for (let i = 0; i < 5; i++) await run(passed, 750); // the whole train is past it, and it is still in view behind
    assert.deepEqual([done, stuck, passed.missing], [3, 2, true], 'a piece behind the train holds nothing up');
  } finally {
    mock.timers.reset();
  }
});

test('after a graphics context lost while a trip loads, the loading screen waits for all that is in view, but not for line that does not come', async () => {
  mock.timers.enable({ apis: ['Date'], now: 0 });
  try {
    const entries = [0, 1, 2].map((i) => ({ url: `${i}.glb`, kind: 'track', s0: i * 100, s1: i * 100 + 100 }));
    const answers = [];
    const models = createModels(fakeScene(), entries, () => {}, undefined, undefined, () => new Promise((resolve) => answers.push(() => resolve(fakeRoot()))));
    const answer = async () => { models.update(50); answers.shift()(); for (let i = 0; i < 4; i++) await flush(); models.update(50); };
    assert.equal(models.restoring, false);
    models.letGo();
    assert.equal(models.restoring, true, 'the context is not back yet');
    models.fetchAgain();
    await answer();
    assert.deepEqual([models.loaded, models.restoring], [1, true], 'the first file is not the whole view');
    await answer();
    await answer();
    assert.deepEqual([models.loaded, models.restoring], [3, false]);

    const broken = createModels(fakeScene(), entries, () => {}, undefined, undefined, () => Promise.reject(new Error('404')));
    broken.fetchAgain();
    for (let i = 0; i < 40; i++) { broken.update(50); await flush(); mock.timers.tick(500); }
    assert.deepEqual([broken.missing, broken.restoring], [true, false], 'the loading screen would stand for good');
  } finally {
    mock.timers.reset();
  }
});

test('a model that could not be made ready ahead is drawn all the same, with its pictures kept for its first draw', async () => {
  let closed = 0;
  const root = fakeRoot();
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ map: new THREE.Texture({ close: () => (closed += 1) }) })));
  const scene = fakeScene();
  const models = createModels(scene, [{ url: 'tunnel.glb', kind: 'tunnel', s0: 0, s1: 500 }], assert.fail, undefined, () => Promise.reject(new Error('the shader did not compile')), async () => root);
  models.update(100);
  await flush();
  assert.deepEqual([scene.added.length, models.busy, closed], [1, false, 0]);
});

test('the loading bar waits while line in the first view is tried again, not for scenery', async () => {
  mock.timers.enable({ apis: ['Date'], now: 0 });
  try {
    const failed = [];
    const entries = [{ url: 'track.glb', kind: 'track', s0: 0, s1: 500 }, { url: 'trees.glb', kind: 'above_ground', s0: 0, s1: 500 }];
    const models = createModels(fakeScene(), entries, () => {}, (entry) => ({ progress() {}, done: assert.fail, fail: () => failed.push(entry.url) }), undefined, () => Promise.reject(new Error('dropped')));
    models.update(100, null, 1, true);
    await flush();
    assert.deepEqual(failed, ['trees.glb']);
    for (let i = 0; i < 3; i++) { mock.timers.tick(4000); models.update(100, null, 1, true); await flush(); }
    assert.ok(failed.includes('track.glb'), 'given up after a few tries');
  } finally {
    mock.timers.reset();
  }
});

test('station floor decals are drawn as if nearer than the floor, and the floor is not', () => {
  const decal = new THREE.MeshStandardMaterial({ name: 'stn_decal_dark.s10200_s10230' });
  const floor = new THREE.MeshStandardMaterial({ name: 'stn_floor_marble.s10200_s10230' });
  const root = new THREE.Group();
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), decal), new THREE.Mesh(new THREE.BufferGeometry(), floor));
  liftDecals(root);
  assert.equal(decal.polygonOffset, true);
  assert.ok(decal.polygonOffsetFactor < 0 && decal.polygonOffsetUnits < 0);
  assert.equal(floor.polygonOffset, false);
});

test('dirt marks and glows in a tunnel are drawn as if nearer, and the lamps are not', () => {
  const lifted = ['tunnel_lamp_glow_blue', 'tunnel_lamp_glow_amber', 'tunnel_decals_tint0', 'tunnel_decals_tint71'].map((name) => new THREE.MeshStandardMaterial({ name }));
  const kept = ['tunnel_lamp', 'tunnel_housing', 'tunnel_services', 'tunnel_box_v1_tint0'].map((name) => new THREE.MeshStandardMaterial({ name }));
  const root = new THREE.Group();
  root.add(...[...lifted, ...kept].map((m) => new THREE.Mesh(new THREE.BufferGeometry(), m)));
  liftDecals(root);
  for (const m of lifted) assert.ok(m.polygonOffset && m.polygonOffsetFactor < 0, m.name);
  for (const m of kept) assert.equal(m.polygonOffset, false, m.name);
});

test('a sign plate is lifted off its wall by less than its letters stand out, whatever the angle', () => {
  const plates = ['stn_name_sign', 'stn_name_sign.new', 'stn_sign_white.new'].map((name) => new THREE.MeshStandardMaterial({ name }));
  const letters = new THREE.MeshStandardMaterial({ name: 'stn_plain_0' });
  const root = new THREE.Group();
  for (const m of [...plates, letters]) root.add(new THREE.Mesh(new THREE.BufferGeometry(), m));
  liftDecals(root);
  // polygonOffset grows with the angle and the distance: 9 m away at 50 degrees it hid the letters, 3 mm in front.
  assert.deepEqual(plates.map((m) => m.polygonOffset), [false, false, false]);
  for (const m of plates) assert.ok(m.defines.PLATE_LIFT_M > 0.0006 && m.defines.PLATE_LIFT_M < 0.0024, 'past the rounding, short of the letters');
  assert.equal(letters.defines.PLATE_LIFT_M, undefined);
  assert.match(THREE.ShaderChunk.project_vertex, /PLATE_LIFT_M[^]*gl_Position = projectionMatrix \* mvPosition/);
});

test('far crossties sink into the ballast, and nothing else does', () => {
  const ties = ['ties', 'oa_rail_tie', 'oa_rail_tie_concrete', 'stn_mb_tie', 'ag_ties'].map((name) => new THREE.MeshStandardMaterial({ name }));
  const others = ['ballast', 'steel_running_open', 'stn_tiers', 'fastener_open'].map((name) => new THREE.MeshStandardMaterial({ name }));
  const root = new THREE.Group();
  for (const m of [...ties, ...others]) root.add(new THREE.Mesh(new THREE.BufferGeometry(), m));
  liftDecals(root);
  for (const m of ties) assert.ok(m.defines.TIE_SINK_M > 0.05, `${m.name} goes under the ballast`);
  for (const m of others) assert.equal(m.defines.TIE_SINK_M, undefined, m.name);
  assert.match(THREE.ShaderChunk.project_vertex, /TIE_SINK_M[^]*gl_Position = projectionMatrix \* mvPosition/);
});

test('on Light, crossties turn into the gravel before they sink into it, and nothing else does', () => {
  const lift = (quality) => {
    setDetail(quality);
    const root = new THREE.Group();
    for (const name of ['ties', 'oa_rail_tie_concrete', 'ballast']) root.add(new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ name })));
    liftDecals(root);
    return root.children.map(({ material }) => 'TIE_FADE' in (material.defines ?? {}));
  };
  assert.deepEqual(lift('performance'), [true, true, false]);
  assert.deepEqual(lift('high'), [false, false, false], 'the wear blends them there');
  assert.match(THREE.ShaderChunk.color_fragment, /#ifdef TIE_FADE[^]*diffuseColor\.rgb = mix\(/);
  assert.match(THREE.ShaderChunk.normal_fragment_maps, /#ifdef TIE_FADE[^]*normal = normalize\( mix\(/);
});

test('the open-air track deck that runs on into the airport hall takes no sky under its roof', () => {
  assert.ok(underHallRoof('sf/stations/red_san_francisco_international_airport.web.glb'));
  assert.ok(underHallRoof('sf/aerial_red_s-15648.web.glb'));
  assert.ok(!underHallRoof('sf/aerial_red_s-14750.web.glb'));
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /if \( underRoof \) \{[^}]*#ifdef OUTDOORS[^}]*skyHere = 0\.0;/);
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /#ifdef ROOFED[^#]*if \( underRoof \) irradiance = [^;]*HALL_LAMPS;/);
});

test("the airport hall's lamps light the track and deck that run into it day and night, and not its own baked walls", () => {
  assert.ok(lampLitInHall('sf/track_red_s-15648.web.glb') && lampLitInHall('sf/aerial_red_s-15648.web.glb'));
  assert.ok(!lampLitInHall('sf/stations/red_san_francisco_international_airport.web.glb') && !lampLitInHall('sf/track_red_millbrae.web.glb'));
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /#ifdef HALL_LIT[^]*?if \( underRoof \) irradiance = HALL_LAMPS \* mix\(/);
});

test('the self-lit letters of the signs are held near the screen white, and lamps, LED boards and screens are not', () => {
  const held = ['stn_way_white', 'stn_way_symbols.new', 'stn_name_sign.s10108_s10140', 'stn_hall_letters', 'stn_db_ink_light', 'stn_ma_sign', 'stn_sfo_signs'];
  const free = ['stn_lamp', 'stn_ma_lamp', 'stn_led_sign', 'stn_ma_led', 'stn_hall_screen', 'stn_sb_tube', 'stn_plain_0'];
  const root = new THREE.Group();
  for (const name of [...held, ...free]) root.add(new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ name })));
  liftDecals(root);
  const most = Object.fromEntries(root.children.map(({ material }) => [material.name, material.defines.LETTER_MOST]));
  for (const name of held) assert.ok(most[name] >= 0.8 && most[name] <= 1.2, name);
  for (const name of free) assert.equal(most[name], undefined, name);
});

test('the brightness the sign letters are held at reaches the shader as a decimal, also when it is a whole number', () => {
  // three.js writes a define as it prints: 0.9 is a float to GLSL, but 1 is an integer, and an integer divided by a float does not compile.
  const code = THREE.ShaderChunk.opaque_fragment.split('\n').filter((line) => line.includes('LETTER_MOST') && !line.startsWith('#')).join('\n');
  assert.ok(code, 'the shader uses it');
  for (const most of [1, 0.9]) {
    const written = code.replaceAll('LETTER_MOST', `${most}`);
    const bare = written.replaceAll(/float\(\s*[\d.]+\s*\)/g, '').match(/(?<![\w.])\d+(?![\w.])/g);
    assert.equal(bare, null, `${most} is written as ${written.trim()}`);
  }
});

test('the roads count as there only once every road file round the train is drawn, or has failed', async () => {
  const answers = {};
  const load = (url) => new Promise((resolve, reject) => { answers[url] = { resolve, reject }; });
  const at = (url, s0, s1) => ({ url, kind: 'above_ground', s0, s1 });
  const near = 'sf/ground_red/near_s24000.glb';
  const freeway = 'sf/open_air/freeway_red_north.glb';
  const models = createModels({ add() {}, remove() {} }, [
    at(near, 24000, 24500), at(freeway, 20064, 41272),
    at('sf/open_air/freeway_signs_red_north.glb', 20395, 39148), at('sf/ground_red/near_s30000.glb', 30000, 30500),
  ], () => {}, undefined, undefined, load);

  models.update(24250);
  await flush();
  assert.equal(models.roadsThere, false, 'just after a jump');
  answers[`/${near}`].resolve(fakeRoot());
  await flush();
  models.update(24250);
  assert.equal(models.roadsThere, false, 'the freeway is still on its way');
  answers[`/${freeway}`].resolve(fakeRoot());
  await flush();
  models.update(24250);
  assert.equal(models.roadsThere, true, 'signs and roads far ahead are not waited for');

  models.update(29800);
  await flush();
  assert.equal(models.roadsThere, false);
  answers['/sf/ground_red/near_s30000.glb'].reject(new Error('gone'));
  await flush();
  models.update(29800);
  assert.equal(models.roadsThere, true, 'a file that cannot be had does not keep every car away');
});

test('a tab shown again after it asked for nothing catches up nearest first, keeping what it holds', async () => {
  const asked = [];
  const waiting = new Map(); // url -> resolve of its prepare
  const load = async (url) => (asked.push(url), Object.assign(fakeRoot(), { name: url }));
  const prepare = (root) => new Promise((resolve) => waiting.set(root.name, resolve));
  const at = (s0) => ({ url: `t${s0}.glb`, kind: 'track', s0, s1: s0 + 100 });
  const entries = [at(0), at(100), at(2400), at(2200), at(2000), at(1500)];
  const scene = Object.assign(fakeScene(), { remove(o) { this.added.splice(this.added.indexOf(o), 1); } });
  const models = createModels(scene, entries, assert.fail, undefined, prepare, load);
  const settle = async () => { for (let i = 0; i < 4; i++) await flush(); };
  const finish = async (url, s) => { waiting.get(url)(); waiting.delete(url); await settle(); models.update(s); };
  models.update(50);
  await settle();
  for (const url of [...waiting.keys()]) await finish(url, 50);
  assert.deepEqual(asked.sort(), ['/t0.glb', '/t100.glb', '/t1500.glb'], 'what lies within the reach ahead');
  asked.length = 0;

  // hidden meanwhile: the train went on to s 2050 and nothing was asked for
  let done = 0;
  assert.equal(models.catchUp(() => (done += 1)), true);
  assert.equal(models.catchUp(() => (done += 10)), false, 'one catch-up at a time');
  models.update(2050);
  await settle();
  assert.deepEqual(asked, ['/t2000.glb', '/t2200.glb'], 'the two nearest missing first; t1500 is held already');
  await finish('/t2000.glb', 2050);
  assert.deepEqual(asked.slice(2), ['/t2400.glb']);
  await finish('/t2200.glb', 2050);
  assert.equal(done, 0);
  await finish('/t2400.glb', 2050);
  assert.equal(done, 1, 'done once what is in view is there');
  assert.ok(!scene.added.some((o) => o.name === '/t0.glb'), 'what lies far behind is let go');
});

test('the banks painted from the ground tiles get the tiles’ paint gain, or they stand nearly black beside them', () => {
  const gain = (name) => MODELS.paintGain.find(([match]) => match.test(name))?.[1];
  assert.ok(gain('red_ground_near_s39000'));
  assert.deepEqual(gain('oa_bank_ground'), gain('red_ground_near_s39000'));
});

test('a thing in two weights is drawn in full near the train and plain farther off, never both or neither', async () => {
  const root = new THREE.Group();
  const [full, plain] = [{ nearM: 120 }, { farM: 120 }].map((extras) => Object.assign(new THREE.Object3D(), { userData: { s0: 1000, s1: 1010, ...extras } }));
  root.add(full, plain);
  const models = createModels(new THREE.Scene(), [{ url: 'sf/blue_lights/a.glb', kind: 'tunnel' }], assert.fail, undefined, undefined, () => Promise.resolve(root));
  models.update(0);
  await flush();
  await flush();
  for (const dir of [1, -1]) {
    for (const [away, wanted] of [[700, 'neither'], [400, 'plain'], [130, 'plain'], [100, 'full'], [0, 'full'], [-200, 'full'], [-400, 'neither']]) {
      models.update(dir > 0 ? 1000 - away : 1010 + away, null, dir);
      assert.equal(full.visible ? (plain.visible ? 'both' : 'full') : plain.visible ? 'plain' : 'neither', wanted, `${away} m ahead, way ${dir}`);
    }
  }
  // Trackside's camera may stand by it with the train still far off
  for (const [eye, wanted] of [[1005, 'full'], [960, 'full'], [1050, 'full'], [900, 'plain'], [1110, 'plain']]) {
    models.update(700, null, 1, false, true, true, 0, eye);
    assert.equal(full.visible ? (plain.visible ? 'both' : 'full') : plain.visible ? 'plain' : 'neither', wanted, `camera at ${eye}`);
  }
});


test('Balanced keeps the track and distant ground, while skipping far neighborhoods', async (t) => {
  setDetail('balanced');
  t.after(() => setDetail('high'));
  const entries = [
    { url: 'track.glb', kind: 'track', s0: 450, s1: 550 },
    { url: 'ground.glb', kind: 'terrain', part: 'ground', s0: 4500, s1: 7500 },
    { url: 'near-town.glb', kind: 'terrain', part: 'inner', s0: 0, s1: 3000 },
    { url: 'far-town.glb', kind: 'terrain', part: 'inner', s0: 4500, s1: 7500 },
    { url: 'outskirts.glb', kind: 'terrain', part: 'outer', s0: 0, s1: 3000 },
  ];
  const loaded = new Map();
  const models = createModels(new THREE.Scene(), entries, assert.fail, undefined, undefined, async (url) => {
    const root = fakeRoot();
    loaded.set(url, root);
    return root;
  });
  for (let i = 0; i < 8; i++) {
    models.update(0);
    await flush();
  }
  assert.deepEqual([...loaded.keys()].sort(), ['/ground.glb', '/near-town.glb', '/track.glb']);
  for (const root of loaded.values()) assert.ok(root.visible);
  models.update(3700, null, 1, false, true, false);
  assert.equal(loaded.get('/near-town.glb').visible, true, 'a neighborhood within the render reach remains visible');
  models.update(5900, null, 1, false, true, false);
  assert.equal(loaded.get('/near-town.glb').visible, false, 'a cached bin outside the render reach is hidden');
});
