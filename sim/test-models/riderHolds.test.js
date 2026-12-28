// Standing riders hold on to what the car really has there: for every standing place that holds the pole, a
// strap bar or the overhead rail (assets/people/standing.json, pipeline/rider_standing.py), and every person who may
// stand there (assets/people/riders.glb, blender/build_riders.py), the right wrist ends a hand's breadth from the tube.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const file = (path) => readFileSync(new URL(`../../assets/${path}`, import.meta.url));
const standing = JSON.parse(file('people/standing.json'));
const HAND_M = 0.1; // the wrist to the middle of the tube the hand closes round
const TUBE_M = 0.03; // and no nearer: the hand is round the tube, not in it

/** The JSON chunk of a .glb. */
function gltfOf(bytes) {
  const size = bytes.readUInt32LE(12);
  return JSON.parse(bytes.subarray(20, 20 + size).toString('utf8'));
}

// The wrist of each stander by what the right hand holds: { pole: [[x, y, z] in its own frame, ...], up: [...] }
const wrists = { pole: [], up: [] };
for (const node of gltfOf(file('people/riders.glb')).nodes) {
  const kind = node.name?.match(/^stander(pole|up)\d+$/)?.[1];
  if (kind) wrists[kind].push(node.extras?.wrist);
}

/** Where a point of a stander's own frame is in the car's, at a standing place (riders.js placeMatrices: turn about +y). */
function inCar([x, y, z], places, i) {
  const [px, py, pz, turn] = places.slice(4 * i, 4 * i + 4);
  const c = Math.cos(turn);
  const s = Math.sin(turn);
  return [px + x * c + z * s, py + y, pz - x * s + z * c];
}

test('every stander who holds on has their wrist written in riders.glb', () => {
  for (const kind of ['pole', 'up']) {
    assert.ok(wrists[kind].length >= 9, `${kind}: ${wrists[kind].length} standers`);
    assert.ok(wrists[kind].every((w) => Array.isArray(w) && w.length === 3), `${kind}: a stander without a wrist`);
  }
});

test('the hand of every standing rider closes on the pole, strap bar or rail where they stand, in both cars', () => {
  for (const [seats, { places, holds, grips }] of Object.entries(standing.cars)) {
    if (!grips) continue; // the legacy cars, below
    assert.equal(grips.length, holds.length, `${seats}-seat car: a grip for every place`);
    holds.forEach((hold, i) => {
      if (!hold) return;
      const [gx, gh, gz] = grips[i];
      wrists[hold].forEach((wrist, n) => {
        const [x, y, z] = inCar(wrist, places, i);
        // the pole stands upright, so only how far across counts; a rail or bar is held from below, so height counts too
        const off = gh === null ? Math.hypot(x - gx, z - gz) : Math.hypot(x - gx, y - gh, z - gz);
        const who = `${seats}-seat car, place ${i} (${hold}), stander ${n + 1}`;
        assert.ok(off <= HAND_M, `${who}: the wrist is ${off.toFixed(2)} m from what the hand holds`);
        assert.ok(off >= TUBE_M, `${who}: the wrist is inside the tube (${off.toFixed(3)} m)`);
      });
    });
  }
});

test('in the legacy cars the hand closes on an overhead rail', () => {
  const [RAIL_X, RAIL_H] = [0.43, 2.9]; // blender/legacy_saloon_plan.py RAIL_X and RAIL_Z
  const legacy = Object.entries(standing.cars).filter(([name]) => name.startsWith('legacy_'));
  assert.equal(legacy.length, 3);
  for (const [name, { places, holds }] of legacy) {
    holds.forEach((hold, i) => {
      if (!hold) return;
      wrists[hold].forEach((wrist, n) => {
        const [x, y] = inCar(wrist, places, i);
        const off = Math.hypot(Math.abs(x) - RAIL_X, y - RAIL_H);
        assert.ok(off >= TUBE_M && off <= HAND_M, `${name}, place ${i}, stander ${n + 1}: the wrist is ${off.toFixed(2)} m from the rail`);
      });
    });
  }
});
