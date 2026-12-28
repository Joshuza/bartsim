// The window surrounds inside the Fleet of the Future have round corners. pipeline/round_frames.py looks for each point of the curves.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = `${root}tools/lidar/.venv/bin/python`;
const folder = process.env.SALOON_CARS ?? `${root}assets/train`;

for (const car of ['d', 'e']) {
  test(`fotf_${car}: the window surrounds have round corners`, { skip: !existsSync(python) && 'the measuring tools are not installed' }, () => {
    const { status, stderr } = spawnSync(python, [`${root}pipeline/round_frames.py`, car, '--check', `${folder}/fotf_${car}_car.glb`], { encoding: 'utf8', timeout: 60_000 });
    assert.equal(status, 0, stderr);
  });
}
