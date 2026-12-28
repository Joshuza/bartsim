// No printed sign in a saloon floats off its wall. pipeline/check_signs.py measures each from behind.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = `${root}tools/lidar/.venv/bin/python`;
const folder = process.env.SALOON_CARS ?? `${root}assets/train`;

for (const car of ['fotf_d', 'fotf_e', 'legacy_a', 'legacy_b', 'legacy_c']) {
  test(`${car}: the signs lie flat on what they are on`, { skip: !existsSync(python) && 'the measuring tools are not installed' }, () => {
    const { status, stderr } = spawnSync(python, [`${root}pipeline/check_signs.py`, '--saloon', `${folder}/${car}_car.glb`], { encoding: 'utf8', timeout: 60_000 });
    assert.equal(status, 0, stderr);
  });
}
