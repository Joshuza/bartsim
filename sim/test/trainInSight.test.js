// The train is in the picture: rides Outside at both ends of the train and Trackside along the whole Red Line, both ways, looking through the models.
// Outside stood behind banks and walls for up to 18 s and over tunnel roofs, and Trackside waited 20 s for a dot.
// The rear end's usual angle went through the trees beside the line for 82 s in all.
// Road decks over the line hid it for up to 3 s from every angle above them.
// On its way from angle to angle it went through decks, walls and trees at 106 places.
// What is left is mostly a platform in the last second or two before the train comes in.
// Run with: node --test test/trainInSight.test.js        about a minute, in four processes
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { CAR_COUNTS } from '../src/config.js';
import { describe, lineOf, RIDES, wholeLine } from '../scripts/train-in-sight.mjs';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const MOST_S = { outside: 3, trackside: 5 }; // at one place
const BETWEEN_STOPS_S = 1; // Outside, away from the stops: no bridge, deck or wall hides the train longer
const STOP_M = 60;
const ALL_S = { outside: 45, trackside: 60 }; // both ways together, of about an hour
const PRESSED_M = 40; // of line where one of Trackside's angles, chosen there, shows no train: at the most a train still round a bend
const PRESSED_ALL_M = 4000; // in all, of about 400 km the angles are tried on: it was over 9000
const LEAVES_S = { place: 1, all: 8 }; // leaves over most of the picture

const THROUGH = "Outside's camera goes through something";
const LENGTHS = [CAR_COUNTS.default, CAR_COUNTS.min, CAR_COUNTS.max];
const rides = haveAssets ? wholeLine(LENGTHS.join()) : []; // once for all the tests here
for (const cars of LENGTHS) test(`Outside's way is clear with ${cars} cars`, { skip: !haveAssets && 'no models' }, async () => {
  assert.deepEqual((await rides).filter((f) => f.cars === cars && f.what === 'struck').map(describe), [], THROUGH);
});

// The view beside the train stood behind a blank wall at Daly City, and trees hid the train for 100 m of line at a time.
test('chosen anywhere, Trackside has the train in the picture at every angle', { skip: !haveAssets && 'no models' }, async () => {
  const blind = (await rides).filter(({ what }) => what === 'pressed');
  const long = blind.filter(({ from, to }) => to - from > PRESSED_M);
  assert.deepEqual(long.map(({ way, press, from, to }) => `${way}, E pressed ${press} times, front at ${from.toFixed(0)} to ${to.toFixed(0)}`), []);
  const all = blind.reduce((sum, { from, to }) => sum + to - from + 20, 0);
  assert.ok(all < PRESSED_ALL_M, `no train for ${all} m in all`);
});

test('the train is in the picture along the whole line', { skip: !haveAssets && 'no models' }, async () => {
  const all = (await rides).filter(({ cars }) => cars === CAR_COUNTS.default);
  const found = all.filter(({ what }) => what === 'train');
  const leaves = all.filter(({ what }) => what === 'leaves');
  assert.deepEqual(leaves.filter(({ seconds }) => seconds > LEAVES_S.place).map(describe), [], `leaves fill the picture for more than ${LEAVES_S.place} s`);
  assert.ok(leaves.reduce((sum, { seconds }) => sum + seconds, 0) < LEAVES_S.all, 'leaves fill the picture too long in all');
  const stops = {};
  for (const way of ['north', 'south']) {
    const { track } = await lineOf(way);
    stops[way] = track.stations.map((station) => track.stopPoint(station));
  }
  const between = found.filter(({ way, view, from, to }) => view === 'outside' && !stops[way].some((s) => s > from - STOP_M && s < to + STOP_M));
  assert.deepEqual(between.filter(({ seconds }) => seconds > BETWEEN_STOPS_S).map(describe), [], `something between two stops hides the train for more than ${BETWEEN_STOPS_S} s`);
  for (const [view, end] of RIDES) {
    const own = found.filter((f) => f.view === view && f.end === end);
    const long = own.filter(({ seconds }) => seconds > MOST_S[view]);
    assert.deepEqual(long.map(describe), [], `no train for more than ${MOST_S[view]} s`);
    const sum = own.reduce((total, { seconds }) => total + seconds, 0);
    assert.ok(sum < ALL_S[view], `${view} ${end > 0 ? 'front' : 'rear'}: no train for ${sum.toFixed(0)} s in all`);
  }
});
