// When a train's doors shut while its lines still move, whoever is in a doorway goes on in, and everyone else, in a line
// or still stepping up to the door, stays on the platform (doorsShut). The doors shut at second 25 here, five
// seconds after they open, so the lines are still full: at the default 45 nobody is short of a doorway by then.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { pastEdge } from '../src/peopleFlow.js';
import { floorOf, peopleAt } from './peopleStage.js';

const FPS = 20;
const SHUT_S = 25;
const DOORWAY_M = -0.35; // past the threshold, boardRoute's first point 0.4 m inside the edge, they are in the doorway
const SHORT_M = -0.6; // short of it they are still on their way to the door
// three crowds at each stop: in one of six crowds nobody is still stepping up to a door at that second
const VISITS = [1, 2, 3];

/** Who was where in the last frame before the doors shut, and which of them went aboard in the 10 s after. */
async function shutAt(name, time, visit) {
  const { people, frame } = await peopleAt(name, 'north', time, visit, SHUT_S);
  const { platform } = floorOf(name);
  const before = new Map();
  for (let i = 0; i < SHUT_S * FPS; i++) frame(i / FPS);
  for (const p of people.where()) {
    if (p.station !== name) continue;
    const past = pastEdge(platform, p.side, p.l);
    if (p.state === 'queueing' || p.state === 'queued') before.set(p.id, 'line');
    else if (p.state === 'boarding' && past > DOORWAY_M) before.set(p.id, 'doorway');
    else if (p.state === 'boarding' && past < SHORT_M) before.set(p.id, 'short');
  }
  const aboard = new Set();
  for (let i = SHUT_S * FPS; i < (SHUT_S + 10) * FPS; i++) {
    const was = new Map(people.where().map((p) => [p.id, p.state]));
    frame(i / FPS);
    const now = new Set(people.where().map((p) => p.id));
    for (const [id, state] of was) if (state === 'boarding' && !now.has(id)) aboard.add(id);
  }
  return { before, aboard };
}

test(`doors shutting on moving lines: the doorway goes in, the lines and those stepping up stay out`, async () => {
  const seen = { line: 0, short: 0, doorway: 0 };
  for (const [name, time] of [['Powell Street', '17:30'], ['Embarcadero', '17:30']]) for (const visit of VISITS) {
    const { before, aboard } = await shutAt(name, time, visit);
    for (const [id, where] of before) {
      seen[where] += 1;
      if (where === 'doorway') assert.ok(aboard.has(id), `${name}, visit ${visit}: rider ${id} in a doorway as the doors shut was sent back`);
      else assert.ok(!aboard.has(id), `${name}, visit ${visit}: rider ${id} ${where === 'line' ? 'in a line' : 'stepping up to a door'} went aboard after the doors shut`);
    }
  }
  // the stops must show all three, or the test would pass on a rule it never met
  for (const [where, count] of Object.entries(seen)) assert.ok(count > 0, `nobody ${where} as the doors shut: ${JSON.stringify(seen)}`);
});
