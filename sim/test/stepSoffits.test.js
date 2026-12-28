// No escalator step or stair tread may show below the panel under its flight. The old station_fittings._band drew
// that panel straight from the landing to half way up, up to half a metre above the true incline, so the steps poked out under it.
// pipeline/check_step_soffits.py finds such steps and panels; --mend fixes a finished model without a bake.
// Needs the Python with numpy and scipy in tools/lidar/.venv.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PYTHON = join(ROOT, 'tools/lidar/.venv/bin/python');
const CHECK = join(ROOT, 'pipeline/check_step_soffits.py');
const STATIONS = join(ROOT, 'assets/sf/stations');
const skip = !existsSync(PYTHON) && 'no tools/lidar/.venv';
// Models baked before the fix that still wait for their mend; take a name out once its mended model is live.
const WAITING = new Set([
  'balboa_park',
  'red_19th_street_oakland',
  'red_ashby',
  'red_downtown_berkeley',
  'red_colma',
  'red_el_cerrito_del_norte',
  'red_el_cerrito_plaza',
  'red_macarthur',
  'red_millbrae',
  'red_north_berkeley',
  'red_san_bruno',
  'red_san_francisco_international_airport',
  'red_south_san_francisco',
  'west_oakland',
]);

test('the step panel check finds a made-up fault and its mend clears it', { skip }, () => {
  const run = spawnSync(PYTHON, [CHECK, '--test'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
});

test('no station shows an escalator step or stair tread below its panel', { skip, timeout: 600_000 }, () => {
  const models = readdirSync(STATIONS).filter((f) => f.endsWith('.glb') && !f.endsWith('.web.glb') && !WAITING.has(f.slice(0, -4))).map((f) => join(STATIONS, f));
  const run = spawnSync(PYTHON, [CHECK, ...models], { encoding: 'utf8', maxBuffer: 1 << 24, timeout: 590_000 });
  assert.equal(run.status, 0, `${run.stdout}\n${run.stderr}`);
});
