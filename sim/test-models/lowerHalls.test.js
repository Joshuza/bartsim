// 12th St and 19th St have a platform on each of two floors. From the lower one the polished floor mirrors the lower hall,
// not the one over it (src/lowerHalls.js). Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { LOWER_HALLS, hallInUse, lowerHallFor } from '../src/lowerHalls.js';
import { SPOTS } from '../src/stationProbeSpots.js';
import { directions, isGood, look, readStation, stationFiles } from '../scripts/stationProbeSpots.mjs';

test('each lower hall has its probe in open air, under the upper one, inside its own box', () => {
  for (const { key, file } of stationFiles().filter((f) => LOWER_HALLS[f.key])) {
    const { below, spot, hall } = LOWER_HALLS[key];
    assert.ok(isGood(look(readStation(file).triangles, spot, directions(400))), `${key}: run node sim/scripts/lowerHalls.mjs`);
    assert.ok(spot[1] < below && below < SPOTS[key][1], `${key}: the height between the floors`);
    for (let k = 0; k < 3; k++) assert.ok(hall.min[k] < -0.5 && hall.max[k] > 0.5, `${key}: the probe stands inside its box`);
    assert.equal(lowerHallFor(SPOTS[key]), LOWER_HALLS[key]);
  }
  assert.equal(lowerHallFor(SPOTS.powell), null);
});

test('downstairs the station mirrors its lower hall, and upstairs the upper one again', () => {
  const upper = { texture: 'upper' }, below = { texture: 'lower' };
  const floor = { envMap: 'upper' };
  const lower = { below: 1, probe: below, probeAt: 'down there', hallBox: 'lower box', materials: [floor], taken: false };
  const root = { userData: { probe: upper, probeAt: 'up here', hallBox: 'upper box', lower } };
  assert.equal(hallInUse(root, 0).probe, upper, 'until its picture is taken the upper one serves');
  lower.taken = true;
  assert.equal(hallInUse(root, 0).probe, below);
  assert.equal(floor.envMap, 'lower');
  assert.equal(hallInUse(root, 2).hallBox, 'upper box');
  assert.equal(floor.envMap, 'upper');
});

test('a station on one floor has one hall', () => {
  const root = { userData: { probe: {}, probeAt: 'here' } };
  assert.equal(hallInUse(root, -50), root.userData);
});
