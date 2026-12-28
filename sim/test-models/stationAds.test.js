// Every live station, old train car and roadside board shows the current adverts: a rebuild once brought replaced ones back from old picture files.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createHash } from 'node:crypto';

const STATIONS = new URL('../../assets/sf/stations/', import.meta.url);
const SUMS = JSON.parse(fs.readFileSync(new URL('./fixtures/stationAds.json', import.meta.url), 'utf8'));

function pictures(file) {
  const raw = fs.readFileSync(file);
  const jsonLength = raw.readUInt32LE(12);
  const tree = JSON.parse(raw.subarray(20, 20 + jsonLength).toString('utf8'));
  const start = 28 + jsonLength;
  return new Map((tree.textures ?? []).filter((t) => t.source !== undefined).map((t) => {
    const image = tree.images[t.source];
    const view = tree.bufferViews[image.bufferView];
    const at = start + (view.byteOffset ?? 0);
    return [t.name ?? image.name, createHash('sha256').update(raw.subarray(at, at + view.byteLength)).digest('hex')];
  }));
}

for (const [model, sums] of Object.entries(SUMS)) {
  test(`${model} shows the current adverts`, () => {
    const live = pictures(new URL(`${model}.glb`, STATIONS));
    for (const [name, sum] of Object.entries(sums)) {
      assert.equal(live.get(name), sum, `${name} is out of date: python3 pipeline/station_ads.py patch ${model} assets/sf/stations/${model}.glb`);
    }
  });
}

const ASSETS = new URL('../../assets/', import.meta.url);
for (const [model, sums] of Object.entries(JSON.parse(fs.readFileSync(new URL('./fixtures/otherAds.json', import.meta.url), 'utf8')))) {
  test(`${model} shows the current adverts`, () => {
    const live = pictures(new URL(model, ASSETS));
    for (const [name, sum] of Object.entries(sums)) {
      assert.equal(live.get(name), sum, `${name} is out of date: see pipeline/car_ads.py; after a wanted change run \`python3 pipeline/car_ads.py sums\``);
    }
  });
}
