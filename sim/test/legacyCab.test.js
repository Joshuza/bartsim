// Tests for the legacy A car's console (src/legacyCab.js), without a browser.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { displayState } from '../src/cabDisplays.js';
import { MPH } from '../src/config.js';
import { consoleOf, consoleState, createLegacyCabDisplays } from '../src/legacyCab.js';
import { LAMPS } from '../src/legacyCabLamps.js';
import { LAMPS_C } from '../src/legacyCabLampsC.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

const rolling = {
  actualMph: 42.4, commandMph: 50, frictionBrake: false, electricBrake: false, emergency: false, zeroSpeed: false, doors: 'closed', mode: 'Automatic',
};
const show = (changes) => consoleState({ ...rolling, ...changes });

test('the digits show two figures each, the command beside the speed', () => {
  assert.equal(show({}).command, '50');
  assert.equal(show({}).actual, '42');
  assert.equal(show({ commandMph: 6, actualMph: 1.6 }).command, '06');
  assert.equal(show({ commandMph: 6, actualMph: 1.6 }).actual, '02');
});

test('without a speed command the red digits are two bars and the code lamps are out', () => {
  const shown = show({ commandMph: null });
  assert.equal(shown.command, '--');
  assert.equal(shown.leds, false);
});

test('the code lamps are out at a command of zero', () => {
  assert.equal(show({ commandMph: 0 }).leds, false);
  assert.equal(show({ commandMph: 18 }).leds, true);
});

test('BRK 2 is lit only while every brake is off, BRK 3 always but in an emergency stop', () => {
  assert.deepEqual(show({}).lamps, ['brk2', 'brk3']);
  assert.deepEqual(show({ electricBrake: true }).lamps, ['brk3']);
  assert.deepEqual(show({ frictionBrake: true }).lamps, ['brk3']);
  assert.deepEqual(show({ emergency: true }).lamps, ['brake_on']);
});

test('BRAKE ON lights for the last two miles per hour of a stop', () => {
  assert.deepEqual(show({ frictionBrake: true, actualMph: 6 }).lamps, ['brk3']);
  assert.deepEqual(show({ frictionBrake: true, actualMph: 1.8 }).lamps, ['brk3', 'brake_on']);
});

test('standing with the doors open lights BRAKE ON and DOOR OPEN', () => {
  assert.deepEqual(show({ actualMph: 0, zeroSpeed: true, doors: 'open' }).lamps, ['brk3', 'brake_on', 'door_open']);
});

test('the lamp beside the big knob names the mode: AUTOMATIC, or ROAD MAN for a hand-driven train', () => {
  assert.equal(show({}).mode, 0);
  assert.equal(show({ mode: 'Manual' }).mode, 1);
});

test('no lamp for a fault is ever lit', () => {
  const faults = ['friction_brake', 'dynamic_brake', 'propulsion', 'bypass', 'cut_out', 'auxiliaries'];
  for (const electricBrake of [true, false]) {
    for (const emergency of [true, false]) {
      for (const lamp of show({ electricBrake, emergency }).lamps) assert.ok(!faults.includes(lamp) && lamp in LAMPS.caps, lamp);
    }
  }
});

test("only a C car's own mark picks the C car's console", () => {
  assert.equal(consoleOf('c').lamps, LAMPS_C);
  assert.equal(consoleOf(undefined).lamps, LAMPS);
});

test('the C car has every lamp of the A car, each with words to light, inside the panel and clear of its neighbours', () => {
  const [wide, high] = LAMPS_C.panel.mm;
  const boxes = Object.entries(LAMPS_C.caps);
  for (const name of Object.keys(LAMPS.caps).filter((key) => !key.startsWith('blank'))) {
    assert.ok(name in LAMPS_C.caps && LAMPS_C.words[name], name);
  }
  for (const [name, [x0, y0, x1, y1]] of boxes) {
    assert.ok(x0 >= 0 && y0 >= 0 && x1 <= wide && y1 <= high, name);
    for (const [other, [a, b, c, d]] of boxes) assert.ok(other === name || x1 <= a || c <= x0 || y1 <= b || d <= y0, `${name} over ${other}`);
  }
});

test('the two consoles share the size of the panel and the travel of the handle', () => {
  assert.deepEqual(LAMPS_C.panel, LAMPS.panel);
  assert.deepEqual(LAMPS_C.handle_m, LAMPS.handle_m);
});

test('a real run feeds the console', () => {
  // Arrange: a straight line with two stations
  const points = Array.from({ length: 1501 }, (_, k) => [2 * k, 2 * k, 0, 0]);
  const station = (name, start) => ({
    name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'both',
  });
  const track = createTrack({ points, stations: [station('Alpha', 0), station('Bravo', 2500)], speed_limits: [] });
  const run = createRun(track, { operation: 'manual' });
  run.phase = 'running';
  run.train.v = 30 * MPH;

  // Act
  const shown = consoleState(displayState(run, track, new Date(0), []));

  // Assert
  assert.equal(shown.actual, '30');
  assert.match(shown.command, /^(\d\d|--)$/);
});

test('a new speed sends the lamps to the graphics card, and the red film under the mode label only with a new mode', () => {
  const points = Array.from({ length: 1501 }, (_, k) => [2 * k, 2 * k, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'both' });
  const track = createTrack({ points, stations: [station('Alpha', 0), station('Bravo', 2500)], speed_limits: [] });
  const run = createRun(track, { operation: 'manual' });
  run.phase = 'running';
  const cab = new THREE.Group();
  const skin = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial());
  Object.assign(skin, { name: 'cab_lamps', userData: { console: 'c' } });
  cab.add(skin);
  const ctx = new Proxy({}, { get: () => () => ({ addColorStop() {} }), set: () => true });
  const before = globalThis.document;
  globalThis.document = { createElement: () => ({ getContext: () => ctx }) };
  try {
    const displays = createLegacyCabDisplays(cab, track);
    const sent = () => [skin.material.map.version, skin.children[0].material.map.version];
    const seen = [20, 30].map((mph) => {
      run.train.v = mph * MPH;
      displays.update(run);
      return sent();
    });
    assert.deepEqual(seen, [[2, 2], [3, 2]]); // a new canvas counts one already
    run.mode = 'auto';
    displays.update(run);
    assert.deepEqual(sent(), [4, 3]);
  } finally {
    globalThis.document = before;
  }
});
