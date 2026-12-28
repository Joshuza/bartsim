// The crowd at a station is the one of the hour the train gets there, an hour or more after it set off at the far end.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { onStraightTrack, redStation } from './peopleStage.js';

/** How many are at Embarcadero for a trip that set off at `leaves`, with the run's clock at `nowS`. */
async function countAt(leaves, nowS) {
  const { track, people } = await onStraightTrack(redStation('Embarcadero'), null, leaves);
  const run = { clock: 0, target: 1, phase: 'running', doors: 'closed', service: { line: 'Red' }, timeOfDayS: nowS, train: { s: track.stopPoint(track.stations[0]) - 200, v: 0 } };
  const camera = new THREE.PerspectiveCamera();
  for (let i = 0; i < 400; i++) people.update({ ...run, clock: i / 1000 }, [], camera);
  return people.where().length;
}

test('the crowd is that of the hour the train comes in, not of the hour it set off', async () => {
  const [late, evening, rush] = [await countAt('17:30', 21 * 3600), await countAt('21:00'), await countAt('17:30')];
  assert.ok(rush > evening + 10, `the rush hour has more people: ${rush} and ${evening}`);
  assert.equal(late, evening);
  assert.equal(await countAt('23:00', 24.5 * 3600), await countAt('00:30'), 'and past midnight');
});
