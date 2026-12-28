// People coming down into a station do not stand on one another at the head of a stair: the real
// src/people.js runs a stop at Montgomery Street, northbound, at 17:30. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

const FPS = 30;
const CLOSE_M = 0.3; // closer than this, in plan and in height, two people pass through each other

test('people arriving at a stair head wait out of sight, not on the spot where someone already stands', async () => {
  const { people, frame, station } = await peopleAt('Montgomery Street', 'north');
  let floorU = null;
  const pairs = new Set();
  const seen = new Set();
  for (let f = 0; f < 75 * FPS; f++) {
    frame(f / FPS);
    const rows = people.where().filter((p) => p.station === station.name);
    floorU ??= rows.find((p) => p.state === 'waiting')?.u ?? null;
    for (const p of rows) if (p.state === 'arriving') seen.add(p.id);
    if (floorU === null) continue;
    const off = rows.filter((p) => p.state === 'arriving' && Math.abs(p.u - floorU) > 0.05);
    for (let i = 0; i < off.length; i++) {
      for (let j = i + 1; j < off.length; j++) {
        const [a, b] = [off[i], off[j]];
        if (Math.abs(a.u - b.u) < CLOSE_M && Math.hypot(a.s - b.s, a.l - b.l) < CLOSE_M) pairs.add(`${a.id} ${b.id} at s ${a.s.toFixed(2)} l ${a.l.toFixed(2)} u ${a.u.toFixed(2)}`);
      }
    }
  }
  assert.ok(seen.size > 20, `${seen.size} came down to the platform`);
  assert.deepEqual([...pairs], [], 'nobody coming down stands in someone else');
});
