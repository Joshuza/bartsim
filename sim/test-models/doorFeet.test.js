// Every station door stands on its floor, with nothing of an older door left under it.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
// Stations whose doors still hang 8 to 10 cm over the floor. Their next bake puts them down: take a station out of here then.
const WAITING = [];
const said = (...args) => execFileSync('tools/lidar/.venv/bin/python', ['pipeline/door_feet.py', ...args], { cwd: root, encoding: 'utf8' }).trim().split('\n');
const waits = (line) => WAITING.some((model) => line.startsWith(model));

test('the door check itself finds a hanging door and an old foot', () => assert.deepEqual(said('--test'), ['door_feet: check passed']));

test('every station door stands on its floor', () => {
  const doors = said();
  assert.ok(doors.length >= 80, `only ${doors.length} doors looked at`);
  const faults = doors.filter((line) => line.endsWith(', FAULT'));
  assert.deepEqual(faults.filter((line) => !waits(line)), [], 'a door hung after the platform was lowered must be brought down to the floor; one that moved needs its new place in pipeline/station_doors.json');
  const settled = WAITING.filter((model) => !faults.some((line) => line.startsWith(model)));
  assert.deepEqual(settled, [], 'these stand on their floor now: take them out of WAITING');
});
