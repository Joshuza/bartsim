// Passengers on the platform benches (src/peopleSeats.js, assets/people/seats.json).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { PLATFORMS, dealLooks, seededRandom } from '../src/peoplePlacement.js';
import { floorInRouteFrame, isSolid, walkTo } from '../src/peopleFloor.js';
import { floorOf } from './peopleStage.js';
import { SEAT_GAP_M, facesFloor, leaveSeat, seatCrowd, seatsInRouteFrame } from '../src/peopleSeats.js';

const read = (path) => JSON.parse(readFileSync(new URL(`../../assets/${path}`, import.meta.url), 'utf8'));
const { stations: seats } = read('people/seats.json');
const { stations: red } = read('people/platforms_red.json');
const floors = read('people/floors.json');
const platformOf = (name) => PLATFORMS[name] ?? red[name].platform;
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} is not ${b}`);

test('a route running back turns an island and its seats half round, and reverses a side platform along the track', () => {
  const island = { kind: 'island', edge: 1.5, centre: 5 };
  const [there] = seatsInRouteFrame([[110, 4, -90]], island, 100, 500, 1);
  assert.deepEqual([there.s, there.l], [510, 4]);
  near(there.yaw, -Math.PI / 2); // toward our own track
  const [back] = seatsInRouteFrame([[110, 4, -90]], island, 100, 500, -1);
  assert.deepEqual([back.s, back.l], [490, 6]);
  near(back.yaw, Math.PI / 2); // still toward the same track, now the far one
  const side = { kind: 'side', edge: 1.5, centre: 6 };
  const [reversed] = seatsInRouteFrame([[110, 4, 0]], side, 100, 500, -1);
  assert.deepEqual([reversed.s, reversed.l], [490, 4]);
  near(Math.abs(reversed.yaw), Math.PI);
});

test('seats on another platform of the same station are left out', () => {
  const island = { kind: 'island', edge: 1.5, centre: 5 };
  assert.equal(seatsInRouteFrame([[110, 22, 90], [110, -4, 90], [110, 5, 90]], island, 100, 500, 1).length, 1);
});

test('part of the crowd sits, apart from each other and from who stands, and nobody is lost', () => {
  const random = seededRandom(7);
  const crowd = Array.from({ length: 40 }, (_, k) => ({ s: k * 3, l: 2.6, side: k % 2 ? 'near' : 'far', facing: 0, clip: 'idle', variant: k, phase: 0 }));
  const row = Array.from({ length: 30 }, (_, k) => ({ s: 10 + k * 0.62, l: 4.8, yaw: Math.PI / 2 }));
  const placed = seatCrowd(crowd, row, random);
  const sitting = placed.filter((p) => p.seat);
  assert.equal(placed.length, crowd.length);
  assert.ok(sitting.length > 3 && sitting.length < 20, `${sitting.length} sit`);
  for (const a of sitting) {
    assert.match(a.clip, /^sit/);
    for (const b of placed) if (a !== b) assert.ok(Math.hypot(a.s - b.s, a.l - b.l) >= SEAT_GAP_M);
  }
});

test('two of the same person never share a bench', () => {
  const crowd = Array.from({ length: 24 }, (_, k) => ({ s: -50, l: 2.6, clip: 'idle', side: 'near' }));
  const drum = Array.from({ length: 12 }, (_, k) => ({ s: Math.cos(k / 2) * 2, l: 5 + Math.sin(k / 2) * 2, yaw: k / 2 }));
  const random = seededRandom(3);
  const sitting = dealLooks(seatCrowd(crowd, drum, random), Array.from({ length: 16 }, (_, v) => v), () => true, random).filter((p) => p.seat);
  assert.ok(sitting.length > 1);
  assert.equal(new Set(sitting.map((p) => p.variant)).size, sitting.length);
});

test('whoever has no sitting clip never gets a seat', () => {
  const crowd = Array.from({ length: 30 }, (_, k) => ({ s: k, l: 2.6, clip: 'idle', seat: k % 2 ? { s: k } : undefined }));
  const dealt = dealLooks(crowd, [0, 1, 2, 3], (look) => look !== 3, seededRandom(4));
  assert.ok(dealt.some((p) => p.variant === 3) && dealt.every((p) => !p.seat || p.variant !== 3));
});

test('nobody takes the side of a bench that faces a wall', () => {
  // at El Cerrito Plaza and Del Norte the benches stand with their backs against the wall
  for (const name of ['El Cerrito Plaza', 'El Cerrito Del Norte']) {
    const platform = platformOf(name);
    const floor = floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, 1);
    const all = seatsInRouteFrame(seats[name], platform, 0, 0, 1);
    const used = all.filter((seat) => facesFloor(floor, seat));
    assert.ok(used.length > 0, `${name}: nobody can sit`);
    assert.ok(used.every((seat) => Math.sin(seat.yaw) < 0), `${name}: they face the track`);
    const toWall = used.map((seat) => ({ ...seat, yaw: seat.yaw + Math.PI }));
    assert.ok(!toWall.some((seat) => facesFloor(floor, seat)), `${name}: a seat facing the wall is offered`);
  }
});

test('every seat of every station is on its platform, and whoever stands up can walk off', () => {
  for (const [name, list] of Object.entries(seats)) {
    const platform = platformOf(name);
    const floor = floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, 1);
    const here = seatsInRouteFrame(list, platform, 0, 0, 1).filter((seat) => facesFloor(floor, seat));
    if (name !== 'Millbrae') assert.ok(here.length > 0, `${name}: no seat on the platform`); // its benches are across the tracks
    for (const seat of here) {
      const up = leaveSeat(seat);
      assert.ok(!isSolid(floor, up.s, up.l), `${name} s ${seat.s} l ${seat.l}: stands up into something`);
      assert.ok([8, -8].some((way) => walkTo(floor, up, { s: up.s + way, l: platform.strip + 0.4 })), `${name} s ${seat.s} l ${seat.l}: nowhere to walk from the bench`);
      assert.ok(up.l > platform.edge + 0.3 && (platform.kind === 'side' || up.l < 2 * platform.centre - platform.edge - 0.3), `${name} s ${seat.s}: stands up over the edge`);
    }
  }
});

test('no seat stands before a door, a lift or an emergency exit, or on a stair', () => {
  const { stations: doors } = JSON.parse(readFileSync(new URL('./stationDoors.json', import.meta.url), 'utf8'));
  const CLEAR_M = 1.9; // to a sitter's middle: the 1.5 m a wheelchair turns in, and the bench's end beyond its last sitter
  const HALF_DOOR_M = 0.7;
  const FOOT_M = 1;
  const WAITS = { 'San Francisco International Airport': ['lift_0_left', 'lift_0_right'] }; // gone from the builder, still in the model: take this out with the rebuild of
  const faults = [];
  for (const [name, places] of Object.entries(seats)) {
    for (const [s, l] of places) {
      for (const [doorS, doorL, outS, outL, door] of doors[name] ?? []) {
        const out = (s - doorS) * outS + (l - doorL) * outL;
        const aside = Math.abs((s - doorS) * outL - (l - doorL) * outS);
        if (out > 0 && out < CLEAR_M && aside < HALF_DOOR_M && !WAITS[name]?.includes(door)) faults.push(`${name}: a seat at s ${s}, ${out.toFixed(2)} m before ${door}`);
      }
      const { exits } = floorOf(name);
      if (exits.some((foot) => Math.hypot(s - foot.s, l - foot.l) < FOOT_M)) faults.push(`${name}: a seat at s ${s} on a stair or escalator`);
    }
  }
  assert.deepEqual(faults, []);
});
