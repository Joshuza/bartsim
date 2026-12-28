// The signal past Daly City's platform is red while our train stands there and green as it leaves.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { createStartSignals } from '../src/startSignals.js';

const lens = (name, emissive, emissiveIntensity) =>
  new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ name, color: emissive, emissive, emissiveIntensity }));

function loaded() {
  const root = new THREE.Group(), head = new THREE.Group();
  head.name = 'track_signal_daly_city_north';
  head.position.set(100, 5, 0);
  const upper = lens('signal_top_lens', 0x000000, 1), lower = lens('signal_green', 0x00ff66, 9);
  root.add(head.add(upper, lower));
  root.updateMatrixWorld(true);
  return { root, upper: upper.material, lower: lower.material };
}

const lit = (m) => m.emissive.r + m.emissive.g + m.emissive.b > 0.5 && m.emissiveIntensity > 1;

test('red at the stop, green when the doors close and once the train is gone', () => {
  const { root, upper, lower } = loaded(), signals = createStartSignals();
  const front = [74, 0, 0];
  signals.adopt(root);
  assert.deepEqual([lit(upper), lit(lower)], [false, true], 'green as modelled');
  signals.update({ phase: 'dwell' }, front);
  assert.deepEqual([lit(upper), lit(lower)], [true, false]);
  assert.ok(upper.emissive.r > 0.9 && upper.emissive.g < 0.2, 'and the lit one is red');
  signals.update({ phase: 'doors_closing' }, front);
  assert.deepEqual([lit(upper), lit(lower)], [false, true]);
  signals.update({ phase: 'dwell' }, [-900, 0, 0]);
  assert.deepEqual([lit(upper), lit(lower)], [false, true], 'a stop at the next station leaves it green');
});

test('nothing loaded, nothing done; and the live model has the top and the green lens', () => {
  const signals = createStartSignals();
  signals.adopt(new THREE.Group());
  signals.update({ phase: 'dwell' }, [0, 0, 0]);
  const glb = readFileSync(new URL('../../assets/sf/track_signal_daly_city_north.glb', import.meta.url));
  const names = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12))).materials.map((m) => m.name);
  assert.ok(names.includes('signal_top_lens') && names.includes('signal_green'));
});
