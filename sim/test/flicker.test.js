// No shipped model may get more surfaces lying in one another than it has today: they flicker as the camera moves.
// pipeline/flicker_guard.py runs pipeline/check_flicker.py over every model in assets/ (the .web.glb copies are left out)
// and holds each one's area against fixtures/flicker.json: an area may only come down, and a model not listed may have at
// most 0.05 m2. It keeps each model's report by content in data/cache/flicker. Checking the whole line takes hours, so the
// test reads only the reports in that cache (--cached) and never starts a scan inside npm test. The cache is filled a few
// models at a time, one heavy job at a time, each model under 4 GB:
//   tools/lidar/.venv/bin/python pipeline/flicker_guard.py --new 50
// Needs the Python with numpy and shapely in tools/lidar/.venv. After a fix, or a new model that was looked at:
//   tools/lidar/.venv/bin/python pipeline/flicker_guard.py --cached --write
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PYTHON = join(ROOT, 'tools/lidar/.venv/bin/python');
const GUARD = join(ROOT, 'pipeline/flicker_guard.py');
const skip = (!existsSync(PYTHON) && 'no tools/lidar/.venv') || (!existsSync(join(ROOT, 'data/cache/flicker')) && 'no flicker cache: run pipeline/flicker_guard.py once')
  || (!existsSync(join(ROOT, 'sim/fixtures/flicker.json')) && 'no fixtures/flicker.json yet: pipeline/flicker_guard.py --write');

test('the flicker guard checks itself', { skip: !existsSync(PYTHON) && 'no tools/lidar/.venv' }, () => {
  const run = spawnSync(PYTHON, [GUARD, '--test'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
});

test('no model has more surfaces lying in one another than fixtures/flicker.json allows', { skip, timeout: 120_000 }, () => {
  const run = spawnSync(PYTHON, [GUARD, '--cached'], { encoding: 'utf8', maxBuffer: 1 << 24, timeout: 110_000 });
  assert.equal(run.status, 0, `${run.stdout}\n${run.stderr}`);
});

// A side track or crossover lying in a main track's planes is two models, which the guard above never holds together.
// The report is kept until a track piece changes; a new one takes two minutes, more on a busy machine.
const TRACKS = join(ROOT, 'pipeline/flicker_tracks.py');

test('the track overlap check checks itself', { skip: !existsSync(PYTHON) && 'no tools/lidar/.venv' }, () => {
  const run = spawnSync(PYTHON, [TRACKS, '--test'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
});

test('no track piece lies in another more than fixtures/flicker_tracks.json allows', { skip, timeout: 1_800_000 }, () => {
  const run = spawnSync(PYTHON, [TRACKS, '--kept'], { encoding: 'utf8', timeout: 1_790_000 });
  assert.equal(run.status, 0, `${run.stdout}\n${run.stderr}`);
});
