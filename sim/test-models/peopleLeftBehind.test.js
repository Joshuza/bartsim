// A train with full cars leaves part of its doors' lines behind, and those left wait where they stood for the next
// train; at a quiet station everyone fits (riders on Reddit: at Embarcadero a
// packed train leaves a line behind it). The real src/people.js runs one stop at 17:30.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

// a rider left waiting may still step aside for someone walking past (people.js inTheWay), but not walk off: one caught
// mid-step is 'arriving' to a spot this near (the lines by the doors are dense, and walkers squeeze past)
const NEAR_THEIR_PLACE_M = 3;
const STILL_THERE = ['waiting', 'arriving'];

/**
 * Who stood in a door's line as the doors shut, and which of them waited from then on, still near their place
 * 30 seconds later (riders sent off to wait elsewhere walk first: 'arriving').
 */
async function leftBehind(name) {
  const { people, frame } = await peopleAt(name);
  let lines = [];
  let shut = new Map();
  for (let i = 0; i <= 75 * 30; i++) {
    frame(i / 30);
    if (i === 45 * 30 - 1) lines = people.where().filter((p) => p.state === 'queued');
    if (i === 45 * 30) shut = new Map(people.where().map((p) => [p.id, p.state]));
  }
  const after = new Map(people.where().map((p) => [p.id, p]));
  const stayed = lines.filter((p) => STILL_THERE.includes(shut.get(p.id)) && STILL_THERE.includes(after.get(p.id)?.state)
    && Math.hypot(after.get(p.id).s - p.s, after.get(p.id).l - p.l) < NEAR_THEIR_PLACE_M);
  return { lines, stayed };
}

test('Embarcadero, a packed train from Montgomery: part of each line is left, and waits in place for the next train', async () => {
  // the evening's trains into Embarcadero half as full again as BART's hourly average for 17:00 to 18:00 (85 a car)
  const real = globalThis.testPeople.asset;
  globalThis.testPeople.asset = (url) => {
    const data = real(url);
    if (url === '/people/rider_load.json') data.north['Montgomery Street'] = data.north['Montgomery Street'].map((n) => n * 1.5);
    return data;
  };
  try {
    const { lines, stayed } = await leftBehind('Embarcadero');
    assert.ok(stayed.length >= 3, `${stayed.length} of the ${lines.length} in a line when the doors shut stayed for the next train`);
    assert.equal(stayed.length, lines.length, 'everyone still in a line when the doors shut keeps their place');
  } finally {
    globalThis.testPeople.asset = real;
  }
});

test('Glen Park at 17:30: the cars have room, so nobody is left behind', async () => {
  const { lines } = await leftBehind('Glen Park');
  assert.equal(lines.length, 0, `${lines.length} still in a line when the doors shut`);
});
