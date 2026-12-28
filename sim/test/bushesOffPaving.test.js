// No bush set under a tree stands on a street, a sidewalk or a freeway, on any tile of the line.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const PYTHON = 'tools/lidar/.venv/bin/python';
const skip = !existsSync(`${root}${PYTHON}`) && 'no tools/lidar/.venv';
// A small tree in the ground 0.6 m beside the asphalt, there before; only its leaves reach over.
const KNOWN = ['red_north_s39000.glb (9862.7, 21509.1)'];
const said = (...args) => execFileSync(PYTHON, ['pipeline/bushes_off_paving.py', ...args], { cwd: root, encoding: 'utf8' }).trim().split('\n');

test('the bush check itself finds one on a road', { skip }, () => assert.deepEqual(said('--test'), ['bushes_off_paving: check passed']));

test('no bush under a tree stands on hard ground', { skip, timeout: 300_000 }, () => {
  const [looked, ...faults] = said();
  assert.ok(parseInt(looked, 10) > 1000, looked);
  assert.deepEqual(faults.filter((line) => !KNOWN.some((tree) => line.startsWith(tree))), [], 'build the tile again with blender/build_open_air.py, after pipeline/hard_ground.py if a road is missing from its map');
});
