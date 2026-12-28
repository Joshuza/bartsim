// Someone waiting at a door's line for another train steps out of its front while this train's doors are open, so the
// people getting off and on have the line to themselves. Real riders who wait for a different train stand clear of the
// doors (Civic Center: a woman with a backpack stood at the open door the whole stop). The real src/people.js runs one stop.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { STAND_BACK_M } from '../src/peoplePlacement.js';
import { floorOf, peopleAt } from './peopleStage.js';

const OPENS_S = 20; // peopleStage.js: the doors open at 20 s and shut at 45 s
const SHUTS_S = 45;
const SETTLE_S = 8; // time to step aside after the doors open
const BESIDE_DOOR_M = 2.5; // a door's lines stand 1.4 and 2.15 m to either side of its middle (peoplePlacement.js LINE_FLANK_M)
const FRONT_M = STAND_BACK_M + 0.8; // the front row of a line, from the yellow strip

/** Who stands waiting, not boarding, at the front of an open door's line, from SETTLE_S after the doors open until they shut. */
async function atOpenDoors(name, time) {
  const { people, frame, doorsS } = await peopleAt(name, undefined, time);
  const { platform } = floorOf(name);
  const fromStrip = (side, l) => (side === 'near' ? l : 2 * platform.centre - l) - platform.strip;
  const openSides = new Set();
  const found = [];
  let checked = 0;
  for (let i = 0; i < SHUTS_S * 10; i++) {
    const t = i / 10;
    frame(t);
    const everyone = people.where();
    for (const p of everyone) if (['queued', 'queueing', 'boarding'].includes(p.state)) openSides.add(p.side);
    if (t < OPENS_S + SETTLE_S) continue;
    for (const p of everyone) {
      if (p.state !== 'waiting' || !openSides.has(p.side)) continue;
      checked += 1;
      const door = doorsS.find((d) => Math.abs(d - p.s) < BESIDE_DOOR_M);
      if (door !== undefined && fromStrip(p.side, p.l) < FRONT_M) found.push({ t, id: p.id, off: p.s - door });
    }
  }
  return { found, checked };
}

test('while the doors are open nobody waiting for another train stands at the front of a door line', async () => {
  let checked = 0;
  // 17:00 too: at Montgomery then the rows behind the lines fill, and the room left is among its stairs (Play faults lane)
  for (const [name, time] of [['Civic Center / UN Plaza'], ['Powell Street'], ['Montgomery Street'], ['Montgomery Street', '17:00'], ['Embarcadero']]) {
    const { found, checked: n } = await atOpenDoors(name, time);
    checked += n;
    const who = new Set(found.map((f) => f.id));
    const first = found[0];
    assert.equal(who.size, 0, `${name} ${time ?? '17:30'}: ${who.size} waiting at the front of an open door's line, first ${first?.id} at ${first?.t.toFixed(1)} s, ${first?.off.toFixed(2)} m from the door`);
  }
  assert.ok(checked > 0, 'nobody waited on a side with open doors, which tells nothing');
});
