// The rain on the cab's glass as the train leaves its first station: the run's clock starts again at 0 there, and the drops
// must not follow it, or all of them are swapped for new ones in one frame.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { createCabRain } from '../src/cabRain.js';
import { closeDoors } from '../src/operation.js';
import { PLACE } from '../src/placeLight.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const car = read('../src/car.js');
const STEP_S = 1 / 30;
const FLOATS_A_DROP = 9;
const SEED_AT = 3;

test('the drops stay on the windscreen as the train leaves', () => {
  const passed = car.match(/cabRain\.update\(run\.train\.v, ([^;]+)\);/)[1];
  const clockOf = new Function('run', `return ${passed};`);
  const pane = new THREE.Mesh(new THREE.PlaneGeometry(0.7, 0.9, 4, 4));
  pane.name = 'windshield_glass_right';
  pane.matrix.makeTranslation(-0.9, 2.27, -0.1);
  const glass = new THREE.Group().add(pane);
  const rain = createCabRain(new THREE.MeshStandardMaterial(), null, new THREE.Group(), glass);
  const { geometry } = glass.children.find((child) => child.name === 'cab_drops');
  const drops = () => {
    const { array } = geometry.attributes.place.data;
    return new Set(Array.from({ length: geometry.instanceCount }, (_, i) => array[i * FLOATS_A_DROP + SEED_AT]));
  };
  PLACE.weather[1] = 1;
  PLACE.wiper.set([0, 0, 1, 0]);

  const track = createTrack(JSON.parse(read('../../assets/sf/centerline_red.json')));
  const run = createRun(track, { operation: 'semi' });
  const step = () => {
    const phase = run.phase;
    stepRun(run, track, STEP_S);
    rain.update(run.train.v, clockOf(run));
    return phase !== 'running' && run.phase === 'running';
  };
  for (let t = 0; t < 5; t += STEP_S) step();
  closeDoors(run);
  let before = drops();
  for (let t = 0; t < 60; t += STEP_S) {
    const left = step();
    const now = drops();
    if (left) {
      const kept = [...before].filter((seed) => now.has(seed)).length / before.size;
      assert.ok(before.size > 1000 && kept > 0.8, `${Math.round(kept * 100)}% of ${before.size} drops stayed`);
      return;
    }
    before = now;
  }
  assert.fail('the train did not leave');
});

test('the side windows get the same clock as the windscreen', () => {
  const clocks = [...car.matchAll(/(?:cabRain|carRain)\.update\(([^;]+)\);/g)].map((m) => m[1]);
  assert.ok(clocks.length >= 2 && clocks.every((given) => given.includes('run.waitedS + run.clock')), clocks.join(' | '));
});
