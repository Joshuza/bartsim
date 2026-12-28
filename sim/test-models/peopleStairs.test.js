// At a stair those going up and those coming down never wait for each other for good, and nobody stands on anybody
// At these stops the riders who got off once stood in front of a stair till the end: a line waiting to
// go up and the ones come down (or a patrolling guard) stopped for each other at the one place in front of its foot, a
// rider wedged at a stairwell wall's corner at Richmond, and at Downtown Berkeley those climbing to the landing stepped
// up onto the ones waiting there; at 18:30 the head of the line and one come down stood 0.28 m apart, and every step
// either took leaned a few mm toward the other, so each was stopped for good.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

const SECONDS = 180; // the doors open from second 20 to 45; by now the last of them is long out
const FPS = 10;
const ON_TOP_M = 0.1; // two people's middles this near are one standing on the other
const ON_TOP_FRAMES = 10; // a second of it in all: two brushing by for a frame or two is not standing on each other
const STOPS = [
  ['Downtown Berkeley', 'north', '17:30'], ['Downtown Berkeley', 'south', '08:30'], ['16th Street / Mission', 'south', '07:30'],
  ['24th Street / Mission', 'south', '17:30'], ['Richmond', 'north', '17:30'], ['Downtown Berkeley', 'north', '18:30'],
];

test('at a stair everyone who gets off walks out, and nobody stands on anybody', async () => {
  const faults = [];
  for (const [name, way, time] of STOPS) {
    const { people, frame } = await peopleAt(name, way, time);
    let onTop = 0;
    for (let i = 0; i <= SECONDS * FPS; i++) {
      frame(i / FPS);
      const here = people.where().filter((p) => p.station === name && p.state !== 'boarding');
      for (let a = 0; a < here.length; a++) {
        for (let b = a + 1; b < here.length; b++) {
          const [p, q] = [here[a], here[b]];
          if (Math.abs(p.u - q.u) < ON_TOP_M && Math.hypot(p.s - q.s, p.l - q.l) < ON_TOP_M) onTop++;
        }
      }
    }
    const still = people.where().filter((p) => p.state === 'alighting' && p.station === name);
    if (still.length) faults.push(`${name} going ${way} at ${time}: ${still.length} still in the station, first at s ${still[0].s.toFixed(1)} l ${still[0].l.toFixed(1)}`);
    if (onTop > ON_TOP_FRAMES) faults.push(`${name} going ${way} at ${time}: two stood on each other for ${onTop} frames`);
  }
  assert.deepEqual(faults, []);
});
