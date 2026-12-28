// Past each end of an underground island the space between the tracks is solid, and the platform floor stops at the end
// wall: no open dark floor between low walls past the platform's end, and no brick floor reaching
// through the end wall. scripts/platformEnds.mjs looks sideways from each track past each end, and for floor behind the
// end wall that a track can see. pipeline/platform_body.py (with platform_core.py) fills an open end when a station is
// installed; a model rebuilt without it fails here.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { checkPlatformEnds, endWall, throughCore } from '../scripts/platformEnds.mjs';

const LIST = new URL('../../assets/sf/models.json', import.meta.url);

test('past an underground island\'s ends the tracks run between solid walls, and no floor shows through the end wall',
  { skip: !existsSync(LIST) && 'no model list', timeout: 300_000 }, async () => {
    const results = await checkPlatformEnds();
    const checked = results.filter((r) => !r.skipped);
    assert.ok(checked.length >= 12, `only ${checked.length} underground islands checked`);
    const bad = checked.flatMap((r) => r.ends.filter((e) => e.openMetres || e.floor.length)
      .map((e) => `${r.station} ${e.end}: ${e.openMetres} m open between the tracks, ${e.floor.length} pieces of floor through the end wall`));
    assert.deepEqual(bad, [], 'run pipeline/platform_body.py NAME on these (node sim/scripts/platformEnds.mjs shows where)');
    const through = checked.filter((r) => r.lining.length).map((r) => `${r.station}: ${r.lining.length} lining crossings through the core`);
    assert.deepEqual(through, [], 'a core past an island\'s end stands in a bore: run pipeline/platform_body.py NAME on these');
  });

/** A flat face across the track at s, from l0 to l1 and 3 m high, as the script's triangles. */
const face = (s, l0, l1) => [[[s, l0, 1], [s, l1, 1], [s, l1, 4]], [[s, l0, 1], [s, l1, 4], [s, l0, 4]]]
  .map((corners) => ({ corners, n: [1, 0, 0], s0: s, s1: s }));

test('a column at the middle of the platform is not its end wall', () => {
  // Arrange: a 0.9 m column 8 m before a wall across the island, tracks 14 m apart, the platform's end at s 100
  const column = face(100, 6.55, 7.45);
  const wall = face(92, 3, 11);
  const place = { pEnd: 100, way: -1, sLast: 80, side: 1, sb: 14, top: 1 };
  // Act and assert
  assert.equal(endWall(column, place), null);
  assert.equal(endWall([...column, ...wall], place), 92);
});

test('Civic Center\'s platform runs on to the end wall the film shows', { skip: !existsSync(LIST) && 'no model list', timeout: 120_000 }, async () => {
  const [{ ends }] = await checkPlatformEnds(['Civic Center / UN Plaza']);
  const { wall } = ends.find((e) => e.end === 'south');
  assert.ok(Math.abs(wall - 8029.5) < 1, `end wall at s ${wall}, the film has it at 8029.5: pipeline/platform_core.py may have taken a column for it`);
});

/** A ring of a round bore about (l 0.31, h 1.61) with its skin 2.74 m out, from s0 to s1, as the script's triangles. */
function bore(s0, s1, r = 2.74, steps = 32) {
  const at = (k) => [0.31 + r * Math.cos((2 * Math.PI * k) / steps), 1.61 + r * Math.sin((2 * Math.PI * k) / steps)];
  return Array.from({ length: steps }, (_, k) => {
    const [[l0, h0], [l1, h1]] = [at(k), at(k + 1)];
    const n = [0, -(l0 + l1) / 2 + 0.31, -(h0 + h1) / 2 + 1.61].map((v) => v / r); // facing in, toward the track
    return [[[s0, l0, h0], [s1, l0, h0], [s1, l1, h1]], [[s0, l0, h0], [s1, l1, h1], [s0, l1, h1]]]
      .map((corners) => ({ corners, n, s0, s1, name: 'bore' }));
  }).flat();
}

/** The core's side toward the track: the face at l, from s0 to s1 and up to 4.7 m, facing the track. */
const coreSide = (l, s0, s1) => [[[s0, l, -0.45], [s1, l, -0.45], [s1, l, 4.7]], [[s0, l, -0.45], [s1, l, 4.7], [s0, l, 4.7]]]
  .map((corners) => ({ corners, n: [0, -1, 0], s0, s1, name: 'platform_core:core' }));

test('a core standing in a round bore has the lining through its side, one past the bore\'s skin has not', () => {
  // Arrange: the bore's skin reaches l 3.05; the core's side 2.76 m from the track stands inside it, 3.10 m stands behind it
  const lining = bore(100, 110);
  // Act
  const inside = throughCore(coreSide(2.76, 100, 110), lining);
  const behind = throughCore(coreSide(3.10, 100, 110), lining);
  const before = throughCore(coreSide(2.76, 110, 120), lining);
  // Assert: inside, the skin crosses the side where the bore's top curves in, near 0.4 and 2.8 m up
  assert.ok(inside.length > 0, 'the lining through the side was not found');
  assert.ok(inside.every((x) => x.h > 0.3 && x.h < 2.9), `crossings at h ${inside.map((x) => x.h.toFixed(2))}`);
  assert.deepEqual(behind, []);
  assert.deepEqual(before, [], 'a core that stops where the bore begins has nothing through it');
});
