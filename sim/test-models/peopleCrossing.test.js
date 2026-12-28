// Somebody getting off never walks through anybody else on the platform, at any Red line station, either way.
// At Downtown Berkeley one getting off walked through a passenger running for the train once the floor map was read
// again: the steps taken after the walkers' look-ahead (a turn that would be a step backward, a step round those
// standing) took them into each other. The real src/people.js runs one stop of the train at each station.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { floorOf, peopleAt, routeOf } from './peopleStage.js';

const BODIES_MEET_M = 0.25; // two people whose middles are this close stand in each other (peopleDoors.test.js)
const SECONDS = 45;
const FPS = 30;
const BUSY_STATIONS = 15; // of the line's 24, those where enough people got off to tell

/** Each meeting of one getting off and one who is not boarding, on the platform floor: second, states, gap. */
async function meetings(name, way) {
  const { people, frame } = await peopleAt(name, way);
  const floor = floorOf(name).platform.top;
  const found = [];
  let off = 0;
  for (let i = 0; i < SECONDS * FPS && found.length < 3; i++) {
    frame(i / FPS);
    const everyone = people.where();
    const there = everyone.filter((p) => Math.abs(p.u - floor) < 0.1); // not those on the stairs
    for (const p of there) {
      if (p.state !== 'alighting') continue;
      off += 1;
      for (const o of there) {
        if (o === p || o.state === 'boarding' || o.state === 'alighting' || o.side !== p.side) continue;
        const gap = Math.hypot(p.s - o.s, p.l - o.l);
        if (gap <= BODIES_MEET_M) found.push(`${name} ${way ?? 'alone'}, second ${(i / FPS).toFixed(1)}: one getting off ${gap.toFixed(2)} m from one ${o.state}`);
      }
    }
  }
  return { found, off };
}

// undefined: the station on its own, as peopleDoors.test.js sets it up; north and south: on the line the way the game drives it
for (const way of [undefined, 'north', 'south']) {
  test(`${way ? `going ${way}` : 'each station on its own'}: nobody getting off walks through anybody`, async () => {
    const found = [];
    let busy = 0;
    for (const station of routeOf(way ?? 'north').stations) {
      const seen = await meetings(station.name, way);
      found.push(...seen.found);
      if (seen.off >= 30) busy += 1;
    }
    assert.deepEqual(found, []);
    assert.ok(busy >= BUSY_STATIONS, `only ${busy} stations had people getting off`);
  });
}
