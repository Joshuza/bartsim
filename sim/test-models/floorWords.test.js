// The "Middle Door" mats on the underground platforms: every letter is lit like the mat it is painted on, every mat is
// whole and nothing stands on one.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const stations = readdirSync(`${root}assets/sf/stations`).filter((name) => name.endsWith('.glb') && !name.endsWith('.web.glb'));

const said = (script) => execFileSync('tools/lidar/.venv/bin/python',
  [`pipeline/${script}`, ...stations.map((name) => `assets/sf/stations/${name}`)], { cwd: root, encoding: 'utf8' }).trim().split('\n');

test('no letter or blue strip of a "Middle Door" mark is dark', () => {
  const marked = said('light_floor_words.py').filter((line) => !line.includes(': 0 words'));
  assert.ok(marked.length >= 10, `only ${marked.length} stations with the marks`);
  const dark = marked.filter((line) => !line.endsWith(' 0 black strips, 0 dark letters'));
  assert.deepEqual(dark, [], 'mend with: tools/lidar/.venv/bin/python pipeline/light_floor_words.py --fix IN.glb OUT.glb');
});

test('every "Middle Door" mat is whole and has nothing standing on it', () => {
  const told = said('check_floor_mats.py');
  const marked = told.filter((line) => line.includes(' mats, ') && !line.includes(': 0 mats'));
  assert.ok(marked.length >= 10, `only ${marked.length} stations with mats`);
  assert.deepEqual(told.filter((line) => !line.endsWith(' 0 with a fault')), [], 'the thing on the mat is in the wrong place, or the platform is too short');
});
