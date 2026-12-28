// Just inside the tunnel before 19th Street the train passed so close to Trackside's view behind it that the lens cut its side open and
// the saloon showed. Here every place of every angle, along the whole Red Line both ways, has room to a passing car, its middle
// and its ends hanging out in curves too.
// Run with: node --test test/tracksideClear.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { ANGLES } from '../src/views/anglesTable.js';
import { WAYS } from '../src/views/angles.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const LEAST_M = 0.25; // the lens cuts off what is nearer than 0.1 m, at the picture's corners about twice that
const END_M = 22; // of the line, where no whole car passes
const TURNS_M = 60; // where the train turns round, the line runs back over itself and has no curve to measure

for (const way of ['north', 'south']) test(`on the way ${way}, every car passes well clear of Trackside's camera, at every angle`, { skip: !haveAssets && 'no models' }, async () => {
  const { besideCar, lineFor } = await import('../scripts/tunnel-places.mjs');
  const { track, spots, nearer } = await lineFor(way);
  const places = [...spots, ...nearer].filter(({ platform }) => !platform).map(({ s, at }) => ({ kind: 'ahead', s, l: at[1] }));
  for (const kind of Object.keys(WAYS)) [...ANGLES[way][kind]].forEach((letter, i) => {
    if (letter === '.') return;
    const m = (ANGLES[way].from + i) * ANGLES.every;
    let s = track.modelDir < 0 ? track.start + Math.abs(track.modelS(track.start) - m) : m;
    for (let n = 0; n < 6; n++) s += track.modelDir * (m - track.modelS(s));
    const [, l] = WAYS[kind][letter.charCodeAt(0) - 97];
    places.push({ kind, s, l });
  });
  const turns = track.stations.filter(({ reverse }) => reverse).map((station) => track.stopPoint(station));
  const tight = places.filter(({ s, l }) => s > track.start + END_M && s < track.length - END_M && !turns.some((turn) => Math.abs(s - turn) < TURNS_M) && besideCar(track, s, l) < LEAST_M);
  assert.deepEqual(tight.map(({ kind, s }) => `${kind} at ${s.toFixed(0)}`), []);
});
