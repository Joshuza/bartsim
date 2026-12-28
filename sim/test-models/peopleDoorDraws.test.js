// How many people get off at each door is the same at every frame rate: the doors draw from a stream of their own,
// not from the one that people coming in draw on every frame. The real src/people.js runs one stop. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

const RATES = [10, 60];
const UNTIL_S = 44; // just before the doors shut

/** How many got off at each door, front door first. */
async function gotOffAt(name, fps) {
  const { people, frame, doorsS } = await peopleAt(name, 'north');
  const seen = new Set();
  const byDoor = doorsS.map(() => 0);
  for (let i = 0; i <= UNTIL_S * fps; i++) {
    frame(i / fps);
    for (const { id, state, station, s } of people.where()) {
      if (state !== 'alighting' || station !== name || seen.has(id)) continue;
      seen.add(id);
      const gaps = doorsS.map((door) => Math.abs(door - s));
      byDoor[gaps.indexOf(Math.min(...gaps))] += 1;
    }
  }
  return byDoor;
}

for (const name of ['Powell Street', 'MacArthur']) {
  test(`${name}: the same number get off at each door at ${RATES.join(', ')} frames a second`, async () => {
    const [slow, fast] = await Promise.all(RATES.map((fps) => gotOffAt(name, fps)));
    assert.ok(fast.reduce((sum, n) => sum + n, 0) > 5, 'too few get off to tell');
    assert.deepEqual(slow, fast);
  });
}
