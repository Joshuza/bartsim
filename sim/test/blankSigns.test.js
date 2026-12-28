// No sign plate in a station is blank: an exit, notice, map case or board shows its words or its picture, and so does a
// plain board the size of a map case on a wall. pipeline/check_blank_signs.py casts short rays out of every sign-like face; the
// plates blank on purpose are listed there with why. Nor is one hidden: pipeline/check_dressing_covers.py finds a notice, case or
// other small thing of assets/sf/dressing.json within 10 cm in front of a sign plate.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = `${root}tools/lidar/.venv/bin/python`;
const folder = `${root}assets/sf/stations`;
const models = existsSync(folder) ? readdirSync(folder).filter((f) => f.endsWith('.glb') && !f.endsWith('.web.glb')) : [];

const TIMEOUT_MS = 600_000;  // one station's check takes up to about 3 minutes on a busy Mac

function check(script, model) {
  const { status, stdout, stderr, error } = spawnSync(python, [`${root}pipeline/${script}`, '--test', `${folder}/${model}`], { encoding: 'utf8', timeout: TIMEOUT_MS });
  assert.notEqual(error?.code, 'ETIMEDOUT', `${script} ran out of time after ${TIMEOUT_MS / 1000} s on ${model}: no sign was found blank, the check did not finish`);
  assert.equal(status, 0, `${stdout}${stderr}${error ? String(error) : ''}`);
}

for (const model of models) {
  const skip = !existsSync(python) && 'the measuring tools are not installed';
  test(`${model}: no blank sign plates`, { skip }, () => check('check_blank_signs.py', model));
  test(`${model}: no sign plate covered by the dressing`, { skip }, () => check('check_dressing_covers.py', model));
}
