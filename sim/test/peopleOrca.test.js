// How walkers keep clear of each other on the platform (sim/src/peopleOrca.js), on a bare floor.
import assert from 'node:assert/strict';
import test from 'node:test';
import { keepClear, moved, STEERING_START } from '../src/peopleOrca.js';

const DT = 1 / 30;
const PACE = 1.3;

/** Walk everyone in `walkers` toward their goal for `seconds`, calling `each` after every frame; returns the closest any two came. */
function walk(walkers, people, seconds, each = () => {}) {
  let closest = Infinity;
  for (let i = 0; i < seconds / DT; i++) {
    const now = i * DT;
    for (const p of walkers) {
      const ds = p.goal.s - p.s;
      const dl = p.goal.l - p.l;
      const left = Math.hypot(ds, dl);
      if (left < 0.05) continue;
      p.stepPace = Math.min(PACE, left / DT);
      const was = { s: p.s, l: p.l };
      const v = keepClear(p, people, p.goal, false, now, DT);
      p.s += v[0] * DT;
      p.l += v[1] * DT;
      moved(p, was, now, DT);
      // how far it strays from the straight line it would walk alone
      if (p.line) p.strayed = Math.max(p.strayed ?? 0, Math.abs(p[p.line.key] - p.line.at));
    }
    for (const a of people) for (const b of people) if (a !== b) closest = Math.min(closest, Math.hypot(a.s - b.s, a.l - b.l));
    each();
  }
  return closest;
}

const person = (state, s, l, goal, line) => ({ ...STEERING_START, state, s, l, h: 0, goal, line });

test('two walkers meeting head on pass each other and keep at least 0.3 m apart', () => {
  const a = person('arriving', 0, 0, { s: 8, l: 0 });
  const b = person('arriving', 8, 0.05, { s: 0, l: 0.05 });
  const closest = walk([a, b], [a, b], 12);
  assert.ok(closest >= 0.3, `they came within ${closest.toFixed(2)} m`);
  assert.ok(a.s > 7.5 && b.s < 0.5, 'both got where they were going');
});

// someone standing dead ahead only slows a walker in ORCA; held up, it asks them to step aside (people.js)
test('a walker goes round someone standing a little off its way', () => {
  const a = person('arriving', 0, 0, { s: 6, l: 0 });
  const standing = person('waiting', 3, 0.15, null);
  const closest = walk([a], [a, standing], 10);
  assert.ok(closest >= 0.3, `it came within ${closest.toFixed(2)} m`);
  assert.ok(a.s > 5.5, 'it got past');
});

test('a rider getting off goes through first, near its line, and the one crossing its way waits for it', () => {
  const off = person('alighting', 0, 0, { s: 0, l: 6 }, { key: 's', at: 0 }); // straight out from the door
  const by = person('arriving', -3, 3, { s: 3, l: 3 }, { key: 'l', at: 3 }); // across its way, timed to meet it
  let first = null; // who crossed the other's line first
  const closest = walk([off, by], [off, by], 8, () => {
    if (!first && off.l > 3) first = 'off';
    if (!first && by.s > 0) first = 'by';
  });
  assert.equal(first, 'off');
  assert.ok(closest >= 0.3, `they came within ${closest.toFixed(2)} m`);
  assert.ok((off.strayed ?? 0) < 0.25, `the rider getting off strayed ${(off.strayed ?? 0).toFixed(2)} m from its line`);
  assert.ok(off.l > 5.5 && by.s > 2.5, 'both got where they were going');
});

test('the velocity comes back in one array, the same each call: nothing new is made per walker', () => {
  const a = { ...person('arriving', 0, 0, { s: 1, l: 0 }), stepPace: 1 };
  const b = { ...person('arriving', 1, 0, { s: 0, l: 0 }), stepPace: 1 };
  const first = keepClear(a, [a, b], a.goal, false, 0, DT);
  assert.equal(keepClear(b, [a, b], b.goal, false, 0, DT), first);
});
