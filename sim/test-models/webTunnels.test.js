// The web copies of the tunnels close at their joints. Pieces of 250 m meet edge to edge, and each used to be rounded on
// a grid of its own, so cracks of 1 to 3 mm let the sky through. Now all share one grid that lies still in the world
// (roundOnWorldGrid in scripts/optimize-models.mjs), and pipeline/stitch_joints.py gives both sides of a joint the same corners.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const ROOT = new URL('../../', import.meta.url).pathname;
const TUNNELS = `${ROOT}assets/sf/tunnels/`;
const STEPS_OF_A_METRE = 256;

test('every web copy of a tunnel stands on the one grid', () => {
  const copies = readdirSync(TUNNELS).filter((name) => name.endsWith('.web.glb'));
  assert.ok(copies.length > 40, 'the tunnels have web copies');
  const off = [];
  for (const file of copies) {
    const glb = readFileSync(TUNNELS + file);
    const tree = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)));
    for (const { name, mesh, translation = [0, 0, 0], scale = [1, 1, 1] } of tree.nodes) {
      if (mesh === undefined) continue;
      const steps = scale[0] * STEPS_OF_A_METRE; // 1, or 2 or 4 for a mesh too long for 16 bits
      const whole = [1, 2, 4].includes(steps) && scale.every((v) => v === scale[0]) && translation.every((v) => Number.isInteger(v / scale[0]));
      if (!whole) off.push(`${file} ${name}`);
    }
  }
  assert.deepEqual(off, []);
});

test('both sides of a joint get the same corners', () => {
  assert.equal(execFileSync(`${ROOT}tools/lidar/.venv/bin/python`, [`${ROOT}pipeline/stitch_joints.py`, '--test'], { encoding: 'utf8' }).trim(), 'ok');
});
