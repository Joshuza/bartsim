// The box at s -3984 to -3953 keeps its roof: the hill over it once dipped below the headwall and ended in a torn edge.
import assert from 'node:assert/strict';
import test from 'node:test';
import { checkMouths, describe } from '../scripts/mouth-gaps.mjs';

const CORNER_M2 = 1.0; // the outer corner at s -3984, seen only from the air: 0.9 m2, was 1.1

test('the hill closes round both tracks at the ends of the box at s -3984 to -3953', () => {
  const mouths = checkMouths(-3990, -3945, process.env.BOX_ASSETS ? new URL(`file://${process.env.BOX_ASSETS}/`) : undefined);
  assert.equal(mouths.length, 4, 'two tracks, two ends');
  for (const m of mouths) {
    const most = Math.round(m.s) === -3984 ? CORNER_M2 : 0;
    const open = Object.values(m.found).reduce((sum, f) => sum + f.m2, 0);
    assert.ok(open <= most, `${describe(m)} (at most ${most} m2)`);
  }
});
