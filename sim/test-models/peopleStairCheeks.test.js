// On a stair whose width has room, both walk lines keep clear of the cheeks along its sides. The cheeks stand
// below the hip, where the floor map sees nothing, so keeping right only as far as the floor map is free can leave a
// line a few cm from one. Where moving both lines by the same amount clears them, they move together, so the distance
// between them stays what peopleStairPassing.test.js holds. Stairs too narrow for that keep their lines.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { floorOf, routeOf, asset } from './peopleStage.js';
import { isSolid, floorInRouteFrame } from '../src/peopleFloor.js';
import { openExits, exitRoute } from '../src/peopleFlow.js';
import { inRouteFrame } from '../src/peoplePlacement.js';

const MIN_ROOM_M = 0.15;
const ROWS_M = [-0.3, 0.4]; // just before a way's foot or top and just into it
const STEP_M = 0.05;

/** Room from l to the nearest solid cell one way (sign) on the rows, or 1 m; rows on the steps across the middle tell nothing. */
function roomSide(floor, exit, l, sign) {
  const into = exit.rise < 0 ? -exit.dir : exit.dir;
  let room = 1;
  for (const d of ROWS_M) {
    const s = exit.s + into * d;
    if (isSolid(floor, s, exit.l)) continue;
    for (let x = 0; x <= 1; x += STEP_M) if (isSolid(floor, s, l + sign * x)) { room = Math.min(room, x); break; }
  }
  return room;
}

/** Stairs whose lines come near a cheek although a shift of both by the same amount would clear them. */
function nearButRoomy(exits, floor, name, frame) {
  const out = [];
  for (const exit of openExits(exits, floor).filter((e) => e.kind === 'stair' && e.rise && !e.across)) {
    const rooms = [false, true].map((inward) => exitRoute(exit, exit.approach, floor, inward).at(-1).l)
      .map((l) => [roomSide(floor, exit, l, -1), roomSide(floor, exit, l, 1)]);
    const lo = Math.max(...rooms.map(([minus]) => MIN_ROOM_M - minus));
    const hi = Math.min(...rooms.map(([, plus]) => plus - MIN_ROOM_M));
    const near = Math.min(...rooms.flat());
    if (near < MIN_ROOM_M - 1e-9 && lo <= hi + 1e-9) out.push(`${name} ${frame} s ${exit.s.toFixed(1)}: ${near.toFixed(2)} m`);
  }
  return out;
}

test('stair lines keep clear of the cheeks wherever the stair has room for both', () => {
  const floors = asset('/people/floors.json');
  const near = [];
  let stations = 0;
  for (const name of new Set(routeOf('north').stations.map((s) => s.name))) {
    let station;
    try { station = floorOf(name); } catch { continue; } // a stop the people do not walk
    stations++;
    const { floor, ...platform } = station.platform;
    near.push(...nearButRoomy(station.exits, floor, name, 'north'));
    const southExits = inRouteFrame(platform, station.exits, 0, 0, -1, platform.side).exits;
    const southFloor = floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, -1);
    near.push(...nearButRoomy(southExits, southFloor, name, 'south'));
  }
  assert.ok(stations > 10, `only ${stations} stations checked`);
  assert.deepEqual(near, []);
});

test('at San Bruno, whose stairs have a handrail up the middle, each way has a half to itself', () => {
  const { exits, platform: { floor, ...platform } } = floorOf('San Bruno');
  const south = inRouteFrame(platform, exits, 0, 0, -1, platform.side).exits;
  const southFloor = floorInRouteFrame(asset('/people/floors.json').stations['San Bruno'], asset('/people/floors.json').cell, platform, 0, 0, -1);
  for (const [way, open, map] of [['north', openExits(exits, floor), floor], ['south', openExits(south, southFloor), southFloor]]) {
    const stairs = open.filter((e) => e.kind === 'stair');
    assert.equal(stairs.length, 4);
    for (const stair of stairs) {
      const [up, down] = [false, true].map((inward) => exitRoute(stair, stair.approach, map, inward));
      const right = (route) => (stair.rail - route.at(-1).l) * stair.dir; // up along +s the right hand is toward -l
      assert.ok(right(up) > 0.4 && right(down) < -0.4, `${way} s ${stair.s}: up ${right(up)}, down ${right(down)} m right of the rail`);
      for (const route of [up, down]) assert.ok([{ ...stair.approach, u: 0, mode: 'walk' }, ...route].filter((p) => p.mode === 'walk' && p.u === 0).some((p) => p.s !== stair.s && Math.abs(p.l - route.at(-1).l) < 1e-6), `${way} s ${stair.s}: they line up before their own half`);
    }
  }
});
