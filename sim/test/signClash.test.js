// No station model may get more signs through other signs or fixtures than it has today.
// pipeline/check_sign_clash.py reads every station model in assets/sf/stations (the .web.glb copies are
// the optimizer's and are left out) and counts, per model, where a sign's surface crosses another and the
// thin rods run into a sign. fixtures/sign_clashes.json holds today's counts for the models that have any:
// a count may only come down as the signs are fixed, and a model not listed must have none. A model that
// cannot be read fails too. Needs the Python with numpy and shapely in tools/lidar/.venv; skipped without it.
// SIGN_CLASH_DIR=<folder> checks the models in another folder instead (to see the test fail on an old file).
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { test } from 'node:test';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PYTHON = join(ROOT, 'tools/lidar/.venv/bin/python');
const DIR = process.env.SIGN_CLASH_DIR ?? join(ROOT, 'assets/sf/stations');
const MOST = JSON.parse(readFileSync(new URL('../fixtures/sign_clashes.json', import.meta.url))).most;
const models = existsSync(DIR) ? readdirSync(DIR).filter((f) => f.endsWith('.glb') && !f.endsWith('.web.glb')).sort() : [];
const skip = (!existsSync(PYTHON) && 'no tools/lidar/.venv') || (!models.length && 'no station models');

test('no station model has more signs through other signs than today', { skip, timeout: 120_000 }, () => {
  const run = spawnSync(PYTHON, [join(ROOT, 'pipeline/check_sign_clash.py'), ...models.map((f) => join(DIR, f))], { encoding: 'utf8' });
  assert.ok(run.status === 0 || run.status === 2, `check_sign_clash.py exited ${run.status}: ${run.stderr}`);
  const unread = run.stdout.split('\n').filter((l) => l.includes('COULD NOT BE READ'));
  assert.deepEqual(unread, [], 'models that could not be read');
  const seen = new Map([...run.stdout.matchAll(/^(\S+\.glb): (\d+) crossings, (\d+) thin parts into signs$/gm)].map((m) => [m[1], [Number(m[2]), Number(m[3])]]));
  assert.deepEqual([...seen.keys()].sort(), models, 'every model is counted');
  const worse = models.filter((f) => seen.get(f).some((n, k) => n > (MOST[f] ?? [0, 0])[k]))
    .map((f) => `${f}: ${seen.get(f).join(' crossings, ')} thin (today at most ${(MOST[f] ?? [0, 0]).join(', ')})`);
  assert.deepEqual(worse, [], 'models with more crossings or thin parts than fixtures/sign_clashes.json allows');
});
