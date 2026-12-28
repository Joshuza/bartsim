// What the ride goes on without (the passengers, the road traffic, the lamps, the stations' small things) is asked for
// again when its download fails, so one bad minute does not leave the whole ride empty.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { bringLater } from '../src/nextFrame.js';

const soon = () => new Promise((resolve) => setTimeout(resolve, 400));

/** Bring something in that fails with these errors, one a try, and then comes. */
async function bring(errors) {
  let tries = 0;
  const told = [];
  await bringLater(async () => {
    const error = errors[tries];
    tries += 1;
    if (error) throw error;
  }, (error) => told.push(error), 5);
  const first = tries;
  await soon();
  return { first, tries, told: told.length };
}

test('a download that failed is tried again until it comes, and the loading screen waits for the first try only', async () => {
  const lost = [new Error('/people/people.glb did not load: nothing arrived'), new Error('/sf/dressing.json answered 503'), { type: 'error' }];
  assert.deepEqual(await bring(lost), { first: 1, tries: 4, told: 3 });
});

test('a fault in the code is told once and not tried again: part of it may stand in the scene already', async () => {
  assert.deepEqual(await bring([new TypeError("Cannot read properties of null (reading 'geometry')")]), { first: 1, tries: 1, told: 1 });
});

test('a file the server does not have is told once and not asked for again', async () => {
  assert.deepEqual(await bring([new Error('/sf/dressing.json answered 404')]), { first: 1, tries: 1, told: 1 });
});

test('the five of them are brought in that way', () => {
  const read = (name) => readFileSync(new URL(`../src/${name}.js`, import.meta.url), 'utf8');
  const made = { createPeople: 'game', createRiders: 'game', createTraffic: 'game', createStationDressing: 'game', loadStreetLamps: 'streetLamps' };
  for (const [make, file] of Object.entries(made)) {
    assert.match(read(file), new RegExp(`bringLater\\(async \\(\\) => \\{[^;]*await ${make}\\(`), make);
  }
});
