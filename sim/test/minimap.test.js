// Where the player's train is marked on the route map: at a stop on the station's dot, and between two
// stops as far along as it is in miles. On the real Red Line, both ways, with the turn at SFO.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createTrack, loadChained } from '../src/track.js';
import { beside, diagramLayout } from '../src/ui/lineDiagram.js';
import { acrossToEdge, downToTop, EDGE_ROOM_PX, trainPlace } from '../src/ui/minimap.js';
import { LINES } from '../src/ui/routes.js';

const fileOf = (url) => new URL(`../../assets${url}`, import.meta.url);
const read = async (url) => JSON.parse(readFileSync(fileOf(url)));
const NEAR_PX = 0.01;

for (const { id, centerlineUrl } of LINES.find((line) => line.id === 'red').directions) {
  if (!existsSync(fileOf(centerlineUrl))) {
    test(`Red Line, ${id}`, { skip: 'assets/sf is not built' }, () => {});
    continue;
  }
  const track = createTrack(await loadChained(centerlineUrl, read));
  const layout = diagramLayout(track.stations, 'red');
  const placeAt = trainPlace(track, layout);

  test(`Red Line, ${id}: stopped at a station, the marker is on the station's dot`, () => {
    track.stations.forEach((station, i) => {
      const u = layout.stationU[i];
      const dot = beside(layout.pointAt(u), layout.offsetAt('red', u));
      for (const s of [track.stopPoint(station), track.departurePoint(station)]) {
        const marker = placeAt(s);
        assert.ok(Math.hypot(marker.x - dot.x, marker.y - dot.y) < NEAR_PX, `${station.name}: the marker is at ${marker.u}, the dot at ${u}`);
      }
    });
  });

  test(`Red Line, ${id}: a share of the miles between two stops is the same share of the way on the map`, () => {
    track.stations.slice(1).forEach((station, i) => {
      const from = track.departurePoint(track.stations[i]);
      const miles = track.stopPoint(station) - from;
      const [u0, u1] = [layout.stationU[i], layout.stationU[i + 1]];
      for (const share of [0.25, 0.5, 0.75]) {
        const { u } = placeAt(from + share * miles);
        assert.ok(Math.abs((u - u0) / (u1 - u0) - share) < 1e-6, `${share} of the way to ${station.name} shows as ${(u - u0) / (u1 - u0)}`);
      }
    });
  });
}

test('the map sits in its corner: right edge on the buttons\' edge, and no empty stretch above the line\'s end', () => {
  const here = { x: 40, y: 100 };
  // Everything in view reaches from x -160 to 90: its right side goes to the canvas's right side, less the shadow's room.
  assert.equal(acrossToEdge(here.x, 90, 420) + (90 - here.x), 420 - EDGE_ROOM_PX);
  // At the end of the line the top name is 10 px above the train, so the train goes up to it.
  assert.equal(downToTop(216, here.y, 90, 40), 50);
  // Mid-line, with far more line above than fits, the train keeps its usual height.
  assert.equal(downToTop(216, here.y, -900, 40), 216);
});
