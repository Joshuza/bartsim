// The old train's loudness from station to station: louder under the Mission and quieter in the Transbay Tube, as
// CPUC staff measured in the old cars on 18 July 2017, the same both ways; the new train is left as it was.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { stretchDb } from '../src/audio/cues.js';
import { AUDIO, setTrain } from '../src/config.js';

const between = (from, toward) => ({ from, toward, m: 100, gapM: 1000 });

test('only the legacy train has louder and quieter stretches, the same in both directions', (t) => {
  t.after(() => setTrain('fotf'));
  setTrain('legacy');
  for (const [a, b, sign] of [['Balboa Park', 'Glen Park', 1], ['Glen Park', '24th Street / Mission', 1], ['16th Street / Mission', 'Civic Center / UN Plaza', 1], ['Embarcadero', 'West Oakland', -1]]) {
    const db = stretchDb(AUDIO.stretches, between(a, b));
    assert.equal(Math.sign(db), sign, `${a} to ${b}: ${db}`);
    assert.equal(stretchDb(AUDIO.stretches, between(b, a)), db);
  }
  assert.equal(stretchDb(AUDIO.stretches, between('Ashby', 'Downtown Berkeley')), 0);
  assert.equal(stretchDb(AUDIO.stretches, null), 0, 'past the ends of the line');
  setTrain('fotf');
  assert.equal(stretchDb(AUDIO.stretches, between('Glen Park', '24th Street / Mission')), 0);
});

test('every stretch is named after two neighbouring stations of the line', () => {
  setTrain('legacy');
  const { stretches } = AUDIO;
  setTrain('fotf');
  const names = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url))).stations.map((s) => s.name);
  for (const { stations: [a, b] } of stretches) assert.equal(names.indexOf(b) - names.indexOf(a), 1, `${a}, ${b}`);
});
