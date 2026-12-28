// While a train boards, two people of the same look seldom end up side by side. The waiting crowd is dealt apart
// (peopleTwins.test.js); the tests of each train (peopleTwinsBoarding*.test.js) follow every stop of the line both ways
// at a busy morning and evening hour, through the 25 s the doors are open, and count the pairs of one look on one
// platform side under NEAR_M apart. People in a doorway are left out: they are in the car a moment later. A pair is
// counted once, however long it lasts.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { setTrain } from '../src/config.js';
import { isInTrain, peopleAt, routeOf } from './peopleStage.js';

const NEAR_M = 3; // closer than this, two people of one look read as twins
const CLOSE_M = 1; // closer than this, they read as one figure drawn twice
const [OPENS_S, SHUTS_S] = [20, 45]; // the doors at the stop (peopleStage.js)
const FPS = 10;
const STEP_S = 0.5; // looked at this often
// the most pairs an hour may have, under NEAR_M and under CLOSE_M: about halfway between a crowd drawn without the rule that keeps copies apart and with it, as
// any change to the crowd moves them a little. Without it, fotf had 73 and 11 at 08:00 and 54 and 14 at 17:30, legacy 67
// and 12, and 75 and 20; with it 32 and 0, 17 and 2, 39 and 4 to 8, 31 and 10. A crowd of 16 looks pouring off a
// train at Montgomery at 08:00 cannot all keep 3 m from their copies.
// fotf at 08:00 is counted over the first VISITS visits, as each draws the crowd anew (peopleStage.js peopleAt): the first
// visit alone depends on its draw. Over visits 1 to 8 it had 3, 6, 7, 6, 9, 9,
// 8 and 10 under CLOSE_M, and 30, 40, 43, 39, 37, 49, 39 and 48 under NEAR_M. Choosing the looks of those who get off
// against the last few off, or by their way out, did no better: in the line for a stair, 0.5 m apart, one of the 16 looks
// is often among the nearest few. Its limits follow the rule above from the mean of those eight, 7.25 and 40.6 a visit, so
// 22 and 122 for three (spread about 4 and 11), and without the rule, 11 and 73 a visit: about halfway, so every three of the
// eight visits pass and a crowd drawn without the rule would not.
const VISITS = { fotf: { '08:00': 3 } };
const MOST = {
  fotf: { '08:00': { pairs: 160, close: 28 }, '17:30': { pairs: 35, close: 8 } },
  legacy: { '08:00': { pairs: 53, close: 10 }, '17:30': { pairs: 50, close: 15 } },
};

/** The look-alike pairs under NEAR_M at one stop, as their nearest distances. */
async function pairsAt(name, way, time, visit) {
  const { people, frame, doorsS } = await peopleAt(name, way, time, visit);
  const nearest = new Map();
  for (let i = 0; i < SHUTS_S * FPS; i++) {
    const t = i / FPS;
    frame(t);
    if (t < OPENS_S || i % (STEP_S * FPS)) continue;
    const here = people.where().filter((p) => p.station === name && !/^(in|gone|left)$/.test(p.state) && !isInTrain(doorsS, p.s, t));
    for (const [a, p] of here.entries()) for (const q of here.slice(0, a)) {
      if (p.variant !== q.variant || p.side !== q.side) continue;
      const d = Math.hypot(p.s - q.s, p.l - q.l), key = [p.id, q.id].sort().join(' ');
      if (d < NEAR_M && d < (nearest.get(key) ?? Infinity)) nearest.set(key, d);
    }
  }
  return [...nearest.values()];
}

/** One test for each hour of MOST, for train (config.js TRAINS). */
export function boardingTests(train) {
  setTrain(train);
  for (const [time, most] of Object.entries(MOST[train])) {
    test(`${train} at ${time}: look-alikes keep apart while people board, every stop both ways`, async () => {
      const found = [];
      for (let visit = 1; visit <= (VISITS[train]?.[time] ?? 1); visit++) for (const way of ['north', 'south']) for (const station of routeOf(way).stations) {
        for (const d of await pairsAt(station.name, way, time, visit)) found.push({ at: `${station.name} ${way}${visit > 1 ? `, visit ${visit}` : ''}`, d });
      }
      const list = found.map((f) => `${f.at} ${f.d.toFixed(1)} m`);
      const close = list.filter((_, k) => found[k].d < CLOSE_M);
      assert.ok(close.length <= most.close, `${close.length} look-alike pairs under ${CLOSE_M} m:\n${close.join('\n')}`);
      assert.ok(found.length <= most.pairs, `${found.length} look-alike pairs under ${NEAR_M} m:\n${list.join('\n')}`);
    });
  }
}
