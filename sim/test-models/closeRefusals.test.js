// Close with the doors open is never answered "The doors are not open.".
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { closeDoors } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

const track = createTrack(JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url), 'utf8')));

test('Close is answered with what is so', () => {
  const run = createRun(track, { operation: 'auto' });
  stepRun(run, track, 1 / 60);
  assert.equal(run.doors, 'open');
  closeDoors(run);
  assert.equal(run.message, 'In automatic the train closes the doors itself.');

  Object.assign(run, { phase: 'finished', operation: 'semi', canCloseDoors: false }); // the end of the trip, doors open
  closeDoors(run);
  assert.equal(run.message, 'This is the end of the line.');

  Object.assign(run, { phase: 'running', doors: 'closed' });
  closeDoors(run);
  assert.equal(run.message, 'The doors are not open.');
});
