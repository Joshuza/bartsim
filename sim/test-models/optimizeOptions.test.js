// scripts/optimize-models.mjs writes into the assets folder, so an option it does not know must stop it first.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

test('an unknown option prints the usage, fails, and touches nothing', () => {
  const assets = mkdtempSync(join(tmpdir(), 'optimize-')); // an empty folder, never the real one
  try {
    const script = fileURLToPath(new URL('../scripts/optimize-models.mjs', import.meta.url));
    const run = spawnSync(process.execPath, [script, '--help'], { env: { ...process.env, BARTSIM_ASSETS: assets }, encoding: 'utf8' });
    assert.equal(run.status, 1);
    assert.match(run.stderr, /Usage: npm run optimize/);
    assert.deepEqual(readdirSync(assets), []);
  } finally {
    rmSync(assets, { recursive: true });
  }
});

test('the self-check passes: which models are rounded and which keep full precision', () => {
  const script = fileURLToPath(new URL('../scripts/optimize-models.mjs', import.meta.url));
  const run = spawnSync(process.execPath, [script, '--check'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
  assert.match(run.stdout, /self-check passed/);
});

test('where two faces share a plane or nearly, the one in front stays, such as a window on its wall', () => {
  const at = (path) => fileURLToPath(new URL(`../../${path}`, import.meta.url));
  const run = spawnSync(at('tools/lidar/.venv/bin/python'), [at('pipeline/cut_overlaps.py'), '--test'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
});
