import assert from 'node:assert/strict';
import { test } from 'node:test';
import { polesOf } from '../src/streetSignals.js';
import { ROUND_S, lampAt, timesOf } from '../src/trafficSignals.js';

const crossing = { lights: true, turns: 2, offsetS: 33.3 };
const [pole] = polesOf({ crossings: [crossing], signals: [[100, 200, 300, 90, 0, 0, 1]] });

test('a pole stands where the file says, its lamps toward the cars that come to it', () => {
  assert.deepEqual(pole.position.toArray(), [10, 3, -20]);
  const e = pole.matrix.elements; // its x axis is the way those cars drive: north, which is -z
  assert.ok(Math.abs(e[0]) < 1e-9 && Math.abs(e[2] + 1) < 1e-9);
});

test('the lamps change when the cars are told they do', () => {
  const [green, yellowAfter, redAfter] = pole.changes;
  for (let t = 0; t < 200; t += 0.37) {
    const into = (((t - green) % ROUND_S) + ROUND_S) % ROUND_S; // as the shader works it out
    const lit = into < yellowAfter ? 'green' : into < redAfter ? 'yellow' : 'red';
    assert.equal(lit, lampAt(timesOf(crossing, 1), t));
  }
});

test('a sign OpenStreetMap maps away from the modelled crossings (crossing -1) stands without lamps to time', () => {
  const [sign] = polesOf({ crossings: [crossing], signals: [[100, 200, 300, 0, 4, -1, 0]] });
  assert.equal(sign.kind, 4);
  assert.ok(sign.changes.every(Number.isFinite));
});
