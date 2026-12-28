// On every stair of the line, the walk line up and the walk line down keep far enough apart that two people going
// opposite ways pass without walking through each other. Keeping the lines off the stairs' walls brought them to
// 0.15 m at San Bruno, and people met 0.15 to 0.35 m apart, middle to middle, on the narrow stairs there, at Embarcadero,
// West Oakland and SFO. So no stair's lines may come nearer, for trains either way, than fixtures/stair_lines_apart.json
// lists (del Norte's tower stair is walked in one file), and a stair
// not listed not nearer than the nearest of those, 0.35 m at San Bruno. This measures the lines, not people: one who
// steps aside can still come nearer, so a change to the lines also wants people passing counted both ways.
// Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { stairLinesApart } from './stairLines.js';

const BEFORE = JSON.parse(readFileSync(new URL('../fixtures/stair_lines_apart.json', import.meta.url))); // m, by stair
const LEAST_APART_M = Math.min(...Object.values(BEFORE));
const ROUNDING_M = 1e-6;
const REMAKE = 'a stair moved or went: make the file again from sim/ (node test-models/stairLines.js > fixtures/stair_lines_apart.json) and compare';

test('on every stair the walk lines up and down stay apart for people passing each other, trains either way', () => {
  const now = stairLinesApart();
  const near = Object.entries(now).filter(([stair, m]) => m < (BEFORE[stair] ?? LEAST_APART_M) - ROUNDING_M)
    .map(([stair, m]) => `${stair}: ${m.toFixed(2)} m, before ${BEFORE[stair] ?? 'not listed'}`);
  assert.deepEqual(near, []);
  assert.deepEqual(Object.keys(BEFORE).filter((stair) => !(stair in now)), [], REMAKE);
});
