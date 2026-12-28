// The operator's controls follow the game (src/cabControls.js), in the cars that are installed.
// Run with: cd sim && node --test test-models/cabControls.test.js
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { closeSync, openSync, readSync } from 'node:fs';
import { test } from 'node:test';
import { Object3D } from 'three';
import { CONTROLS, createCabControls, handleOffset } from '../src/cabControls.js';
import { HANDLE_NOTCHES } from '../src/config.js';

const ROOT = new URL('../../', import.meta.url).pathname;
const SLOT = { stop: -0.03, run: 0.02 };

/** A run that stands still in automatic operation, but for the changes. */
const runWith = ({ train = {}, ...changes } = {}) => ({
  mode: 'auto', operation: 'semi', doors: 'closed', clock: 0, waitedS: 0, ...changes, train: { handle: 0, lever: 0, emergency: false, ...train },
});

/** A cab with every control, each at a place of its own on a tilted desk. */
function cabWithAll() {
  const cab = new Object3D();
  [...Object.keys(CONTROLS), 'cab_handle'].forEach((name, k) => {
    const node = new Object3D();
    Object.assign(node, { name, userData: name === 'cab_mode' ? { road: 1.5 } : name === 'cab_handle' ? SLOT : { press: 0.003 } });
    node.position.set(k, 1, 0);
    node.rotation.x = 0.4;
    cab.add(node);
  });
  return cab;
}

const lowered = (cab, name) => (1 - cab.getObjectByName(name).position.y) / Math.cos(0.4);

test('each control answers its own state of the game and no other', () => {
  const pressed = (changes) => Object.keys(CONTROLS).filter((name) => CONTROLS[name](runWith(changes)));
  assert.deepEqual(pressed(), []);
  assert.deepEqual(pressed({ mode: 'manual', operation: 'manual' }), ['cab_mode']);
  assert.deepEqual(pressed({ train: { emergency: true } }), ['cab_stop']);
  assert.deepEqual(pressed({ airHornHeld: true }), ['cab_air_horn']);
  assert.deepEqual(pressed({ hornHeld: true }), ['cab_electric_horn']);
  assert.deepEqual(pressed({ doors: 'closing' }), ['cab_door_close']);
  assert.deepEqual(pressed({ doors: 'opening' }), [], 'semi-automatic: the train opens them');
  assert.deepEqual(pressed({ doors: 'closing', operation: 'auto' }), [], 'automatic: the train closes them');
  assert.deepEqual(pressed({ doors: 'opening', mode: 'manual', operation: 'manual' }), ['cab_mode', 'cab_door_open']);
});

test('the handle stays at NEUTRAL while the train drives itself, and pushes away to brake', () => {
  assert.equal(handleOffset(HANDLE_NOTCHES, true, SLOT), 0);
  assert.equal(handleOffset(HANDLE_NOTCHES, false, SLOT), SLOT.run);
  assert.equal(handleOffset(-HANDLE_NOTCHES, false, SLOT), SLOT.stop);
  assert.equal(handleOffset(-99, false, SLOT), SLOT.stop);
});

test('on the first frame everything is where it belongs, and after a restart again', () => {
  const cab = cabWithAll();
  const controls = createCabControls(cab);
  controls.update(runWith({ clock: 80, hornHeld: true, train: { emergency: true } }));
  assert.ok(Math.abs(lowered(cab, 'cab_stop') - 0.003) < 1e-9);
  controls.update(runWith({ clock: 0 }));
  for (const name of ['cab_stop', 'cab_electric_horn']) assert.ok(Math.abs(lowered(cab, name)) < 1e-9, name);
});

test('a button goes down smoothly within a quarter of a second, at 20 frames a second and at 120', () => {
  for (const fps of [20, 120]) {
    const cab = cabWithAll();
    const controls = createCabControls(cab);
    controls.update(runWith());
    let was = 0;
    for (let frame = 1; frame <= fps / 4; frame++) {
      controls.update(runWith({ clock: frame / fps, airHornHeld: true }));
      const now = lowered(cab, 'cab_air_horn');
      assert.ok(now >= was - 1e-12 && now <= 0.003 + 1e-9);
      if (frame === 1) assert.ok(now > 0 && now < 0.0025);
      was = now;
    }
    assert.ok(was > 0.0029, `${fps} frames a second`);
  }
});

test('while the game is paused nothing moves', () => {
  const cab = cabWithAll();
  const controls = createCabControls(cab);
  controls.update(runWith({ clock: 5 }));
  controls.update(runWith({ clock: 5, hornHeld: true }));
  assert.equal(lowered(cab, 'cab_electric_horn'), 0);
});

/** The nodes of a model by name, from the head of its file. */
function nodesOf(path) {
  const file = openSync(ROOT + path, 'r');
  try {
    const start = Buffer.alloc(20);
    readSync(file, start, 0, 20, 0);
    const text = Buffer.alloc(start.readUInt32LE(12));
    readSync(file, text, 0, text.length, 20);
    return new Map(JSON.parse(text).nodes.map((n) => [n.name, n]));
  } finally { closeSync(file); }
}

const HAVE = {
  fotf_d_car: ['cab_mode', 'cab_stop', 'cab_air_horn', 'cab_electric_horn', 'cab_door_close', 'cab_handle'],
  legacy_a_car: ['cab_mode', 'cab_stop', 'cab_air_horn', 'cab_electric_horn', 'cab_door_open', 'cab_door_close', 'cab_handle'],
  legacy_c_car: ['cab_mode', 'cab_stop', 'cab_air_horn', 'cab_electric_horn', 'cab_handle'],
};
for (const [car, names] of Object.entries(HAVE)) {
  test(`${car} has its controls as nodes, and each says how far it goes`, () => {
    for (const copy of ['glb', 'web.glb']) {
      const nodes = nodesOf(`assets/train/${car}.${copy}`);
      for (const name of names) assert.ok(nodes.has(name), `${name} in ${copy}`);
      for (const name of names.filter((n) => n in CONTROLS)) assert.ok(nodes.get(name).extras?.press > 0 || nodes.get(name).extras?.road > 0, `${name} in ${copy}`);
    }
  });
}

test('every label of the D car\'s desk is whole on the plate and meets no control', () => {
  const out = execFileSync('python3', ['-c', 'import sys; sys.path.insert(0, sys.argv[1]); import fotf_d_cab_desk as d; print("; ".join(d.faults()))', `${ROOT}blender`], { encoding: 'utf8' });
  assert.equal(out.trim(), '');
});
