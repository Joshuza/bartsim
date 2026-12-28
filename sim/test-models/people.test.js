// Where passengers stand and walk (src/peoplePlacement.js, src/peopleFlow.js): nobody waits in the
// trackway or on the yellow strip, crowds from BART's ridership agree with the film's counts, train
// doors fall where the car models have them, and people come and go by the stairs and the doors.
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { CAR } from '../src/config.js';
import { movedOnly } from '../src/peopleBones.js';
import { DOOR_CLEAR_M, EXITS, alightRoute, boardRoute, climbBlocked, comingOut, doorwayScale, entryRoute, exitRoute, exitsAt, exitsFor, heldUp, nearestExit, onward, openExits, queueSpot, spotNearMark, steer } from '../src/peopleFlow.js';
import { floorInRouteFrame, isFree } from '../src/peopleFloor.js';
import { FILM_HOUR, FRAMES_PER_PLATFORM, PLATFORMS, crowdAt, doorOffsets, dealLooks, inRouteFrame, isWaitingSpot, nearestDoor, placeCrowd, seededRandom, trainExchange, waitMinutes, waitingBand } from '../src/peoplePlacement.js';

const centerline = JSON.parse(readFileSync(new URL('../../assets/sf/centerline.json', import.meta.url), 'utf8'));
const ridership = JSON.parse(readFileSync(new URL('../../assets/people/ridership.json', import.meta.url), 'utf8'));
const STRIP_M = 0.61; // 24 in
const floors = JSON.parse(readFileSync(new URL('../../assets/people/floors.json', import.meta.url), 'utf8'));
/** A platform with the floor people walk on, as people.js makes it. */
const withFloor = (name, platform) => ({ ...platform, floor: floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, 1) });
const subway = (name) => withFloor(name, PLATFORMS[name]);
// an empty platform, 200 m by 12 m, for the shapes of the routes
const OPEN = floorInRouteFrame({ s0: 0, l0: 0, ns: 200, nl: 12, runs: [0, 2400], solid: [2400] }, 1, { kind: 'side', strip: 0 }, 0, 0, 1);
const opened = (exit) => openExits([exit], OPEN)[0];
const rounded = ({ near, far }) => ({ near: Math.round(near), far: Math.round(far) });

test('every SF station on the centerline has a platform entry', () => {
  for (const station of centerline.stations) assert.ok(PLATFORMS[station.name], station.name);
});

test('nobody waits in either trackway, on either yellow strip, or past the island centre clearance', () => {
  for (const station of centerline.stations) {
    const platform = subway(station.name);
    const farEdge = 2 * platform.centre - platform.edge;
    for (let seed = 1; seed <= 20; seed++) {
      const crowd = placeCrowd(platform, station, rounded(crowdAt(ridership.stations[station.name], 7 + seed * 0.6)), seededRandom(seed));
      for (const p of crowd) {
        assert.ok(p.l > platform.edge + STRIP_M + 0.25, `${station.name}: in the trackway or on the near strip at l ${p.l}`);
        assert.ok(p.l < farEdge - STRIP_M - 0.25, `${station.name}: in the other trackway or on the far strip at l ${p.l}`);
        assert.ok(Math.abs(p.l - platform.centre) >= platform.inner - 1e-9, `${station.name}: on the centre line at l ${p.l}`);
        assert.ok(p.s > station.s_platform_start && p.s < station.s_platform_end, `${station.name}: off the platform at s ${p.s}`);
        assert.ok(isWaitingSpot(platform, station, p.s, p.l));
        assert.ok(isFree(platform.floor, p.s, p.l), `${station.name}: standing in a column, bench or stair at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
      }
    }
  }
});

test('the same person does not stand twice in one group', () => {
  const station = centerline.stations.find((s) => s.name.startsWith('Montgomery'));
  for (let seed = 0; seed < 20; seed++) {
    const random = seededRandom(seed);
    const crowd = dealLooks(placeCrowd(subway(station.name), station, { near: 20, far: 10 }, random), Array.from({ length: 16 }, (_, v) => v), () => true, random);
    for (const a of crowd) for (const b of crowd) {
      if (a !== b && a.variant === b.variant) assert.ok(Math.hypot(a.s - b.s, a.l - b.l) >= 10, `seed ${seed}: twins at s ${a.s} and ${b.s}`);
    }
  }
});

test('the waiting bands sit between the strip and the centre line on both sides', () => {
  const p = subway('Montgomery Street');
  const [nearLo, nearHi] = waitingBand(p, 'near');
  const [farLo, farHi] = waitingBand(p, 'far');
  assert.ok(nearLo > p.strip && nearHi < 4.55 - 0.4, 'clear of the column row at l 4.55 (radius 0.4)');
  assert.ok(farLo > 10.75 + 0.4 && farHi < 2 * p.centre - p.strip);
  assert.equal(isWaitingSpot(p, centerline.stations[6], 9650, 1.0), false, 'the trackway is not a spot');
  assert.equal(isWaitingSpot(p, centerline.stations[6], 9650, 2.0), false, 'the yellow strip is not a spot');
});

test('the ridership crowds agree with the film at its hour: Montgomery and Embarcadero busy, Glen Park nearly empty', () => {
  for (const station of centerline.stations) {
    const { near, far } = crowdAt(ridership.stations[station.name], FILM_HOUR);
    const film = PLATFORMS[station.name].perFrame * FRAMES_PER_PLATFORM;
    // Balboa Park is the exception: 5 by the 2025 weekday ridership against 15 in the film (6 before entries were
    // counted in their own hour).
    const low = station.name === 'Balboa Park' ? 0.3 : 0.65;
    assert.ok((near + far) / film > low && (near + far) / film < 1.6, `${station.name}: ${(near + far).toFixed(0)} by ridership, ${film} in the film`);
    assert.ok(near > far, `${station.name}: most riders in the evening head for the East Bay`);
  }
  const total = (name, hours) => Object.values(crowdAt(ridership.stations[name], hours)).reduce((a, b) => a + b);
  // Embarcadero: 44 against the film's 60 (59 before, inside the band above
  assert.ok(total('Embarcadero', FILM_HOUR) > 40 && total('Glen Park', FILM_HOUR) < 12);
  assert.ok(total('Embarcadero', 17.5) > total('Embarcadero', 23), 'the evening rush is busier than late night');
  const station = centerline.stations.find((s) => s.name === 'Montgomery Street');
  const counts = rounded(crowdAt(ridership.stations[station.name], FILM_HOUR));
  const crowd = placeCrowd(subway(station.name), station, counts, seededRandom(3));
  assert.equal(crowd.filter((p) => p.side === 'near').length, counts.near, 'the whole crowd fits, on the right sides');
  assert.equal(crowd.length, counts.near + counts.far);
  for (let i = 0; i < crowd.length; i++)
    for (let j = i + 1; j < crowd.length; j++) assert.ok(Math.hypot(crowd[i].s - crowd[j].s, crowd[i].l - crowd[j].l) >= 0.75);
});

test('where trains are rare more people wait for each: the crowd grows with the gap between trains', () => {
  const all = (n) => new Array(24).fill(n);
  const station = (trains) => ({ toward_east_bay: all(60), southbound: all(30), trains_per_hour: all(trains) });
  assert.ok(Math.abs(waitMinutes(station(15), 12) - 3.2) < 1e-9, 'the share fitted to the film in San Francisco');
  const [often, seldom] = [15, 6].map((trains) => crowdAt(station(trains), 12));
  assert.ok(Math.abs(seldom.near / often.near - 2.5) < 1e-9 && Math.abs(seldom.far / often.far - 2.5) < 1e-9);
  assert.equal(waitMinutes(station(0), 12), waitMinutes(station(3), 12), 'no trains in the hour: the longest gap, not a crowd without end');
  for (const [name, entries] of Object.entries(ridership.stations))
    for (let hours = 0; hours < 24; hours += 0.5) assert.ok(Number.isFinite(crowdAt(entries, hours).near + crowdAt(entries, hours).far), `${name} at ${hours}`);
});

test('an 8 car train has 24 doors, the first 5.24 m behind the nose, symmetric end to end', () => {
  const doors = doorOffsets(8);
  assert.equal(doors.length, 24);
  assert.equal(doors[0], 5.24);
  const length = 8 * CAR.pitchM - 2 * CAR.noseOverhangM;
  for (let i = 0; i < doors.length; i++) assert.ok(Math.abs(doors[i] + doors[doors.length - 1 - i] - length) < 0.05);
  for (let i = 1; i < doors.length; i++) assert.ok(doors[i] > doors[i - 1]);
  assert.equal(nearestDoor([10, 20, 30], 24, 5), 20);
  assert.equal(nearestDoor([10, 20, 30], 50, 5), null);
});

test('who boards and who steps off comes from the ridership: part of the crowd per train, a few off per train', () => {
  for (const station of centerline.stations) {
    const entries = ridership.stations[station.name];
    for (const line of ['Red', 'Yellow']) {
      const { boardShare, alighting } = trainExchange(entries, FILM_HOUR, 'near', { line });
      assert.ok(boardShare > 0.3 && boardShare < 0.95, `${station.name}: ${boardShare} of East Bay riders take the ${line} line`);
      assert.ok(alighting >= 0.5 && alighting < 25, `${station.name}: ${alighting} off a train`);
    }
    const dalyCity = trainExchange(entries, FILM_HOUR, 'far', { destination: 'Daly City' });
    assert.ok(dalyCity.boardShare <= trainExchange(entries, FILM_HOUR, 'far', { destination: 'Millbrae' }).boardShare);
  }
});

test('each line takes its own riders: a Red Line train leaves those for Antioch, a Yellow Line train those for Richmond', () => {
  const all = (n) => new Array(24).fill(n);
  const entries = { toward_east_bay: all(100), east_bay_on_red: all(60), east_bay_on_yellow: all(30), arriving_from_south: all(40), trains_per_hour: all(10) };
  assert.equal(trainExchange(entries, 12, 'near', { line: 'Red' }).boardShare, 0.6);
  assert.equal(trainExchange(entries, 12, 'near', { line: 'Yellow' }).boardShare, 0.3);
});

test('people come and go by stairs and escalators on the island, and through door openings into the cars', () => {
  for (const station of centerline.stations) {
    const platform = subway(station.name);
    const farEdge = 2 * platform.centre - platform.edge;
    const onIsland = (p) => p.l > platform.edge && p.l < farEdge;
    const exits = openExits(EXITS[station.name], platform.floor);
    assert.ok(exits.length, `${station.name} has a way out`);
    for (const exit of exits) {
      assert.ok(exit.s > station.s_platform_start && exit.s < station.s_platform_end && onIsland(exit), `${station.name}: exit at s ${exit.s}, l ${exit.l}`);
      const out = exitRoute(exit, { s: exit.s + 20, l: platform.strip + 0.5 }, platform.floor);
      for (const p of out.filter((q) => q.u === 0)) assert.ok(onIsland(p), `${station.name}: route off the island at l ${p.l}`);
      assert.ok(out.at(-1).u > 3, 'out of sight up the stair');
      const { start, route } = entryRoute(exit, { s: exit.s - 15, l: 3 }, platform.floor);
      assert.deepEqual([start.s, start.u], [out.at(-1).s, out.at(-1).u], 'entry starts up the stair');
      assert.equal(route.at(-1).s, exit.s - 15);
      assert.equal(route[0].mode, out.at(-1).mode, 'down the stair the same way as up');
    }
    for (const side of ['near', 'far']) {
      const door = (station.s_platform_start + station.s_platform_end) / 2;
      const inside = (p) => (side === 'near' ? p.l < platform.edge : p.l > farEdge);
      for (const sign of [-1, 1]) {
        for (let rank = 0; rank < 4; rank++) {
          const q = queueSpot(platform, side, door, sign, rank);
          assert.ok(Math.abs(q.s - door) > DOOR_CLEAR_M / 2 + 0.3 && !inside(q), 'queues stand clear of the doorway, on the platform');
        }
        // where a leg crosses the car's side, along the platform
        const carSide = side === 'near' ? platform.edge : farEdge;
        const crossing = (a, b) => a.s + ((carSide - a.l) / (b.l - a.l)) * (b.s - a.s);
        const inOpening = (a, b) => Math.abs(crossing(a, b) - door) < DOOR_CLEAR_M / 2 - 0.2;
        const board = boardRoute(platform, side, door, sign);
        const into = board.findIndex(inside);
        assert.ok(into > 0 && inside(board.at(-1)) && inOpening(board[into - 1], board[into]), 'boarders go in through the opening');
        const { start, route } = alightRoute(platform, side, door, sign, exits[0]);
        const outOf = route.findIndex((p) => !inside(p));
        const before = outOf === 0 ? start : route[outOf - 1];
        assert.ok(inside(start) && outOf >= 0 && inOpening(before, route[outOf]), 'alighters come out through the opening');
      }
      const random = seededRandom(5);
      for (let i = 0; i < 20; i++) {
        const spot = spotNearMark(platform, side, [door], (s, l) => isWaitingSpot(platform, station, s, l), random);
        assert.ok(spot && isWaitingSpot(platform, station, spot.s, spot.l) && Math.abs(spot.s - door) <= 2);
      }
    }
  }
  const stairs = [50, 150].map((s) => opened({ s, l: 6, dir: 1, rise: 30, kind: 'stair' }));
  assert.equal(nearestExit(stairs, OPEN, { s: 110, l: 3 }).s, 150);
});

test('nobody getting off appears, nor anyone getting on vanishes, where a camera on the platform sees them through the doorway', () => {
  const BODY_HALF_M = 0.25;
  for (const name of ['Embarcadero', 'Glen Park']) {
    const platform = subway(name);
    const exits = openExits(EXITS[name], platform.floor);
    const station = centerline.stations.find((st) => st.name === name);
    const door = (station.s_platform_start + station.s_platform_end) / 2;
    for (const side of ['near', 'far']) {
      const carSide = side === 'near' ? platform.edge : 2 * platform.centre - platform.edge;
      const away = side === 'near' ? 1 : -1; // from the car out over the platform
      /** Whether the eye sees a body at p (in the car) through the open doorway, in plan. */
      const seen = (eye, p) => {
        const t = (carSide - eye.l) / (p.l - eye.l);
        return t > 0 && t < 1 && Math.abs(eye.s + t * (p.s - eye.s) - door) < DOOR_CLEAR_M / 2 + BODY_HALF_M;
      };
      // eyes on the platform, but not right in front of the doorway, which sees most of the car's inside
      for (let along = -30; along <= 30; along += 0.5) {
        for (const out of [0.6, 1.5, 3, 4, 6, 10]) {
          if (Math.abs(along) < 1 && out < 4) continue;
          const eye = { s: door + along, l: carSide + away * out };
          for (const sign of [-1, 1]) {
            const { start } = alightRoute(platform, side, door, sign, exits[0], eye);
            assert.ok(!seen(eye, start), `${name} ${side}: someone getting off appears in sight of an eye ${along} m along, ${out} m out (at s ${(start.s - door).toFixed(2)}, l ${start.l.toFixed(2)})`);
            const end = boardRoute(platform, side, door, sign, eye).at(-1);
            assert.ok(!seen(eye, end), `${name} ${side}: someone getting on vanishes in sight of an eye ${along} m along, ${out} m out`);
            // and until they are out, nobody boards past them
            assert.ok(comingOut(platform, side, door, [{ state: 'alighting', side, s: start.s, l: start.l }]), `${name} ${side}: one getting off is not waited for`);
          }
        }
      }
    }
  }
});

/** Walk from a to b in 5 cm steps, steering as people.js does; the path walked, or null if they never get there. */
function walk(a, b, others = []) {
  let p = { ...a };
  const path = [p];
  for (let i = 0; i < 2000; i++) {
    const ds = b.s - p.s;
    const dl = b.l - p.l;
    const left = Math.hypot(ds, dl);
    if (left < 0.05) return path;
    const k = Math.min(1, 0.05 / left);
    p = steer(p.s + ds * k, p.l + dl * k, ds * k, dl * k, others);
    path.push(p);
  }
  return null;
}

test('two people walking at each other both step right and pass', () => {
  const a = walk({ s: 0, l: 3 }, { s: 10, l: 3 }, [{ s: 5, l: 3 }]);
  assert.ok(a && a.every((p) => Math.hypot(p.s - 5, p.l - 3) > 0.5), 'round someone standing in the way');
  assert.ok(a.some((p) => p.l < 3), 'by their right (l is to the left)');
});

test('nobody is held up for good by someone standing where they have to go', () => {
  // in the way and nowhere to step aside: on the spot itself, and just beside it
  const cases = [[{ s: 0, l: 3 }, { s: 10, l: 3 }, { s: 10, l: 3.3 }], [{ s: 0, l: 3 }, { s: 10, l: 3 }, { s: 10, l: 3.01 }]];
  for (const [from, to, standing] of cases) {
    const at = { ...from };
    const leg = { ...to };
    let seconds = 0;
    for (; seconds < 60; seconds += 1 / 60) {
      const left = Math.hypot(leg.s - at.s, leg.l - at.l);
      const k = Math.min(1, 1.2 / 60 / left);
      const [ds, dl] = [(leg.s - at.s) * k, (leg.l - at.l) * k];
      if (k === 1) break;
      Object.assign(at, steer(at.s + ds, at.l + dl, ds, dl, heldUp(leg, left, 1 / 60) ? [] : [standing]));
    }
    assert.ok(seconds < 20, `still ${Math.hypot(leg.s - at.s, leg.l - at.l).toFixed(2)} m short after ${seconds.toFixed(0)} s`);
  }
});

test('a walker held up steps aside or stops, never backwards', () => {
  // they face where they are going, so a step back reads as walking backwards, at the doors into the train
  const random = seededRandom(1753);
  for (let i = 0; i < 20000; i++) {
    const angle = random() * 2 * Math.PI;
    const stride = 0.01 + random() * 0.05; // one frame's step at walking pace
    const [ds, dl] = [Math.cos(angle) * stride, Math.sin(angle) * stride];
    const others = Array.from({ length: 1 + Math.floor(random() * 4) }, () => ({ s: 100 + (random() - 0.5) * 1.4, l: 5 + (random() - 0.5) * 1.4 }));
    const out = steer(100 + ds, 5 + dl, ds, dl, others);
    const along = ((out.s - 100) * ds + (out.l - 5) * dl) / stride;
    assert.ok(along > -1e-9, `${(-along * 100).toFixed(1)} cm back along their way, among ${JSON.stringify(others)}`);
  }
});

test('a walker still turning onto a new leg is never pushed behind where they face', () => {
  // at the foot of a stair the next leg turns up to 2 radians from the body (they walk on only below that, people.js
  // TURNED_AWAY); a push off that leg pointed behind them, and they walked backwards off the stair
  const random = seededRandom(1757);
  for (let i = 0; i < 20000; i++) {
    const angle = random() * 2 * Math.PI;
    const facing = angle + (random() - 0.5) * 4;
    const stride = 0.01 + random() * 0.05;
    const [ds, dl] = [Math.cos(angle) * stride, Math.sin(angle) * stride];
    const others = Array.from({ length: 1 + Math.floor(random() * 4) }, () => ({ s: 100 + (random() - 0.5) * 1.4, l: 5 + (random() - 0.5) * 1.4 }));
    const out = steer(100 + ds, 5 + dl, ds, dl, others, facing);
    const ahead = (out.s - 100) * Math.cos(facing) + (out.l - 5) * Math.sin(facing);
    assert.ok(ahead > -1e-9, `${(-ahead * 100).toFixed(1)} cm behind where they face, among ${JSON.stringify(others)}`);
    // facing less than a right angle off their way, they also never go back along it; further off, they are
    // still turning on the spot, and in front of them may be a little back along the new leg
    const along = ((out.s - 100) * ds + (out.l - 5) * dl) / stride;
    if (Math.cos(facing - angle) >= 0) assert.ok(along > -1e-9, `${(-along * 100).toFixed(1)} cm back along their way`);
  }
});

test('a platform moved into a route running back is mirrored about its centre and keeps its exits on it', () => {
  const platform = PLATFORMS['Powell Street'];
  const exits = EXITS['Powell Street'];
  const back = inRouteFrame(platform, exits, 8951.71, 33339, -1, 'left');
  assert.equal(back.swap, true);
  assert.equal(back.flip, 1);
  const ahead = subway('Powell Street').floor;
  const turned = floorInRouteFrame(floors.stations['Powell Street'], floors.cell, platform, 8951.71, 33339, -1);
  for (let s = 8900.07; s < 9000; s += 3.2) {
    for (let l = 2.13; l < 13; l += 0.6) assert.equal(isFree(turned, 33339 - (s - 8951.71), 2 * platform.centre - l), isFree(ahead, s, l), `the floor turns with it: s ${s}, l ${l}`);
  }
  for (const [i, e] of back.exits.entries()) assert.equal(e.dir, -exits[i].dir);
  const same = inRouteFrame(platform, exits, 8951.71, 8951.71, 1, 'right');
  assert.deepEqual(same.exits, exits);
  assert.equal(same.flip, -1);
  assert.equal(same.swap, false);
});

test('people on the other Red platforms (platforms_red.json) stand behind the strip, on free floor', () => {
  const red = JSON.parse(readFileSync(new URL('../../assets/people/platforms_red.json', import.meta.url), 'utf8'));
  // SFO is in both: the leg has it mirrored at the buffers, where there is no floor, so the main line comes last and counts
  const lines = ['centerline_red_millbrae.json', 'centerline_red.json'].map((f) => JSON.parse(readFileSync(new URL(`../../assets/sf/${f}`, import.meta.url), 'utf8')));
  const byName = Object.fromEntries(lines.flatMap((c) => c.stations).map((st) => [st.name, st]));
  let checked = 0;
  for (const [name, entry] of Object.entries(red.stations)) {
    if (!entry.platform) continue;
    const platform = withFloor(name, entry.platform);
    const counts = { near: 25, far: platform.kind === 'side' ? 0 : 25 };
    const crowd = placeCrowd(platform, byName[name], counts, seededRandom(5));
    assert.ok(crowd.length > 10, `${name}: only ${crowd.length} people found room`);
    for (const p of crowd) {
      assert.ok(isWaitingSpot(platform, byName[name], p.s, p.l), `${name}: not a waiting spot at s ${p.s.toFixed(1)}, l ${p.l.toFixed(2)}`);
      assert.ok(p.l > platform.strip, `${name}: on the strip or in the trackway at l ${p.l.toFixed(2)}`);
    }
    checked += 1;
  }
  assert.ok(checked >= 15, `only ${checked} Red platforms`);
});

test('people on one escalator keep a step apart, and the one in front never waits for the one behind', () => {
  const up = { s: 5.5, l: 0, u: 3.2, mode: 'ride' };
  const at = (s, leg = up) => ({ s, l: 0, route: [leg] });
  const [first, close, apart] = [at(1), at(0.8), at(0.2)];
  assert.equal(climbBlocked(first, [first, close, apart]), false);
  assert.equal(climbBlocked(close, [first, close, apart]), true);
  assert.equal(climbBlocked(apart, [first, close, apart]), false);
  const [one, two] = [at(0), at(0)]; // stepping on at the same moment: exactly one goes
  assert.deepEqual([one, two].map((p) => climbBlocked(p, [one, two])), [false, true]);
  const down = at(1.1, { s: 0, l: 0, u: 0, mode: 'ride' });
  assert.equal(climbBlocked(first, [first, down]), false); // nobody waits for someone coming the other way
  assert.equal(climbBlocked(at(0, { ...up, mode: 'walk' }), [first]), false);
});

test('an escalator runs one way: people take it up and out, and come down by the stairs', () => {
  const stair = { kind: 'stair' };
  const escalator = { kind: 'escalator' };
  assert.deepEqual(exitsFor([stair, escalator], 'out'), [stair, escalator]);
  assert.deepEqual(exitsFor([stair, escalator], 'in'), [stair]);
  assert.deepEqual(exitsFor([escalator], 'in'), [escalator], 'with no stair the escalator serves both ways');
  const down = { kind: 'escalator', down: true };
  assert.deepEqual(exitsFor([stair, escalator, down], 'in'), [stair, down], 'a down escalator brings people in');
  assert.deepEqual(exitsFor([stair, escalator, down], 'out'), [stair, escalator], 'and takes nobody out');
});

test('nobody takes a stair too low for their head, and every platform still has a way in and a way out', () => {
  for (const [name, exits] of Object.entries(EXITS)) {
    for (const way of ['in', 'out']) {
      const taken = exitsFor(exits, way);
      assert.ok(taken.length, `${name}: no way ${way}`);
      assert.ok(taken.every((exit) => !exit.low), `${name} ${way}: a low stair`);
    }
    if (exits.some((exit) => exit.low)) {
      const out = exitsFor(exits, 'out');
      assert.ok(!exitsFor(exits, 'in').some((exit) => exit.kind === 'escalator' && out.includes(exit)), `${name}: an escalator that runs both ways`);
    }
  }
});

test('on a stair people keep to their right, so those going up pass those coming down', () => {
  const stair = opened({ s: 100, l: 6, dir: 1, rise: 32.5, kind: 'stair' }); // climbs toward +s
  const onStair = (route) => route.filter((p) => p.mode === 'climb' || p.s >= 100);
  const up = onStair(exitRoute(stair, { s: 80, l: 3 }, OPEN));
  const down = onStair(entryRoute(stair, { s: 80, l: 3 }, OPEN).route);
  assert.ok(up.length && up.every((p) => p.l < 6), `going up (toward +s) keeps right, at lower l: ${JSON.stringify(up)}`);
  assert.ok(down.length && down.every((p) => p.l > 6), `coming down keeps to the other side: ${JSON.stringify(down)}`);
  const escalator = opened({ s: 100, l: 6, dir: 1, rise: 30 });
  assert.ok(exitRoute(escalator, { s: 80, l: 3 }, OPEN).filter((p) => p.mode === 'ride').every((p) => p.l === 6), 'an escalator is ridden in its middle');
});

test('a level doorway (rise 0) is walked through, not climbed to infinity', () => {
  const route = exitRoute(opened({ s: 100, l: 3, dir: -1, rise: 0, kind: 'stair' }), { s: 120, l: 4 }, OPEN);
  assert.ok(route.every((p) => Number.isFinite(p.s) && Number.isFinite(p.l) && p.u === 0 && p.mode === 'walk'), JSON.stringify(route));
  assert.ok(route.at(-1).s < 100);
});

test('a way down (negative rise) is taken from its top step, backwards along the way it climbs', () => {
  const exit = opened({ s: 100, l: 6, dir: -1, rise: -32.5, kind: 'stair' }); // climbs toward -s, so going down leads toward +s
  const route = exitRoute(exit, { s: 80, l: 3 }, OPEN);
  assert.ok(route[0].s < 100, 'comes up to the top step from the platform, not from over the opening');
  assert.equal(route.at(-1).mode, 'climb');
  assert.ok(route.at(-1).u < -2 && route.at(-1).s > 104, JSON.stringify(route.at(-1)));
  const entry = entryRoute(exit, { s: 80, l: 3 }, OPEN);
  assert.ok(entry.start.u < -2, 'people coming in start below the floor');
});

test('on a stair up with a landing, people climb to it, walk across it and climb on', () => {
  const route = exitRoute(opened({ s: 100, l: 6, dir: 1, rise: 32.5, kind: 'stair', deep: 1.78 }), { s: 80, l: 3 }, OPEN).slice(-3);
  assert.deepEqual(route.map((p) => p.mode), ['climb', 'walk', 'climb']);
  assert.equal(route[0].u, 1.78);
  assert.equal(route[1].u, 1.78, 'level across the landing');
  assert.ok(Math.abs(route[1].s - route[0].s - 1.22) < 1e-9);
  assert.ok(route[2].u > 3, 'and up out of sight');
});

test('past the top of a stair, people go up the last steps and on along the level, never back or up into the air', () => {
  const route = exitRoute(opened({ s: 100, l: 6, dir: 1, rise: 32.5, kind: 'stair', deep: 1.78 }), { s: 80, l: 3 }, OPEN);
  const [a, b] = route.slice(-2);
  const on = onward(a, b);
  assert.ok(on.length > 1 && on.every((p) => p.onward));
  assert.equal(on[0].mode, 'climb');
  assert.ok(Math.abs(on[0].u - b.u - 0.3556) < 1e-9, 'two steps more');
  assert.ok(Math.abs((on[0].u - b.u) / (on[0].s - b.s) - (b.u - a.u) / (b.s - a.s)) < 1e-9, 'at the slope of the stair');
  assert.ok(on.slice(1).every((p, i) => p.mode === 'walk' && p.u === on[0].u && p.s > on[i].s && p.l === b.l), 'then level, on the same way');
  assert.deepEqual(onward({ s: 0, l: 0, u: 0 }, { s: 4, l: 0, u: 0 }), [], 'a level doorway has none');
  assert.deepEqual(onward(undefined, b), [], 'nor a route of one point');
  const down = exitRoute(opened({ s: 100, l: 6, dir: -1, rise: -32.5, kind: 'stair' }), { s: 80, l: 3 }, OPEN);
  assert.ok(onward(...down.slice(-2)).every((p) => p.u < down.at(-1).u + 1e-9), 'down a stair it goes on down, then level');
});

test('where a way up climbs on, people climb on with it, and they stop short of the wall above', () => {
  const past = (above) => { const [a, b] = exitRoute(opened({ s: 100, l: 6, dir: 1, rise: 30, kind: 'escalator', above }), { s: 80, l: 3 }, OPEN).slice(-2); return { b, on: onward(a, b) }; };
  const long = past({ tops: 7.93 });
  assert.ok(long.on.every((p, i, all) => p.mode === 'ride' && p.u > (all[i - 1] ?? long.b).u && Math.abs((p.u - long.b.u) / (p.s - long.b.s) - Math.tan(Math.PI / 6)) < 1e-9), 'up the escalator all the way');
  const wall = past({ tops: 4.1, room: 0.45 });
  assert.ok(Math.abs(wall.on.at(-1).u - 4.1) < 1e-9 && wall.on.at(-1).mode === 'walk', 'up to the level above');
  assert.ok(wall.on.at(-1).s - wall.b.s < 2.36 - 0.3, 'SFO: the end wall is 2.36 m past the last point of the route');
  assert.ok(exitsAt('Powell Street').every((e) => e.above) && exitsAt('Ashby', [{ rise: 30 }])[0].above === undefined);
});

test('on a stair down with a landing, people go out of sight on the landing', () => {
  const stair = opened({ s: 100, l: 6, dir: -1, rise: -32.5, kind: 'stair' });
  const last = exitRoute({ ...stair, deep: 2.67 }, { s: 80, l: 3 }, OPEN).at(-1);
  assert.equal(last.u, -2.67);
  assert.ok(last.s < exitRoute(stair, { s: 80, l: 3 }, OPEN).at(-1).s, 'not as far along either');
});

test('down a stair seen whole, people cross its landing, walk on down to the foot and a few strides along the level', () => {
  const tower = opened({ s: 100, l: 6, dir: -1, rise: -32.5, kind: 'stair', deep: 3.57, foot: 7.31 });
  const route = exitRoute(tower, { s: 80, l: 3 }, OPEN);
  const [edge, far, foot] = route.slice(-3);
  assert.deepEqual([edge.mode, far.mode, foot.mode], ['climb', 'walk', 'climb']);
  assert.equal(edge.u, -3.57);
  assert.ok(far.u === edge.u && Math.abs(far.s - edge.s - 1.22) < 1e-9, 'level over the landing, on away from the platform');
  assert.equal(foot.u, -7.31);
  assert.ok(Math.abs((foot.s - far.s) - (7.31 - 3.57) / Math.tan((32.5 * Math.PI) / 180)) < 1e-9, 'at the slope of the stair');
  const on = onward(far, foot);
  assert.ok(on.length > 1 && on.every((p) => p.mode === 'walk' && p.u === foot.u && p.s > foot.s), 'no steps below the foot');
  assert.ok(Math.abs(on.at(-1).s - foot.s - 4) < 1e-9, 'four metres on, then out of sight');
  const { start } = entryRoute(tower, { s: 80, l: 3 }, OPEN);
  assert.equal(start.u, -7.31, 'and those arriving come up it from the foot');
});

test('no stair along a Red platform is walked into on the level', () => {
  const { stations } = JSON.parse(readFileSync(new URL('../../assets/people/platforms_red.json', import.meta.url)));
  for (const [name, { exits = [] }] of Object.entries(stations)) {
    for (const exit of exits) assert.ok(exit.across || Math.abs(exit.rise) > 20, `${name}: ${JSON.stringify(exit)}`);
  }
});

test('a level doorway with across leads across the track, behind cover, and each way keeps to its right', () => {
  const exit = opened({ s: 100, l: 5, dir: 1, rise: 0, kind: 'stair', across: 5.4 });
  // walking toward +l the right hand is toward +s; coming back, toward -s
  assert.deepEqual(exitRoute(exit, { s: 120, l: 3 }, OPEN).at(-1), { s: 100.35, l: 10.4, u: 0, mode: 'walk' });
  assert.deepEqual(exitRoute(exit, { s: 120, l: 3 }, OPEN, true).at(-1), { s: 99.65, l: 10.4, u: 0, mode: 'walk' });
});

test('the bones of a person are worked out and sent only after the person has moved', () => {
  const bone = new THREE.Bone();
  const body = new THREE.SkinnedMesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial());
  const person = new THREE.Group().add(bone, body);
  body.bind(new THREE.Skeleton([bone], [new THREE.Matrix4()]));
  const { skeleton } = body;
  const moved = movedOnly(person);
  skeleton.update();
  skeleton.computeBoneTexture();
  const sent = skeleton.boneTexture.version;
  const boneX = () => skeleton.boneMatrices[12];

  person.position.x = 3;
  person.updateMatrixWorld();
  skeleton.update();
  assert.deepEqual([skeleton.boneTexture.version, boneX()], [sent, 0], 'nobody said the person moved');

  moved();
  skeleton.update();
  skeleton.update();
  assert.deepEqual([skeleton.boneTexture.version, boneX()], [sent + 1, 3], 'sent once for one move');

  const visited = [];
  person.traverseVisible((o) => visited.push(o)); // as three.js looks for things to draw
  assert.ok(visited.includes(body) && !visited.some((o) => o.isBone), 'the renderer passes the bones by');
});

test('passengers at San Bruno take the climbs that its model has', () => {
  // The new hall's stairs and escalators, as its builder writes them in data/stations/san_bruno/people.json.
  const { stations } = JSON.parse(readFileSync(new URL('../../assets/people/platforms_red.json', import.meta.url)));
  const feet = stations['San Bruno'].exits.map(({ s, l, dir }) => [s, l, dir]);
  // the stairs beside their middle handrail, on the half to the right going up
  assert.deepEqual(feet, [[-12016.0, 4.23, 1], [-12016.0, 6.19, 1], [-11994.65, 4.38, 1], [-11993.95, 6.74, 1], [-11919.8, 5.28, -1], [-11920.5, 6.74, -1]]);
});

test('everyone walks through the car doorway without their head in the lintel', () => {
  // top_m: the highest point of the walk clip over every frame, measured by blender/build_people_rocketbox.py
  const meta = JSON.parse(readFileSync(new URL('../../assets/people/people.json', import.meta.url), 'utf8'));
  for (const p of meta.people) {
    const k = doorwayScale(p.height_m);
    assert.ok(k > 0.9 && k <= 1, `${p.name} is drawn at ${k}`);
    const top = p.clips.walk.top_m;
    assert.ok(top * k <= 1.80, `${p.name} walks ${(top * k).toFixed(3)} m high`);
  }
  assert.equal(doorwayScale(1.64), 1, 'most people keep their size');
});
