// No near tile's street paint may get worse than it is today. pipeline/street_paint_check.py reads every
// near tile's <tile>_paint.npz in data/red_line/ground and counts, per tile, lines that cross lanes, solid lines between
// lanes of one direction, lines that stop or jump where two ways of a road meet, places where traffic both ways has no
// yellow line or median between it, and lines inside junction boxes. fixtures/street_paint.json holds today's counts:
// a count may only come down, and a tile not listed must have none. Needs the Python with numpy and shapely in
// tools/lidar/.venv and the built ground; skipped without them.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { test } from 'node:test';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PYTHON = join(ROOT, 'tools/lidar/.venv/bin/python');
const GROUND = join(ROOT, 'data/red_line/ground');
const MOST = JSON.parse(readFileSync(new URL('../fixtures/street_paint.json', import.meta.url))).most;
const tiles = existsSync(GROUND) ? readdirSync(GROUND).filter((f) => /^near_s.*_paint\.npz$/.test(f)) : [];
const skip = (!existsSync(PYTHON) && 'no tools/lidar/.venv') || (!tiles.length && 'no built ground');

test('no near tile has more street paint faults than today', { skip, timeout: 600_000 }, () => {
  const dir = mkdtempSync(join(tmpdir(), 'street-paint-'));
  try {
    const out = join(dir, 'check.json');
    const run = spawnSync(PYTHON, [join(ROOT, 'pipeline/street_paint_check.py'), '--json', out], { encoding: 'utf8' });
    assert.equal(run.status, 0, `street_paint_check.py exited ${run.status}: ${run.stderr}`);
    const seen = JSON.parse(readFileSync(out, 'utf8')).tiles;
    const worse = Object.entries(seen).flatMap(([tile, counts]) => Object.entries(counts)
      .filter(([kind, n]) => n > (MOST[tile]?.[kind] ?? 0))
      .map(([kind, n]) => `${tile} ${kind}: ${n} (today at most ${MOST[tile]?.[kind] ?? 0})`));
    assert.deepEqual(worse, [], 'tiles with more faults than fixtures/street_paint.json allows');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
