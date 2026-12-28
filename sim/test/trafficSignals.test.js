import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ALL_RED_S, ROUND_S, lampAt, timesOf, yellowS } from '../src/trafficSignals.js';

test('the two streets never have a green or yellow light together, and both are red in between', () => {
  for (const offsetS of [0, 20, 74.5]) {
    const turns = [0, 1].map((turn) => timesOf({ offsetS }, turn));
    const held = { green: 0, yellow: 0, red: 0, both: 0 };
    for (let t = 0; t < ROUND_S; t += 0.05) {
      const [a, b] = turns.map((times) => lampAt(times, 1000 * ROUND_S + t));
      assert.ok(a === 'red' || b === 'red', `${a} and ${b} at ${t}`);
      held[a] += 0.05;
      if (a === 'red' && b === 'red') held.both += 0.05;
    }
    assert.ok(Math.abs(held.yellow - yellowS(30)) < 0.2 && Math.abs(held.both - 2 * ALL_RED_S) < 0.2);
    assert.ok(held.green > 30 && held.green < 45);
  }
});

test('three turns share a round as well', () => {
  const turns = [0, 1, 2].map((turn) => timesOf({ offsetS: 7, turns: 3 }, turn));
  for (let t = 0; t < ROUND_S; t += 0.1) assert.ok(turns.filter((times) => lampAt(times, t) !== 'red').length <= 1);
});

test('green is followed by yellow and yellow by red', () => {
  const times = timesOf({ offsetS: 31 }, 1);
  const seen = [];
  for (let t = 0; t < 2 * ROUND_S; t += 0.1) if (seen.at(-1) !== lampAt(times, t)) seen.push(lampAt(times, t));
  assert.match(seen.join(' '), /green yellow red green yellow red/);
});
