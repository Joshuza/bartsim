// How the waiting crowd stands: at rush hour in short lines either side of the door marks, thicker by the
// stairs and escalators and thinner at the platform ends, with the ways out of the doors and stairs kept clear.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CAR } from '../src/config.js';
import { EXITS, openExits } from '../src/peopleFlow.js';
import { floorInRouteFrame } from '../src/peopleFloor.js';
import { PLATFORMS, crowdAt, doorOffsets, inDoorPath, isWaitingSpot, placeCrowd, seededRandom } from '../src/peoplePlacement.js';

const centerline = JSON.parse(readFileSync(new URL('../../assets/sf/centerline.json', import.meta.url), 'utf8'));
const ridership = JSON.parse(readFileSync(new URL('../../assets/people/ridership.json', import.meta.url), 'utf8'));
const floors = JSON.parse(readFileSync(new URL('../../assets/people/floors.json', import.meta.url), 'utf8'));
const EXIT_CLEAR_M = 1.1; // people.js: nobody waits this near the foot of a stair or escalator
const LINE_FLANK_M = [1.4, 2.15]; // peoplePlacement.js: a door's lines stand two abreast, this far either side of its mark

const platformOf = (name) => ({ ...PLATFORMS[name], floor: floorInRouteFrame(floors.stations[name], floors.cell, PLATFORMS[name], 0, 0, 1) });

/** One visit's crowd at a station as people.js activate places it, the train stopped with its head 3 m short of the end. */
function visit(name, hour, seed) {
  const station = centerline.stations.find((s) => s.name === name);
  const platform = platformOf(name);
  const exits = openExits(EXITS[name], platform.floor);
  const { s_platform_start: p0, s_platform_end: p1 } = station;
  const near = doorOffsets(CAR.count).map((d) => p1 - 3 - d).filter((s) => s > p0 && s < p1);
  const marks = { near, far: near.map((s) => p0 + p1 - s) };
  const both = crowdAt(ridership.stations[name], hour);
  const counts = { near: Math.round(both.near), far: Math.round(both.far) };
  const inTheWay = (s, l) => inDoorPath(platform, marks, s, l) || exits.some(({ approach }) => Math.hypot(approach.s - s, approach.l - l) < EXIT_CLEAR_M);
  const crowd = placeCrowd(platform, station, counts, seededRandom(seed), inTheWay, { marks, exitsS: exits.map((e) => e.approach.s) });
  return { station, platform, exits, marks, counts, inTheWay, crowd };
}

const inLine = (p, marks) => marks[p.side].some((m) => LINE_FLANK_M.some((f) => Math.abs(Math.abs(p.s - m) - f) < 0.2));
const share = (list, keep) => list.filter(keep).length / Math.max(1, list.length);

test('the bunched crowd keeps off the strip, the door paths and the feet of the stairs, and all of it is placed', () => {
  for (const name of ['Montgomery Street', 'Embarcadero', 'Powell Street', '24th Street / Mission', 'Balboa Park']) {
    for (const hour of [8, 12.5, 17.5, 21]) {
      const { station, platform, counts, inTheWay, crowd } = visit(name, hour, 3);
      assert.ok(crowd.length >= 0.95 * (counts.near + counts.far), `${name} ${hour}: ${crowd.length} of ${counts.near + counts.far} placed`);
      for (const p of crowd) {
        assert.ok(isWaitingSpot(platform, station, p.s, p.l), `${name} ${hour}: off the waiting floor at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
        assert.ok(!inTheWay(p.s, p.l), `${name} ${hour}: in a door's or a stair's way at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
      }
    }
  }
});

test('at rush hour most riders stand in lines at the doors, some lines several deep; off peak fewer do', () => {
  const rush = visit('Montgomery Street', 17.5, 5);
  const late = visit('Montgomery Street', 21, 5);
  const rushShare = share(rush.crowd, (p) => inLine(p, rush.marks));
  const lateShare = share(late.crowd, (p) => inLine(p, late.marks));
  assert.ok(rushShare > 0.55, `only ${(rushShare * 100).toFixed(0)}% in door lines at 17:30`);
  assert.ok(lateShare < rushShare, `${(lateShare * 100).toFixed(0)}% in lines at 21:00 against ${(rushShare * 100).toFixed(0)}% at 17:30`);
  const behind = rush.crowd.filter((p) => inLine(p, rush.marks) && rush.crowd.some((q) => q !== p && Math.abs(q.s - p.s) < 0.3 && Math.abs(q.l - p.l) < 0.9));
  assert.ok(behind.length >= 10, `only ${behind.length} stand one behind another`);
});

test('the crowd is thicker by the stairs and thinner at the platform ends', () => {
  for (const name of ['Montgomery Street', 'Embarcadero', 'Civic Center / UN Plaza']) {
    const tally = { stairs: [0, 0], away: [0, 0], ends: [0, 0], middle: [0, 0] }; // [people, metres of platform]
    for (let seed = 1; seed <= 6; seed++) {
      const { station, exits, crowd } = visit(name, 17.5, seed);
      const { s_platform_start: p0, s_platform_end: p1 } = station;
      const kinds = (s) => {
        const stair = Math.min(...exits.map((e) => Math.abs(e.approach.s - s)));
        return [stair < 12 ? 'stairs' : stair > 30 ? 'away' : null, Math.min(s - p0, p1 - s) < 25 ? 'ends' : 'middle'].filter(Boolean);
      };
      for (const p of crowd) for (const k of kinds(p.s)) tally[k][0] += 1;
      for (let s = p0 + 5.5; s < p1 - 5; s += 1) for (const k of kinds(s)) tally[k][1] += 1;
    }
    const per = (k) => tally[k][0] / Math.max(1, tally[k][1]);
    if (tally.away[1] > 0) assert.ok(per('stairs') > 1.5 * per('away'), `${name}: ${per('stairs').toFixed(2)} a metre by the stairs, ${per('away').toFixed(2)} away`);
    assert.ok(per('ends') < 0.7 * per('middle'), `${name}: ${per('ends').toFixed(2)} a metre at the ends, ${per('middle').toFixed(2)} in the middle`);
  }
});

test('without door marks or stairs the crowd spreads as before', () => {
  const station = centerline.stations.find((s) => s.name === 'Montgomery Street');
  const platform = platformOf('Montgomery Street');
  const a = placeCrowd(platform, station, { near: 30, far: 20 }, seededRandom(9));
  const b = placeCrowd(platform, station, { near: 30, far: 20 }, seededRandom(9), () => false, null);
  assert.deepEqual(a, b);
});

// The strip's inner side as each station model draws it (the builders' constants): balboa_dims.py EDGE + TACTILE;
// build_station_glen_park.py NOSING + 24 in; station_kit_mission.py TACTILE_IN; build_station_civic_center.py,
// build_station_powell.py, build_station_montgomery.py, build_station_embarcadero.py EDGE + 24 in.
const DRAWN_STRIP = {
  'Balboa Park': 2.30, 'Glen Park': 2.36, '24th Street / Mission': 2.42, '16th Street / Mission': 2.42,
  'Civic Center / UN Plaza': 2.30, 'Powell Street': 2.30, 'Montgomery Street': 2.30, Embarcadero: 2.30,
};
const TOE_REACH_M = 0.31; // how far ahead of a waiting person's centre their toes reach, facing the track (strip/toes.mjs)

test('waiting riders keep their toes behind the yellow strip the station model draws, at every station', () => {
  for (const [name, drawn] of Object.entries(DRAWN_STRIP)) {
    assert.ok(Math.abs(PLATFORMS[name].strip - drawn) < 0.01, `${name}: strip at ${PLATFORMS[name].strip} m, the model's at ${drawn} m`);
    for (const hour of [8, 17.5]) {
      const { platform, crowd } = visit(name, hour, 7);
      const far = 2 * platform.centre - drawn;
      for (const p of crowd) {
        const ok = p.side === 'near' ? p.l - TOE_REACH_M >= drawn : p.l + TOE_REACH_M <= far;
        assert.ok(ok, `${name} ${hour}: toes on the yellow at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)} (${p.side})`);
      }
    }
  }
});
