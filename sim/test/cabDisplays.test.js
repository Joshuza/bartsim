// Tests for what the cab screens show (src/cabDisplays.js), without a browser.
// Run with: npm test
import { fitFotfDisplayPair, flattenFotfDisplayMount } from '../src/fotfDisplayMount.js';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { createCabDisplays, displayState } from '../src/cabDisplays.js';
import { MPH } from '../src/config.js';
import { createRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

// A straight 3 km line with two stations and one 50 km/h zone. Data, not geometry.
function straightTrack() {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({
    name,
    gtfs_stop_id: name,
    s_center: start + 107,
    s_platform_start: start,
    s_platform_end: start + 214,
    platform_side: 'both',
  });
  return createTrack({
    points,
    stations: [station('Alpha', 0), station('Bravo', 2500)],
    speed_limits: [{ s0: 1000, s1: 1200, kmh: 50, source: 'default' }],
  });
}

test('the screens show the speed to a tenth, the requested acceleration, next station and distance to its mark', () => {
  // Arrange
  const track = straightTrack();
  const run = createRun(track, { limits: false, operation: 'manual' });
  run.phase = 'running';
  run.train.s = track.stopPoint(track.stations[1]) - 200;
  run.train.v = 42.44 * MPH;
  run.train.handle = -3;

  // Act
  const state = displayState(run, track);

  // Assert
  assert.equal(state.speedMph, 42);
  assert.equal(state.actualMph, 42.4);
  assert.equal(state.commandMph, null, 'no speed command is shown while protection is off in manual');
  assert.equal(state.operMph, null, 'no operating speed while the operator drives');
  assert.equal(state.mode, 'Manual');
  assert.equal(state.nextName, 'Bravo');
  assert.equal(state.stopFt, 656.2, '200 m is 656.2 ft, as the screen counts it');
  assert.equal(state.previousName, 'Alpha');
  assert.equal(state.requested, -0.6, 'brake 3 of 5 shows as a request to slow');
  assert.equal(state.requestedMphps, -1.8, 'brake 3 of 5 is 0.6 of the 3.0 mph/s service brake');
  assert.equal(state.berthed, false);
  assert.deepEqual(state.health, { text: 'NORMAL', lit: 'off' });
});

test('with limits on the cab speed command is shown, and an emergency brake overrides the handle', () => {
  const track = straightTrack();
  const run = createRun(track, { limits: true });
  run.phase = 'running';
  run.train.s = 1100;
  run.train.emergency = true;
  run.train.handle = 2;

  const state = displayState(run, track);

  assert.equal(state.commandMph, run.speedCommandMph);
  assert.equal(state.alarm, true);
  assert.deepEqual(state.health, { text: 'EMERG BRAKE', lit: 'fault' }, 'VATC Health names the brake that acted');
});

test('in automatic the screens show the mode, the speed command and the speed it runs to', () => {
  const track = straightTrack();
  const run = createRun(track, { limits: false, mode: 'auto' });
  run.phase = 'running';
  run.train.autoDemand = 0.6;

  const state = displayState(run, track);

  assert.equal(state.mode, 'Automatic');
  assert.equal(state.commandMph, run.speedCommandMph);
  assert.equal(state.requestedMphps, 1.9, 'full power is 3.2 mph/s, so 0.6 of it is 1.9');
  assert.equal(state.operMph, Math.round((run.ato.target / MPH) * 10) / 10, 'Oper. is the speed the automatic operation runs to');
});

test('the operating screen shows the cars, the open doors and the brakes, and the clock reads as on the train', () => {
  const track = straightTrack();
  const run = createRun(track, { limits: true });
  run.phase = 'dwell';
  run.doors = 'open';
  run.train.v = 0;
  run.train.brakeFriction = 1;
  run.train.brakeElectric = 0;

  const state = displayState(run, track, new Date(2026, 11, 5, 14, 7), [3195, 4001]);

  assert.deepEqual(state.clock, { date: '12-05-2026', time: '2:07 PM' });
  assert.equal(state.doorSide, 'both', 'a platform on each side opens both');
  assert.equal(state.zeroSpeed, true);
  assert.equal(state.frictionBrake, true);
  assert.equal(state.electricBrake, false);
  assert.equal(state.cars[0], 3195);
  assert.equal(state.cars[2], null, 'a car without a number yet');
  assert.equal(state.limitMph, Math.round(track.limitAt(run.train.s) / MPH));
});

test('standing at the platform the train is berthed, released once the dwell is up, and the doors show on the open side', () => {
  const track = straightTrack();
  const run = { ...createRun(track), phase: 'dwell', doors: 'open', phaseTime: 20, operation: 'semi', target: 1 };
  const state = displayState(run, track);
  assert.equal(state.berthed, true);
  assert.equal(state.stationRelease, false, 'not released while dwell is left');
  assert.equal(state.doorSide, 'both');
  assert.equal(displayState({ ...run, phaseTime: 4 }, track).stationRelease, true, 'released once the dwell is up');
  assert.equal(displayState({ ...run, phase: 'running', doors: 'closed' }, track).berthed, false);
});

test('the operating screen names the trip\'s own destination, never the default service', () => {
  const track = straightTrack();
  for (const service of [{ line: 'Red', destination: 'Millbrae' }, { line: 'Yellow', destination: 'SFO Airport' }]) {
    const run = createRun(track, { operation: 'auto', service });
    const state = displayState(run, track);
    assert.equal(state.destination, service.destination);
  }
});

test('VATC Health reads NORMAL until a protection acts, then names the worst one', () => {
  const track = straightTrack();
  const run = { ...createRun(track, { limits: true }), phase: 'running' };
  assert.deepEqual(displayState({ ...run, overspeed: true }, track).health, { text: 'OVERSPEED', lit: 'warn' });
  const penalty = { ...run, overspeed: true, train: { ...run.train, penalty: true } };
  assert.deepEqual(displayState(penalty, track).health, { text: 'PENALTY', lit: 'fault' });
});

test('at the last stop the screens show that station, its open doors and the berthed train', () => {
  const points = Array.from({ length: 2001 }, (_, i) => [2 * i, 2 * i, 0, 0]);
  const at = (name, start, platform_side) => ({ name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side });
  const track = createTrack({ points, stations: [at('Alpha', 0, 'left'), at('Bravo', 1500, 'right'), at('Charlie', 3000, 'left')], speed_limits: [] });
  const run = { ...createRun(track), phase: 'finished', doors: 'open', target: 3 };
  run.train.s = track.stopPoint(track.stations[2]);

  const state = displayState(run, track);

  assert.equal(state.doorSide, 'left', "Charlie's side, not Bravo's");
  assert.equal(state.berthed, true);
  assert.equal(state.previousName, 'Charlie', 'as at any platform: the stop it stands at');
  assert.equal(state.nextName, 'Last stop');
  assert.equal(displayState({ ...run, doors: 'closed' }, track).berthed, false, 'it ran through and stands past the platform');
});

/** The words on the cab's screens, drawn on a canvas that only writes down its text. */
function wordsOnScreens(run, track) {
  const words = [];
  const pen = new Proxy({ createLinearGradient: () => ({ addColorStop() {} }) }, { get: (target, name) => (target[name] ?? (name === 'measureText' ? () => ({ width: 10 }) : name === 'fillText' ? (text) => words.push(String(text)) : () => {})), set: () => true });
  const cab = new THREE.Group();
  for (const name of ['cab_display_main', 'cab_display_side']) cab.add(Object.assign(new THREE.Mesh(), { name }));
  globalThis.document = { createElement: () => ({ getContext: () => pen }) };
  try {
    createCabDisplays(cab, track).update(run);
  } finally {
    delete globalThis.document;
  }
  return words;
}

test("the cab's screens show the trip's clock, whatever the computer's own clock says", () => {
  const track = straightTrack();
  const run = createRun(track, { limits: true });
  run.clock = 95;
  for (const [startS, shown] of [[23 * 3600, '11:01 PM'], [6.5 * 3600, '6:31 AM'], [15 * 3600, '3:01 PM']]) {
    run.timeOfDayS = startS + run.clock; // as game.js sets it from the trip's departure
    assert.equal(wordsOnScreens(run, track).filter((word) => word.includes(shown)).length, 2, `${shown} on both screens`);
  }
});

test("the sky and the cab's screens read the same clock", () => {
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.match(game, /environment\.update\([^;]*, run\.timeOfDayS[,)]/);
  // Set on every frame, and on every tick of a hidden tab, each time from the one clock.
  for (const [, from] of game.matchAll(/timeOfDayS = ([^;]*);/g)) assert.equal(from, 'clockOfDay(run, departureS())');
});

test('the VATC screen redraws its moving numbers at most 10 times a second, and a door or alarm at once', () => {
  const track = straightTrack();
  const run = createRun(track, { limits: false, operation: 'manual' });
  run.phase = 'running';
  run.train.v = 20;
  let draws = 0;
  const pen = new Proxy({ createLinearGradient: () => ({ addColorStop() {} }) }, { get: (target, name) => (target[name] ?? (name === 'measureText' ? () => ({ width: 10 }) : name === 'fillRect' ? () => (draws += 1) : () => {})), set: () => true });
  const cab = new THREE.Group();
  cab.add(Object.assign(new THREE.Mesh(), { name: 'cab_display_main' }));
  globalThis.document = { createElement: () => ({ getContext: () => pen }) };
  try {
    const displays = createCabDisplays(cab, track);
    const frames = [];
    for (let frame = 0; frame < 60; frame += 1) { // a second at 60 frames a second, 0.33 m a frame
      run.train.s = 1500 + frame / 3;
      const before = draws;
      displays.update(run, frame * 1000 / 60);
      frames.push(draws > before);
    }
    const drawn = frames.filter(Boolean).length;
    assert.ok(drawn >= 9 && drawn <= 11, `${drawn} redraws in a second`);
    const before = draws;
    run.overspeed = true;
    displays.update(run, 60 * 1000 / 60 + 1);
    assert.ok(draws > before, 'the alarm shows on the next frame');
  } finally {
    delete globalThis.document;
  }
});


test('the older D-car export puts both screens and the right bezel on the same dash plane', () => {
  const cab = new THREE.Group();
  cab.position.set(10, 1, 20);
  const pivot = new THREE.Vector3(-1.04, 0, -0.5);
  const turn = new THREE.Matrix4().makeRotationY(-Math.PI / 12);
  const mount = new THREE.Matrix4().makeTranslation(...pivot).multiply(turn).multiply(new THREE.Matrix4().makeTranslation(...pivot.clone().negate()));
  const screen = (name, x) => {
    const geometry = new THREE.PlaneGeometry(0.24, 0.18).rotateX(0.4).translate(x, 1.9, -0.38);
    return Object.assign(new THREE.Mesh(geometry), { name });
  };
  const main = screen('cab_display_main', -0.84);
  const side = screen('cab_display_side', -1.205);
  const bezel = screen('cab_body', -1.205);
  const expected = side.geometry.attributes.position.clone();
  for (const part of [side, bezel]) part.geometry.applyMatrix4(mount);
  cab.add(main, side, bezel);

  flattenFotfDisplayMount(cab);
  const { position, normal } = side.geometry.attributes;
  for (let i = 0; i < position.count; i++) {
    const xyz = (attribute) => new THREE.Vector3().fromBufferAttribute(attribute, i);
    assert.ok(xyz(position).distanceTo(xyz(expected)) < 1e-6);
    assert.ok(xyz(position).distanceTo(xyz(bezel.geometry.attributes.position)) < 1e-6);
    assert.ok(xyz(normal).dot(xyz(main.geometry.attributes.normal)) > 0.99999);
  }
  flattenFotfDisplayMount(cab);
  assert.equal(side.geometry.attributes.position, position, 'a flat mount is left alone on subsequent calls');

  fitFotfDisplayPair(cab);
  const first = main.geometry.boundingBox;
  const second = side.geometry.boundingBox;
  const size = (box) => box.getSize(new THREE.Vector3());
  assert.ok(Math.abs(size(first).x - 0.345) < 1e-6, 'the speed display is wider than the original');
  assert.ok(size(first).distanceTo(size(second)) < 1e-6, 'both displays are the same size');
  assert.ok(Math.abs(first.min.y - second.min.y) < 1e-6, 'the bottom edges line up');
  assert.ok(second.max.x < first.min.x, 'there is a gap between the screens');
  fitFotfDisplayPair(cab);
  assert.equal(cab.children.filter((part) => part.name === 'cab_display_fascia').length, 1);
});
