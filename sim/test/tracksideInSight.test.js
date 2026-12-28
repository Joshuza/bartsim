// Trackside chosen half a mile before San Bruno showed an empty tunnel for up to 8 s: the train was still round the bend.
// Run with: node --test test/tracksideInSight.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const END_M = 22; // of the line, where no whole car passes
const EVERY_M = 7; // not the step the places were measured at, so that a gap between two of them shows
const MOST_LATE = 0.004; // of the line: bends so sharp that no place 30 m ahead of the train, clear of its cars, sees it

for (const way of ['north', 'south']) {
  test(`chosen anywhere on the way ${way}, Trackside has the train in sight within 2 s, but for the sharpest bends`, { skip: !haveAssets && 'no models' }, async () => {
    const { lineFor, longWaits } = await import('../scripts/tunnel-places.mjs');
    const { tried, late } = longWaits(await lineFor(way), EVERY_M);
    assert.ok(late.length <= MOST_LATE * tried, `no train at ${late.length} of ${tried} places: s ${late.map(Math.round).join(', ')}`);
  });
}

for (const way of ['north', 'south']) {
  test(`on the way ${way}, no car passes within a quarter of a metre of a Trackside camera`, { skip: !haveAssets && 'no models' }, async () => {
    const { besideCar, lineFor } = await import('../scripts/tunnel-places.mjs');
    const { track, spots, nearer } = await lineFor(way);
    const tight = [...spots, ...nearer].filter(({ s, at, platform }) => !platform && s > track.start + END_M && s < track.length - END_M && besideCar(track, s, at[1]) < 0.25);
    assert.deepEqual(tight.map(({ s }) => Math.round(s)), []);
  });
}
