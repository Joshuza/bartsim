// What has to stay clear on every Red Line platform, for pipeline/place_dressing.py and test-models/stationDressing.test.js:
// the places cameras stand at, the doors of a stopped train, and the feet of the stairs. Run it to print them all as JSON:
//   node scripts/platform-keep-clear.mjs        in sim/
import { CAR, TRAIN } from '../src/config.js';
import { LOWER_LEVEL, doorOffsets } from '../src/peoplePlacement.js';
import { outsideStands } from '../src/views/places.js';
import { PLACES } from '../src/views/placesTable.js';
import { asset, floorOf, redStation, routeOf } from '../test-models/peopleStage.js';

/**
 * In the Red north frame, as assets/people/floors.json: s along the track, l metres from it toward the platform.
 * @param {string} name as in floors.json; a lower level has only the trains toward Millbrae
 * @returns {{platform: object, stands: {s: number, l: number}[], doors: {near: number[], far: number[]}, exits: {s: number, l: number}[]}}
 */
export function keepClear(name) {
  const { platform, exits } = floorOf(name);
  const { floor, ...sizes } = platform;
  const lower = name.endsWith(LOWER_LEVEL);
  const { s_center: middle } = redStation(name);
  const stands = [];
  const doors = { near: [], far: [] };
  for (const way of lower ? ['south'] : ['north', 'south']) {
    const track = routeOf(way);
    const station = track.stations.find((st) => st.name === name.replace(LOWER_LEVEL, ''));
    const sign = way === 'south' || station.reverse ? -1 : 1; // every train turns back at SFO: its s runs against this frame both ways
    const mirrored = sign < 0 && !station.reverse && !lower && (platform.kind ?? 'island') === 'island';
    const s = (x) => middle + sign * (x - station.s_center);
    const l = (x) => (mirrored ? 2 * platform.centre - x : x);
    const front = track.stopPoint(station);
    for (const [inM, from, frontOnly] of outsideStands(station.name)) {
      for (const at of frontOnly ? [front - inM] : [front - inM, front - TRAIN.lengthM + inM]) stands.push({ s: s(at), l: l(from) });
    }
    // and Trackside's spot for a train that fills the platform, with its front at the end
    for (const [inM, from, frontOnly] of outsideStands(station.name, { north: PLACES[way], south: PLACES[way] }, 0)) {
      if (frontOnly && inM < TRAIN.lengthM) stands.push({ s: s(station.s_platform_end - inM), l: l(from) });
    }
    doors[mirrored ? 'far' : 'near'].push(...doorOffsets(CAR.count).map((d) => s(front - d)));
  }
  return { platform: sizes, stands, doors, exits: exits.map((exit) => ({ s: exit.s, l: exit.l })) };
}

if (process.argv[1] === import.meta.filename) {
  console.log(JSON.stringify(Object.fromEntries(Object.keys(asset('/people/floors.json').stations).map((name) => [name, keepClear(name)]))));
}
