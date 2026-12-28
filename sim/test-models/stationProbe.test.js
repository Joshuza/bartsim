import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { readGlb } from '../scripts/clearance.mjs';
import { SPOTS, isStation, probeSpot } from '../src/stationProbeSpots.js';
import { directions, isGood, look, readStation, stationFiles } from '../scripts/stationProbeSpots.mjs';

test('look() tells the inside of a solid from open air', () => {
  // one triangle facing up, 1 m under the eye and then 1 m over it
  const triangles = [{ a: [-50, 0, 50], u: [100, 0, 0], v: [50, 0, -100], n: [0, 10000, 0], twoSided: false }];
  const dirs = directions(200);
  assert.equal(look(triangles, [0, 1, 0], dirs).inside, 0);
  assert.ok(look(triangles, [0, -1, 0], dirs).inside > 0.4);
  assert.ok(Math.abs(look(triangles, [0, 1, 0], dirs).nearM - 1) < 0.02);
});

test('no two files draw on the same layer, or the lamps one leaves there are counted by the other and its shaders are built again', () => {
  const src = new URL('../src/', import.meta.url);
  const layers = readdirSync(src, { recursive: true }).filter((f) => f.endsWith('.js'))
    .flatMap((f) => [...readFileSync(new URL(f, src), 'utf8').matchAll(/const (\w+_LAYER) = (\d+);/g)].map(([, name, n]) => [n, `${name} in ${f}`]));
  assert.ok(layers.length >= 6);
  for (const [n, where] of layers) assert.deepEqual(layers.filter(([m]) => m === n).map(([, w]) => w), [where], `layer ${n}`);
});

test('every station model has a reflection probe in the open air of its platform hall', () => {
  const dirs = directions(400), files = stationFiles();
  assert.deepEqual(Object.keys(SPOTS).sort(), files.map((f) => f.key).sort());
  for (const { key, file } of files) {
    const { triangles, centre } = readStation(file);
    assert.equal(probeSpot(centre[0], centre[2]), SPOTS[key], `${key} gets its own spot`);
    const seen = look(triangles, SPOTS[key], dirs);
    assert.ok(isGood(seen), `${key}: ${JSON.stringify(seen)}; run node sim/scripts/stationProbeSpots.mjs`);
  }
});

test('only a station counts as one: the ground round West Oakland and El Cerrito del Norte has a station\'s name too', () => {
  const assets = new URL('../../assets/', import.meta.url);
  const { models } = JSON.parse(readFileSync(new URL('sf/models.json', assets), 'utf8'));
  const counted = models.map(({ url }) => url).filter((url) => {
    const nodes = readGlb(new URL(url, assets)).json.nodes ?? [];
    return isStation({ traverse: (visit) => nodes.forEach(({ name = '' }) => visit({ name })) });
  });
  assert.ok(counted.length >= 15, `${counted.length} models count as a station`);
  assert.deepEqual(counted.filter((url) => !(url.replace(/^sf\/stations\/|\.glb$/g, '') in SPOTS)), []);
});

test('a model that is not in the table gets no spot', () => assert.equal(probeSpot(1e6, 1e6), null));
