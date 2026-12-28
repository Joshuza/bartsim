// How far apart the walk lines up and down run on every stair of the line, for trains either way: the frame of a
// southbound train mirrors the platform and its floor, and a line on a cell's edge can come out a few cm nearer that way.
// peopleStairPassing.test.js holds them against fixtures/stair_lines_apart.json; to make that file again, from sim/:
//   node test-models/stairLines.js > fixtures/stair_lines_apart.json
import { floorOf, routeOf, asset } from './peopleStage.js';
import { openExits, exitRoute } from '../src/peopleFlow.js';
import { inRouteFrame } from '../src/peoplePlacement.js';
import { floorInRouteFrame } from '../src/peopleFloor.js';

/** Up and down lines apart (m) on each stair of one frame, by the stair's s and l in the north frame. */
function apartIn(exits, floor, north) {
  const out = new Map();
  for (const exit of openExits(exits, floor).filter((e) => e.kind === 'stair' && e.rise)) {
    const [up, down] = [false, true].map((inward) => exitRoute(exit, exit.approach, floor, inward).at(-1).l);
    out.set(north(exit), Math.abs(up - down));
  }
  return out;
}

/** For each stair, named `station s <s> l <l>` (north frame), the nearer of its two frames' distances between the lines. */
export function stairLinesApart() {
  const floors = asset('/people/floors.json');
  const apart = {};
  for (const name of new Set(routeOf('north').stations.map((s) => s.name))) {
    let station;
    try { station = floorOf(name); } catch { continue; } // a stop the people do not walk
    const { floor, ...platform } = station.platform;
    const key = (s, l) => `${name} s ${s.toFixed(1)} l ${l.toFixed(2)}`;
    const mirror = platform.kind !== 'side';
    const north = apartIn(station.exits, floor, (e) => key(e.s, e.l));
    const southExits = inRouteFrame(platform, station.exits, 0, 0, -1, platform.side).exits;
    const southFloor = floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, -1);
    const south = apartIn(southExits, southFloor, (e) => key(-e.s, mirror ? 2 * platform.centre - e.l : e.l));
    for (const [stair, m] of north) {
      if (!south.has(stair)) throw new Error(`${stair} has no stair in the southbound frame under that name`);
      apart[stair] = Math.min(m, south.get(stair));
    }
  }
  return apart;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const down = Object.fromEntries(Object.entries(stairLinesApart()).map(([k, m]) => [k, Math.floor(m * 100 + 1e-6) / 100])); // to the cm below
  console.log(JSON.stringify(down, null, 1));
}
