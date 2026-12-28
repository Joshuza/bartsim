// The centerlines and road lanes the published site sends (src/packedPoints.js) unpack to the very numbers they were made from.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { packLanes, packPoints, unpackLanes, unpackPoints } from '../src/packedPoints.js';

const FOLDER = new URL('../../assets/sf/', import.meta.url);

test('every centerline of the Red Line comes back as it was, in far less text', () => {
  const names = readdirSync(FOLDER).filter((name) => /^centerline_red.*\.json$/.test(name));
  assert.ok(names.length >= 4, `${names.length} centerlines found`);
  for (const name of names) {
    const data = JSON.parse(readFileSync(new URL(name, FOLDER), 'utf8'));
    const sent = JSON.stringify(packPoints(data));
    const plain = { ...data, points: data.points.map((p) => p.map((v) => v + 0)) }; // -0 comes back as 0
    assert.deepEqual(unpackPoints(JSON.parse(sent)), plain, name);
    assert.ok(sent.length < JSON.stringify(data).length * 0.4, name);
  }
});

test('the road lanes come back as they were', () => {
  const text = readFileSync(new URL('road_traffic.json', FOLDER), 'utf8');
  const traffic = JSON.parse(text, (key, value) => (value === 0 ? 0 : value)); // -0 comes back as 0
  const sent = JSON.stringify(packLanes(traffic));
  assert.deepEqual(unpackLanes(JSON.parse(sent)), traffic);
  assert.deepEqual(unpackLanes(traffic), traffic, 'a plain list is read as it is');
  assert.ok(sent.length < JSON.stringify(traffic).length * 0.7);
});

test('points finer than a millimetre, and lists without points, go as they are', () => {
  const fine = { points: [[0, 1.00005], [2, 3]] };
  assert.equal(packPoints(fine), fine);
  assert.equal(unpackPoints(fine), fine);
  assert.equal(unpackPoints(null), null);
});
