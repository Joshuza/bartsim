// The legacy cars fit where the real ones ran: the same sweeps as clearance.test.js and intrusions.test.js,
// with the legacy models' outline. A clash is a fault in the car model or in the place, since the real cars passed there.
// It takes the cars it finds, A, B or C. LEGACY_CARS=<folder> tries models that are not installed yet.
// Takes about two minutes, longer on a busy computer.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { carOutline, checkStations, verdict } from '../scripts/clearance.mjs';
import { checkIntrusions, describe } from '../scripts/intrusions.mjs';

const FOLDER = process.env.LEGACY_CARS ?? '.'; // from assets/train
const LENGTH_FT = { a: 75, b: 70, c: 70 };
const asset = (path) => existsSync(new URL(`../../assets/${path}`, import.meta.url));
const CARS = Object.keys(LENGTH_FT).filter((kind) => asset(`train/${FOLDER}/legacy_${kind}_car.glb`));
const fileOf = (kind) => `${FOLDER}/legacy_${kind}_car.glb`;
const have = asset('sf/models.json') && CARS.length > 0;
if (process.env.LEGACY_CARS) assert.ok(have, `no legacy car models in assets/train/${FOLDER}`); // a mistyped folder must not pass by skipping
const MODEL_FAULTS = ['San Francisco International Airport']; // the glass guard at the buffers, as in clearance.test.js

/** The legacy cars' outline; the A car runs from its nose, which stands ahead of its folded-away coupler. */
function legacyCar() {
  const car = carOutline(CARS.map(fileOf));
  if (!CARS.includes('a')) return car;
  return { ...car, specs: { ...car.specs, [fileOf('a')]: { ...car.specs[fileOf('a')], frontCouplerZ: 0 } } };
}

test('the legacy cars are 126 in wide and their doors slide straight along the side', { skip: !have && 'no legacy car models' }, () => {
  const { bodyHalfWidth, doorPush, specs } = legacyCar();
  assert.ok(Math.abs(bodyHalfWidth - (126 * 0.0254) / 2) < 0.01, `body half width ${bodyHalfWidth.toFixed(3)} m`);
  assert.equal(doorPush, 0);
  for (const kind of CARS) {
    const car = specs[fileOf(kind)];
    assert.ok(Math.abs(car.rearCouplerZ + LENGTH_FT[kind] * 0.3048) < 0.01, `the ${kind} car's length`);
    assert.ok(Math.abs(car.frontTruckZ - car.rearTruckZ - 50 * 0.3048) < 0.02, `the ${kind} car's trucks stand 50 ft apart`);
  }
});

test('a legacy train clears every station', { skip: !have && 'no legacy car models' }, async () => {
  const { results } = await checkStations(null, legacyCar());
  const close = results.filter((r) => verdict(r) !== 'ok' && !MODEL_FAULTS.includes(r.station));
  assert.deepEqual(close.map((r) => `${r.station}, ${r.track}: ${r.hits.map((h) => `${h.gap.toFixed(3)} m to ${h.name} at ${h.h.toFixed(2)} m up`).join('; ')}`), []);
});

test('nothing stands in the way of a legacy train', { skip: !have && 'no legacy car models' }, async () => {
  assert.deepEqual((await checkIntrusions({ car: legacyCar() })).map(describe), []);
});
