import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { readFileSync } from 'node:fs';
import { batchCar, hallAlong, ownMaterial, trainLightFrom } from '../src/carBatch.js';

const box = (material, x, name = '') => Object.assign(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1).translate(x, 0, 0), material), { name });

/** A small car: two body boxes sharing a material and one of another, a door leaf, a coupler, a headlight and door lamps. */
function model() {
  const paint = new THREE.MeshStandardMaterial({ name: 'paint' });
  const glass = new THREE.MeshStandardMaterial({ name: 'glass' });
  const lamp = new THREE.MeshStandardMaterial({ name: 'fotf_door_lamp_left' });
  const car = new THREE.Group();
  car.add(box(paint, 0), box(paint, 2), box(glass, 4));
  const leaf = Object.assign(new THREE.Group(), { name: 'door_left_1a' });
  leaf.add(box(glass, 6), box(paint, 6));
  const coupler = Object.assign(new THREE.Group(), { name: 'coupler_front' });
  coupler.add(box(paint, 8), box(paint, 9));
  const lamps = Object.assign(new THREE.Group(), { name: 'door_lamps_left' });
  lamps.add(box(lamp, 10));
  const indicators = Object.assign(new THREE.Group(), { name: 'door_indicators_left' });
  indicators.add(box(lamp, 11));
  // Seats the model already instances (EXT_mesh_gpu_instancing) stay as they are.
  const saloon = Object.assign(new THREE.Group(), { name: 'saloon' });
  saloon.add(Object.assign(new THREE.InstancedMesh(new THREE.BoxGeometry(), paint, 3), { name: 'seats' }));
  car.add(leaf, coupler, box(paint, 12, 'headlight_left'), lamps, indicators, saloon);
  const clip = new THREE.AnimationClip('door_open_left', 1, [new THREE.VectorKeyframeTrack('door_left_1a.position', [0, 1], [0, 0, 0, 1, 0, 0])]);
  return { car, clip };
}

const counts = (batch) => Object.fromEntries(batch.drawn.map((m, i) => [`${m.name}#${i}`, m.count]));
const camera = new THREE.PerspectiveCamera();
const frame = (scene) => {
  scene.updateMatrixWorld(true);
  scene.onBeforeRender(null, scene, camera);
};

test('every shown copy of a car is one instance per merged piece, with its parts where they are', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const batch = batchCar(scene, car, [clip]);
  const a = batch.copy();
  const b = batch.copy();
  scene.add(a, b);
  b.position.x = 50;
  frame(scene);

  // Body: paint (two boxes merged) and glass; coupler: paint; the shut leaves: glass and paint.
  const body = batch.drawn.filter((m) => m.count === 2);
  assert.equal(body.length, 5, `body, coupler and shut leaves are drawn for both copies: ${JSON.stringify(counts(batch))}`);
  assert.equal(batch.drawn.filter((m) => m.count === 0).length, 2, 'the moving leaf pieces are not drawn while the doors rest');

  // The headlight and the lamps stay ordinary meshes on each copy; the lamps are one mesh per side.
  assert.ok(a.getObjectByName('headlight_left').isMesh);
  assert.ok(a.getObjectByName('seats').isInstancedMesh);
  const lampMeshes = [];
  a.getObjectByName('door_lamps_left').traverse((o) => o.isMesh && lampMeshes.push(o));
  assert.equal(lampMeshes.length, 1);
  assert.equal(a.getObjectByName('door_indicators_left').children.length, 0);

  // A copy with its doors moving draws its own leaf, and its leaves leave the shut merge.
  b.userData.doorsAtRest = false;
  frame(scene);
  assert.equal(batch.drawn.filter((m) => m.count === 1).length, 4, 'the shut merge (2 pieces) for a, the leaf (2 pieces) for b');

  // A swung coupler moves its instance; a hidden copy is not drawn.
  a.getObjectByName('coupler_front').rotation.y = 0.3;
  b.visible = false;
  frame(scene);
  const couplerMesh = batch.drawn.find((m, i) => m.count === 1 && a.getObjectByName('coupler_front').children.some((c) => c.userData.batchSlot === i));
  const got = new THREE.Matrix4();
  couplerMesh.getMatrixAt(0, got);
  const want = a.getObjectByName('coupler_front').matrixWorld.elements;
  got.elements.forEach((v, i) => assert.ok(Math.abs(v - want[i]) < 1e-6, `matrix element ${i}`)); // instance matrices are float32
  assert.equal(batch.drawn.filter((m) => m.count === 2).length, 0);
});

test('parts kept apart, and the shut leaves, still show when the rest of the car is hidden, as in the cab view', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const windows = Object.assign(new THREE.Group(), { name: 'windows_left' });
  windows.add(box(new THREE.MeshStandardMaterial({ name: 'side_glass' }), 14));
  car.add(windows);
  const apart = /^(windows_|door_(left|right)_\d|door_leaves_shut)/;
  const batch = batchCar(scene, car, [clip], apart);
  scene.add(car);
  // As car.js does in the cab view: everything else goes into a shell that is hidden.
  const shell = new THREE.Group();
  for (const part of [...car.children]) if (!apart.test(part.name)) shell.add(part);
  car.add(shell);
  shell.visible = false;
  frame(scene);
  const drawn = batch.drawn.filter((m) => m.count > 0).map((m) => m.name).sort();
  assert.deepEqual(drawn, ['car_batch_glass', 'car_batch_paint', 'car_batch_side_glass'], 'the side glass and both materials of the shut leaf, nothing of the body');
});

test('a hidden copy costs no matrices, and is where it belongs the frame it is shown again', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const copy = batchCar(scene, car, [clip]).copy();
  scene.add(copy);
  frame(scene);
  const coupler = copy.getObjectByName('coupler_front');
  copy.visible = false;
  copy.position.x = 50;
  frame(scene);
  assert.equal(coupler.matrixWorld.elements[12], 0, 'left alone while hidden');
  copy.visible = true;
  scene.updateMatrixWorld(); // as the renderer calls it
  assert.equal(coupler.matrixWorld.elements[12], 50);
});

test('a copy with a material of its own is drawn apart, in that material only', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const glass = car.children[2].material;
  const batch = batchCar(scene, car, [clip]);
  const own = glass.clone();
  const copies = [batch.copy(), batch.copy(new Map([[glass, own]])), batch.copy(new Map([[glass, own]]))];
  scene.add(...copies);
  frame(scene);
  const drawnIn = (material) => batch.drawn.filter((m) => m.material === material && m.count).map((m) => m.count);
  assert.deepEqual(drawnIn(glass), [1, 1], 'the body and the shut leaves of the plain copy');
  assert.deepEqual(drawnIn(own), [2, 2], 'the two dressed copies share their own pieces');
  assert.ok(drawnIn(car.getObjectByName('headlight_left').material).every((n) => n === 3), 'the paint is still drawn for all three at once');
});

test('a material of its own keeps the shader switches of the one it copies', () => {
  const shared = new THREE.MeshStandardMaterial();
  shared.defines = { ...shared.defines, DECODE_VIDEO_TEXTURE: '' };
  assert.deepEqual(ownMaterial(shared).defines, shared.defines);
});

test('a batch with no car in sight is still drawn once when it is readied, and then hides again', async () => {
  // scene.js asks the browser for these as soon as it is read (as in car.test.js).
  globalThis.window ??= { location: { search: '' } };
  globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
  const { drawShown } = await import('../src/scene.js');
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const batch = batchCar(scene, car, [clip]);
  const copy = batch.copy();
  copy.visible = false;
  scene.add(copy);
  frame(scene);
  for (const mesh of batch.drawn) {
    assert.ok(!mesh.visible && mesh.count === 0, 'out of sight before');
    let drawn = false;
    drawShown(scene, mesh, () => {
      scene.onBeforeRender(null, scene, camera); // as the renderer calls it
      drawn = mesh.visible && mesh.count > 0;
    });
    assert.ok(drawn, 'drawn');
    assert.ok(!mesh.visible && mesh.count === 0, 'out of sight after');
  }
  copy.visible = true;
  frame(scene);
  assert.ok(batch.drawn.some((mesh) => mesh.count === 1), 'the batch still follows its cars');
});

test('of the meshes that share their geometry and material only one is readied', async () => {
  const { oneOfEach, readyKey } = await import('../src/scene.js');
  const paint = new THREE.MeshStandardMaterial();
  const first = box(paint, 0);
  const copy = first.clone();
  const numbered = first.clone();
  numbered.material = paint.clone(); // a car's own number
  const shaded = first.clone();
  shaded.receiveShadow = true; // another shader
  const seats = new THREE.InstancedMesh(first.geometry, paint, 2); // another shader again
  const walker = () => new THREE.SkinnedMesh(first.geometry, paint); // each with bones of its own
  const walkers = [walker(), walker()];
  assert.deepEqual(oneOfEach([first, copy, numbered, shaded, seats, seats.clone(), ...walkers]), [first, numbered, shaded, seats, ...walkers]);
  const readied = new Set();
  oneOfEach([first], readied);
  assert.equal(readied.size, 0, 'listing a part does not count it as readied: only drawing it does');
  assert.deepEqual(oneOfEach([first, numbered], new Set([readyKey(first)])), [numbered]);
});

test('a shader made again after its mesh was readied is drawn with before it is needed, once', async () => {
  const { withNewShaders } = await import('../src/scene.js');
  const [old, again, other] = [{}, {}, {}];
  const mesh = (...shaders) => ({ shaders });
  const lamp = mesh(again);
  const both = mesh(old, other);
  assert.deepEqual(withNewShaders([mesh(old), lamp, mesh(again), both, mesh()], (m) => m.shaders, new Set([old])), [lamp, both]);
});

test('far from the origin a moving car keeps its shape to a hundredth of a millimetre', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const batch = batchCar(scene, car, [clip]);
  const copy = batch.copy();
  scene.add(copy);
  const far = new THREE.PerspectiveCamera();
  const inBatch = new THREE.Matrix4();
  for (let step = 0; step < 50; step++) {
    copy.position.set(14921.687 + step * 0.0137, 39.41, -20043.893 - step * 0.0211);
    far.position.copy(copy.position).add(new THREE.Vector3(0.5, 2.3, -13.4));
    far.updateMatrixWorld();
    scene.updateMatrixWorld();
    scene.onBeforeRender(null, scene, far);
    const body = batch.drawn.find((m) => m.count === 1);
    body.getMatrixAt(0, inBatch);
    // From the camera to the car, as the graphics card gets it: the batch's place (worked out exactly) and the copy's in it.
    const seen = new THREE.Vector3().setFromMatrixPosition(inBatch).add(new THREE.Vector3().setFromMatrixPosition(body.matrixWorld).sub(far.position));
    assert.ok(seen.distanceTo(copy.position.clone().sub(far.position)) < 1e-5, `step ${step}: ${seen.toArray()}`);
  }
});

test("the car sides are marked as bare steel, which takes a station's light greyer", () => {
  const steel = new THREE.MeshStandardMaterial({ name: 'fotf_livery' });
  const rubber = new THREE.MeshStandardMaterial({ name: 'fotf_rubber' });
  const nose = new THREE.MeshStandardMaterial({ name: 'legacy_nose_paint' });
  const car = new THREE.Group();
  car.add(box(steel, 0), box(rubber, 2), box(nose, 4));
  batchCar(new THREE.Scene(), car, []);
  assert.equal(steel.defines.STEEL, '');
  assert.equal(nose.defines.STEEL, '', "the old cars' white nose, or its foot looks rusty");
  assert.equal(rubber.defines?.STEEL, undefined);
  assert.equal(ownMaterial(steel).defines.STEEL, '', 'and so does a car\'s own copy of it');
});

test("a station's hall runs along the line's track at its nearest stop, level, and a far one is none", () => {
  // A line north-east, climbing: two stations, 1 km apart.
  const track = { stations: [{ s: 0 }, { s: 1000 }], stopPoint: (station) => station.s, at: (s) => [s * 0.6, s * 0.05, -s * 0.8] };
  const along = hallAlong(track, new THREE.Vector3(600 + 5, 60, -800 + 3)); // beside the second stop
  assert.deepEqual(along.map((v) => +v.toFixed(6)), [0.6, 0, -0.8]);
  assert.equal(hallAlong(track, new THREE.Vector3(300, 0, -400)), null, 'half way between, 500 m from either');
});

test('a train at an open-air platform mirrors the sky, not the station picture taken without one', () => {
  assert.equal(trainLightFrom({ inStation: true, daylight: 1, sky: true }), 'sky', 'open air: El Cerrito Plaza, Daly City');
  assert.equal(trainLightFrom({ inStation: true, daylight: 0, sky: true }), 'station', 'underground');
  assert.equal(trainLightFrom({ inStation: true, daylight: 0.5, sky: true }), 'station', 'near a portal, still under cover');
  assert.equal(trainLightFrom({ inStation: false, daylight: 1, sky: true }), 'sky', 'the open line');
  assert.equal(trainLightFrom({ inStation: false, daylight: 0, sky: true }), 'sky', 'a tunnel goes by the scene intensity, as before');
  assert.equal(trainLightFrom({ inStation: true, daylight: 1, sky: false }), 'station', 'the sky not loaded yet');
  assert.equal(trainLightFrom({ inStation: false, daylight: 1, sky: false }), 'dark');
  assert.equal(trainLightFrom({ inStation: true, daylight: 1, sky: true, roofed: true }), 'station', 'SFO: a closed hall in the open air');
});

test('a copy made after the player\'s own car was changed for the cab view still shows its whole body', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const apart = /^(door_(left|right)_\d|door_leaves_shut)/;
  const batch = batchCar(scene, car, [clip], apart);
  const early = batch.copy(); // as the player's own last car is made
  // As car.js does with the player's lead car: its outside goes into a shell, hidden in the cab view, and the
  // saloon's panes are added for a seat (saloonGlass.js).
  const shell = Object.assign(new THREE.Group(), { name: 'exterior_shell' });
  for (const part of [...car.children]) if (!apart.test(part.name)) shell.add(part);
  car.add(shell, Object.assign(new THREE.Group(), { name: 'saloon_glass' }));
  shell.visible = false;
  const late = batch.copy(); // as another train's cab car is made, whenever it comes
  assert.equal(late.getObjectByName('saloon_glass'), undefined, 'none of the player\'s own panes');
  const drawnWith = (shown) => {
    for (const copy of [early, late]) copy.visible = copy === shown;
    frame(scene);
    return counts(batch);
  };
  scene.add(early, late);
  const whole = drawnWith(early);
  assert.ok(Object.values(whole).some((n) => n > 0));
  assert.deepEqual(drawnWith(late), whole);
});

test("the restore draws the cab's and the saloon's pictures again", () => {
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  const restored = game.slice(game.indexOf("'webglcontextrestored'"), game.indexOf('streetLamps?.stale()'));
  assert.match(restored, /photographTrain\(\)/, 'the cab and saloon pictures, once the scenery is back');
  assert.equal(game.match(/car\?\.mirrorCab\(renderer\)/g).length, 1, 'taken in one place, at loading and after a restore');
});

test('the light round the doors and the black trim, laid on the body, are drawn over it and not through it', () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const halo = new THREE.MeshStandardMaterial({ name: 'fotf_door_halo_left' });
  const trim = new THREE.MeshStandardMaterial({ name: 'fotf_black_trim' });
  const lamp = new THREE.MeshStandardMaterial({ name: 'fotf_emit_marker' }); // black trim lies 8 mm behind it
  const paint = car.children[0].material;
  car.add(box(halo, 3, 'door_halo_left'), box(trim, 4), box(lamp, 5, 'marker_bar'));
  batchCar(scene, car, [clip]);
  for (const m of [halo, trim, lamp]) assert.ok(m.polygonOffset && m.polygonOffsetFactor < 0 && m.polygonOffsetUnits < 0, `${m.name} is drawn toward the eye`);
  assert.ok(lamp.polygonOffsetUnits < trim.polygonOffsetUnits, 'the lamp is drawn over the trim');
  assert.ok('THIN_LAMP' in lamp.defines, 'and at least a pixel tall (trainLights.js)');
  assert.equal(paint.polygonOffset, false, 'the body itself stays where it is');
});

test("the door lamps' red on the paint is weaker by day", () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const halo = new THREE.MeshStandardMaterial({ name: 'fotf_door_halo' });
  car.add(box(halo, 3, 'door_halo_left'));
  batchCar(scene, car, [clip]);
  assert.ok('LAMP_ON_PAINT' in halo.defines);
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /#ifdef LAMP_ON_PAINT\s+diffuseColor\.a \*= 1\.0 - 0\.\d+ \* sunHere \* hour\.x;/, 'by day in the open only');
});

test("the saloon's lamps shine on both trains' floors", () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const named = (name) => new THREE.MeshStandardMaterial({ name });
  const [fotf, legacy, seats] = ['fotf_saloon_lit_saloon_body', 'legacy_saloon_lit_saloon_body', 'legacy_saloon_lit_seats_row'].map(named);
  car.add(box(fotf, 3), box(legacy, 4), box(seats, 5));
  batchCar(scene, car, [clip]);
  assert.match(fotf.defines.FLOOR_LAMPS, /^vec3\(/);
  assert.match(legacy.defines.FLOOR_LAMPS, /^vec3\(/);
  assert.notEqual(fotf.defines.FLOOR_LAMPS, legacy.defines.FLOOR_LAMPS, "each train's own lamps");
  assert.equal(seats.defines.FLOOR_LAMPS, undefined, 'the seats have no floor');
  assert.match(THREE.ShaderChunk.emissivemap_fragment, /#ifdef FLOOR_LAMPS\s+if \( saloonLook\.x > 0\.5 && vInCar\.y < 1\.005 /, 'the floor alone');
});

test("the black sheet behind the C car's front doors stays behind them", () => {
  const scene = new THREE.Scene();
  const { car, clip } = model();
  const trim = new THREE.MeshStandardMaterial({ name: 'legacy_black_trim' });
  const doors = Object.assign(new THREE.Group(), { name: 'nose_doors' });
  doors.add(box(trim, 3));
  car.add(doors, box(trim, 4));
  const { drawn } = batchCar(scene, car, [clip]);
  const named = (name) => drawn.map((mesh) => mesh.material).find((m) => m.name === name);
  assert.equal(named('legacy_nose_door_gap').polygonOffset, false, 'the sheet keeps its place');
  assert.ok(named('legacy_black_trim').polygonOffset, 'the rest of the trim is still drawn toward the eye');
});

test('the legacy destination sign is drawn toward the eye as far as the black box behind it, so the box does not cover its letters from the side', () => {
  const { car, clip } = model();
  const [sign, trim] = ['legacy_destination_sign', 'legacy_black_trim'].map((name) => new THREE.MeshStandardMaterial({ name }));
  car.add(box(sign, 3), box(trim, 4));
  batchCar(new THREE.Scene(), car, [clip]);
  assert.ok(trim.polygonOffset);
  for (const key of ['polygonOffset', 'polygonOffsetFactor', 'polygonOffsetUnits']) assert.equal(sign[key], trim[key], key);
  assert.ok(ownMaterial(sign).polygonOffset, "another train's own copy too");
});

test("both trains' own panes leave the mark of the floor behind them, and the rest of the car mixes in as before (placeLight.js keepMarks)", () => {
  const see = (name, roughness) => new THREE.MeshStandardMaterial({ name, transparent: true, roughness });
  const panes = ['fotf', 'legacy'].flatMap((train) => ['side', 'door', 'clear'].map((kind) => see(`${train}_glass_${kind}`, 0.05)));
  const others = [see('fotf_door_halo', 1), new THREE.MeshStandardMaterial({ name: 'paint' })];
  const car = new THREE.Group();
  [...panes, ...others].forEach((material, i) => car.add(box(material, i)));
  batchCar(new THREE.Scene(), car, []);
  for (const pane of panes) {
    assert.deepEqual([pane.blending, pane.blendSrc, pane.blendDst, pane.blendSrcAlpha, pane.blendDstAlpha], [THREE.CustomBlending, THREE.SrcAlphaFactor, THREE.OneMinusSrcAlphaFactor, THREE.ZeroFactor, THREE.OneFactor], pane.name);
  }
  for (const material of others) assert.equal(material.blending, THREE.NormalBlending, material.name);
});
