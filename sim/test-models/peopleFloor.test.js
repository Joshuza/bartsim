// People walk round what really stands on the platforms: the floor maps the pipeline reads from the
// station models (assets/people/floors.json), the ways found on them, and the game's own passengers
// (src/people.js) followed through a train's stop. Run with: npm test
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import * as THREE from 'three';
import { CAR, STOP, TRAIN } from '../src/config.js';
import { distanceFrom, distancesTo, floorInRouteFrame, isFree, isLineFree, isSolid, isUnderSky, stepOnFloor, walkTo } from '../src/peopleFloor.js';
import { nearestExit, openExits, wayOnFoot, waitsInLine } from '../src/peopleFlow.js';
import { LOWER_LEVEL, OWN_PLATFORMS, doorOffsets } from '../src/peoplePlacement.js';
import { asset, faultsAt, floorOf, isInTrain, isOverTrack, onStraightTrack, redStation, routeOf } from './peopleStage.js';

// '#' is not free. One sign is one metre, the first row is l 0 to 1.
const ROOM = ['..........', '..........', '..#######.', '........#.', '........#.', '..........'];
const unpacked = (rows, sign) => rows.join('').split('').reduce((runs, c) => {
  if ((runs.length % 2 === 0) !== (c === sign)) runs.push(0);
  runs[runs.length - 1] += 1;
  return runs;
}, [0]);
const room = floorInRouteFrame({ s0: 0, l0: 0, ns: 10, nl: 6, runs: unpacked(ROOM, '.'), solid: unpacked(ROOM, '#') }, 1, { kind: 'side', strip: 0 }, 0, 0, 1);

test('a way leads round a wall, and every straight piece of it is free', () => {
  const [from, to] = [{ s: 4.5, l: 4.5 }, { s: 9.5, l: 1.5 }];
  assert.ok(isFree(room, 4.5, 4.5) && isSolid(room, 4.5, 2.5) && !isLineFree(room, from, to));
  const way = walkTo(room, from, to);
  assert.deepEqual(way.at(-1), to);
  way.reduce((at, corner) => {
    assert.ok(isLineFree(room, at, corner), `${JSON.stringify(at)} to ${JSON.stringify(corner)}`);
    return corner;
  }, from);
  assert.ok(Math.abs(distanceFrom(room, distancesTo(room, to), from) / 5 - 8.8) < 3, 'about as long as the way round');
});

test('a line that only clips the corner of a wall is not free', () => {
  assert.equal(isLineFree(room, { s: 1.5, l: 3.05 }, { s: 2.55, l: 1.95 }), false);
});

test('a step into a wall slides along it, and one from inside a wall leads out', () => {
  assert.deepEqual(stepOnFloor(room, { s: 4, l: 1.95 }, { s: 4.1, l: 2.05 }), { s: 4.1, l: 1.95 });
  assert.deepEqual(stepOnFloor(room, { s: 4, l: 2.5 }, { s: 4, l: 2.4 }), { s: 4, l: 2.4 });
});

test('only somebody on the map and out from under its roof is under open sky', () => {
  // the walls of ROOM stand in for a canopy overhead here
  const roofed = floorInRouteFrame({ s0: 0, l0: 0, ns: 10, nl: 6, runs: unpacked(ROOM, '.'), solid: [60], roof: unpacked(ROOM, '#') }, 1, { kind: 'side', strip: 0 }, 0, 0, 1);
  assert.deepEqual([[0.5, 0.5], [4.5, 2.5], [8.5, 4.5], [-0.5, 0.5], [0.5, 6.5]].map(([s, l]) => isUnderSky(roofed, s, l)), [true, false, false, false, false]);
  assert.equal(isUnderSky(room, 0.5, 0.5), false, 'a map without roofs gives nobody a shadow');
});

test('of two people for one exit the nearer goes first, and neither waits for somebody with another exit', () => {
  const [exit, other] = [{}, {}];
  const leg = { s: 10, l: 0, mode: 'walk' };
  const [near, behind, stranger] = [{ s: 5, l: 0, exit }, { s: 4.6, l: 0, exit }, { s: 5.2, l: 0, exit: other }].map((p) => ({ ...p, route: [leg] }));
  const people = [behind, near, stranger];
  for (const p of people) p.way = wayOnFoot(p);
  assert.deepEqual(people.map((p) => waitsInLine(p, people)), [true, false, false]);
});

/**
 * Whether a station model is not the one its floor map was read from (as pipeline/floors_stale.py changed): another size,
 * or touched since the map was read and other bytes. A trim or a moved point keeps the size.
 * @param {[string, number, string?, number?]} record file, size, sha1 of its bytes, when the map was read (s)
 */
function modelChanged([, bytes, digest, readAt], path) {
  const { size, ctimeMs } = statSync(path);
  if (size !== bytes) return true;
  if (digest == null) return false; // a record from before the hashes knows only the size
  return ctimeMs / 1000 > readAt && createHash('sha1').update(readFileSync(path)).digest('hex') !== digest;
}

test('a model rewritten with the same size and other bytes counts as changed, one written again unchanged does not', () => {
  const dir = mkdtempSync(join(tmpdir(), 'floors-'));
  try {
    const path = join(dir, 'station.glb');
    writeFileSync(path, 'glTF' + 'a'.repeat(60));
    const record = ['station.glb', 64, createHash('sha1').update(readFileSync(path)).digest('hex'), Date.now() / 1000 - 1];
    writeFileSync(path, 'glTF' + 'a'.repeat(60));
    assert.equal(modelChanged(record, path), false);
    writeFileSync(path, 'glTF' + 'b'.repeat(60));
    assert.equal(modelChanged(record, path), true);
    assert.equal(modelChanged([...record.slice(0, 3), Date.now() / 1000 + 100], path), false); // not touched since: not hashed
    assert.equal(modelChanged(['station.glb', 64], path), false); // an old record knows only the size
    assert.equal(modelChanged(['station.glb', 63], path), true);
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test('every floor map knows the content of the model it was read from', () => {
  const { stations, own } = asset('/people/floors.json');
  const unhashed = [...Object.entries(stations), ...Object.entries(own)].filter(([, { model }]) => !/^[0-9a-f]{40}$/.test(model[2] ?? '') || !(model[3] > 0));
  assert.deepEqual(unhashed.map(([name]) => name), []);
});

test('the floor maps were read from the station models as they are now (same size, same bytes)', () => {
  const { stations, own } = asset('/people/floors.json');
  const changed = [...Object.entries(stations), ...Object.entries(own)].filter(([, { model }]) => {
    const url = new URL(`../../assets/sf/stations/${model[0]}`, import.meta.url);
    return existsSync(url) && modelChanged(model, url);
  });
  const commands = changed.map(([name]) => `nice -n 15 python3 pipeline/people_floors.py '${name}'`);
  assert.deepEqual(commands, [], 'a station model has changed, so people may walk into it. Run from the repo root:');
});

test('every platform has a way out, and people reach it from every door', () => {
  for (const name of Object.keys(asset('/people/floors.json').stations)) {
    const { platform, exits } = floorOf(name);
    const open = openExits(exits, platform.floor);
    assert.ok(open.length, `${name}: no stair can be walked to. After a change to the model: python3 pipeline/people_floors.py '${name}'`);
    const { s_platform_start: s0, s_platform_end: s1 } = redStation(name);
    for (let s = s0 + 25; s < s1 - 25; s += 10) {
      const door = { s, l: platform.strip };
      const exit = nearestExit(open, platform.floor, door);
      const way = walkTo(platform.floor, door, exit.approach);
      assert.ok(way, `${name}: no way from the door at ${s.toFixed(0)} to the stair at ${exit.s}`);
    }
  }
});

test('somebody past the platform edge has to be at an open door of the train there', () => {
  const [island, side] = ['island', 'side'].map((kind) => ({ kind, edge: 1.6, centre: 4.5 }));
  assert.deepEqual([0, 1.4, 1.6, 7.4, 7.6, 9].map((l) => isOverTrack(island, l)), [true, true, false, false, true, true]);
  assert.deepEqual([1.4, 1.6, 9].map((l) => isOverTrack(side, l)), [true, false, false], 'behind a side platform is no track');
  const at = (s, t) => isInTrain([100], s, t);
  assert.deepEqual([at(101, 30), at(101, 46), at(101, 10), at(101, 60), at(108, 30)], [true, true, false, false, false], 'open, just shut, not come, gone, between doors');
});

// The whole of it: the crowd, the people getting off, the queues and the late runners of one stop, at every station as the
// game drives there each way (12th and 19th St have a floor of their own for each, and at SFO the train turns round).
for (const way of ['north', 'south']) {
  test(`nobody walks into anything, off the floor or on the spot at any station on the way ${way}`, async () => {
    const found = [];
    for (const name of Object.keys(asset('/people/floors.json').stations).filter((n) => !n.endsWith(LOWER_LEVEL))) {
      const { walkers, faults } = await faultsAt(name, way);
      assert.ok(walkers > 1000, `${name}: people did walk`);
      found.push(...faults);
    }
    assert.deepEqual(found, []);
  });
}

// Daly City's platform 3, across the tracks, where the Blue and Green trains end.
for (const way of ['north', 'south']) {
  test(`going ${way}, everybody getting off at Daly City's platform 3 walks to a way down, round what stands there`, async () => {
    const name = 'Daly City';
    const { platform, exits } = OWN_PLATFORMS[name];
    const { own, cell } = asset('/people/floors.json');
    const line = routeOf(way);
    const station = line.stations.find((st) => st.name === name);
    const { people } = await onStraightTrack(station, line);
    const floor = floorInRouteFrame(own[name], cell, platform, redStation(name).s_center, station.s_center, 1);
    const open = openExits(exits.map((exit) => ({ ...exit, s: exit.s - redStation(name).s_center + station.s_center })), floor);
    assert.equal(open.length, exits.length, 'the escalator and the stair can both be walked to');
    const front = station.s_center - TRAIN.lengthM / 2;
    const train = { id: 'green', stationName: name, platformOfOwn: true, cars: CAR.count, model: CAR, destination: name, sMainFront: front, doorTimes: STOP };
    const doorsAt = (t) => ({ standing: t > 5 && t < 32, stoodS: t - 5, standLeftS: 32 - t }); // as long as in the game: open for about 19 s
    const doors = doorOffsets(CAR.count).map((d) => front + d);
    const camera = new THREE.PerspectiveCamera();
    const run = { clock: 0, target: 0, phase: 'running', doors: 'closed', service: { line: 'Red' }, train: { s: station.s_center, v: 0 } };
    const seen = new Map(), faults = new Set();
    let left = 0;
    for (let i = 0; i < 20 * 110; i++) {
      const t = i / 20;
      run.clock = t;
      people.update(run, [{ ...train, ...doorsAt(t) }], camera);
      const across = people.where().filter((p) => p.l > platform.track - 2);
      left = across.length;
      for (const p of across) {
        const first = !seen.has(p.id);
        seen.set(p.id, p.state);
        if (first) assert.ok(doors.some((d) => Math.abs(d - p.s) < 2) && Math.abs(p.l - platform.track) < 1.5, `starts in a car, not at s ${p.s}, l ${p.l}`);
        const onLevel = Math.abs(p.u - platform.top) < 0.05;
        if (onLevel && isSolid(floor, p.s, p.l)) faults.add(`${p.id} walks through something at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
        const past = p.l > platform.edge + 0.6 && !open.some((e) => Math.abs(e.l - p.l) < 1 && Math.abs(e.s - p.s) < 5);
        if (onLevel && past && ![-0.4, 0, 0.4].some((a) => [-0.4, 0, 0.4].some((b) => isFree(floor, p.s + a, p.l + b)))) faults.add(`${p.id} leaves the floor at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
        if (!onLevel && p.l < 20) faults.add(`${p.id} is off the level at l ${p.l.toFixed(2)}`);
      }
    }
    if (way === 'south') return assert.equal(seen.size, 0, 'no train ends there for a player going south');
    assert.deepEqual([...faults], []);
    assert.ok(seen.size > 15, `${seen.size} got off`);
    assert.deepEqual([...new Set(seen.values())], ['alighting'], 'nobody waits or boards there');
    assert.equal(left, 0, 'and all are gone within a minute and a half');
  });
}
