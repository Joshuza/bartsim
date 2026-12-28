// Run with: npm test   (node --test)
// Which stretches are tunnels, stations and open air, and what keeps a camera out of the cars and over the track
// (src/outsideView.js). The view itself is in cameras.test.js. In a tunnel the camera has places
// of its own, which cameraRoom.test.js measures.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createSpaces, FREE_FLOOR_ABOVE_RAIL_M, liftAboveRail, nearestTrackS, overCars, WALKWAY } from '../src/outsideView.js';

// The first stretch of assets/sf/sections.json: Balboa Park, the box, the open cut, the Glen Park portal, the bore.
const sections = {
  sections: [
    { type: 'station_platform', s0: 300, s1: 513 },
    { type: 'box', s0: 513, s1: 750 },
    { type: 'portal_transition', s0: 750, s1: 768 },
    { type: 'open_cut', s0: 768, s1: 961 },
    { type: 'at_grade', s0: 961, s1: 1221 },
    { type: 'open_cut', s0: 1221, s1: 1461 },
    { type: 'portal_transition', s0: 1461, s1: 1478 },
    { type: 'box', s0: 1478, s1: 1544 },
    { type: 'bored_ring', s0: 1544, s1: 2149 },
    { type: 'station_platform', s0: 2149, s1: 2363 },
  ],
};
const spaces = createSpaces(sections, [[768, 1461]]); // as environment.js openStretches reads them

test('spaces come from the section types, and open air fades in from each portal', () => {
  assert.equal(spaces.kindAt(400), 'station');
  assert.equal(spaces.kindAt(1000), 'open');
  assert.equal(spaces.kindAt(1470), 'box');
  assert.equal(spaces.kindAt(1800), 'bore');
  assert.equal(spaces.openness(1000), 1);
  assert.equal(spaces.openness(1800), 0);
  const mouth = spaces.openness(1440);
  assert.ok(mouth > 0 && mouth < 1, `expected part open at the cut's end, got ${mouth}`);
});

test('the track under the camera is found where the track runs below s 0, as on the Red Line south of Balboa Park', () => {
  // A straight track from s -16000 to 42000 along x.
  const track = { start: -16000, length: 42000, at: (s, out) => ((out[0] = s), (out[1] = 0), (out[2] = 0), out) };
  const camera = { x: -4930, y: 6, z: 12 };
  assert.ok(Math.abs(nearestTrackS(track, camera, -4958, 40) - -4930) < 0.1);
  // and still stops at either end of the built track
  assert.equal(nearestTrackS(track, { x: -16500, y: 0, z: 0 }, -15990, 40), -16000);
  assert.equal(nearestTrackS(track, { x: 42100, y: 0, z: 0 }, 41990, 40), 42000);
});

test('the free camera stays 0.3 m over the highest platform floor, which is 1.07 m over the rail at Richmond', () => {
  const track = { start: 0, length: 1000, at: (s, out) => ((out[0] = s), (out[1] = 0), (out[2] = 0), out) };
  const inTheFloor = { x: 500, y: 1, z: 4 }; // where a drag down left it before: in Richmond's platform floor
  assert.ok(liftAboveRail(track, inTheFloor, 500).y >= 1.07 + 0.3);
});

test('the free camera is lifted over the rail, never under an aerial deck (as at Colma)', () => {
  // An aerial track 8 m up, level, along x.
  const track = { start: 0, length: 1000, at: (s, out) => ((out[0] = s), (out[1] = 8), (out[2] = 0), out) };
  const under = { x: 500, y: 3, z: 4 };
  assert.equal(liftAboveRail(track, under, 500).y, 8 + FREE_FLOOR_ABOVE_RAIL_M);
  const above = { x: 500, y: 20, z: 4 };
  assert.equal(liftAboveRail(track, above, 500).y, 20);
});

test('past the film the open air comes from the centerline, so an aerial track is not taken for a tunnel', () => {
  // The Red Line: South San Francisco's subway, Daly City, the film's stretch, West Oakland, MacArthur with an overpass.
  const film = { sections: [...sections.sections, { type: 'transbay_tube', s0: 2363, s1: 17757 }, { type: 'aerial', s0: 17757, s1: 19549 }, { type: 'station_platform', s0: 19549, s1: 19769 }] };
  const red = createSpaces(film, [[-5000, -4988], [-3631, -69], [440, 513], [768, 1468], [17757, 21438], [23417, 25639], [25702, 27474]]);
  assert.equal(red.kindAt(-2000), 'open');
  assert.equal(red.openness(24500), 1, 'the aerial track by MacArthur');
  assert.equal(red.openness(25670), 1, 'under an overpass');
  assert.equal(red.openness(19659), 1, "West Oakland's platforms stand in the open");
  assert.equal(red.openness(22208), 0, '12th Street');
  assert.equal(red.openness(10000), 0);
  assert.equal(red.openness(400), 0, 'under the concourse of Balboa Park');
  assert.ok(red.openness(480) > 0, 'its other half is open to the sky');
  assert.equal(red.openness(-4994), 0, 'a 12 m gap in a roof');
});


// Pulled in to just over the roof, then pushed off a low ceiling, the camera ended inside the saloon.
test('the outside camera stands over the cars or beside them, never in them', () => {
  assert.ok(overCars(0.5, 2.9) > 3.31, 'lifted over the roof');
  assert.equal(overCars(0.5, 6), 6, 'already over it');
  assert.equal(overCars(2.2, 1.9), 1.9, 'beside the car');
});

test('a train on the other track never runs through a camera between the tracks', () => {
  const closestM = 4.09; // between the two tracks' centres, at s -280 on the Red Line (centerline_red_other.json)
  const [l] = WALKWAY.open;
  assert.ok(l > 1.6 + 0.3 && l < closestM - 1.6 - 0.3, `${l} m left of the track`);
});

test('past the film an underground platform is a station, on whichever side it is', () => {
  const stations = [{ s_platform_start: 1000, s_platform_end: 1213, platform_side: 'right' }];
  const red = createSpaces(null, [[0, 500]], stations);
  assert.equal(red.kindAt(1100), 'station');
  assert.equal(red.kindAt(900), 'bore');
});

// Was: 600 m of open air or it counted as a tunnel, and a list of roofs, where the airport's AirTrain bridge stood by mistake.
test('open air is open however short it is, and a bridge over it is no tunnel', () => {
  const red = createSpaces(null, [[0, 3000], [4000, 4073], [5000, 5400], [5500, 6000], [7000, 7012]]);
  assert.deepEqual(red.open, [[0, 3000], [4000, 4073], [5000, 6000]], 'the last is a gap in a roof');
  assert.equal(red.kindAt(4050), 'open');
  // The Outside view goes by the open air itself: it waits at the mouth of a 100 m roof, which would hide the train.
  assert.deepEqual(red.sky, [[0, 3000], [4000, 4073], [5000, 5400], [5500, 6000]]);
});

test('open air that stops at the end of the line is open to the end, and by a tunnel it is not', () => {
  const red = createSpaces(null, [[0, 250]], [], [0, 3000]);
  assert.equal(red.openness(5), 1);
  assert.ok(red.openness(245) < 0.1);
});

test("the outside view keeps inside the round lining where the tube passes a ventilation structure", () => {
  const tube = createSpaces({ sections: [{ type: 'ventilation_structure', s0: 10761, s1: 10828 }, { type: 'transbay_tube', s0: 10828, s1: 15865 }] }, []);
  assert.equal(tube.kindAt(10800), 'bore');
});
