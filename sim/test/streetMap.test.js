// The streets and place names under the system map (ui/streetMap.js, ui/mapLabels.js, ui/mapGrid.js),
// and the map data pipeline/build_street_map.py builds. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { test } from 'node:test';
import { covers, createGrid, crosses, markBox, markStroke } from '../src/ui/mapGrid.js';
import { nameSpots, stepsOf, textDiscs, uprightAngle } from '../src/ui/mapLabels.js';
import { layerIsStale, ROADS, tilesIn, unpack, viewBounds } from '../src/ui/streetMap.js';

const near = (a, b, eps = 1e-9) => Math.abs(a - b) < eps;

test('a street is unpacked from its steps, past its name', () => {
  assert.deepEqual(unpack([100, 200, 10, 0, -5, 5]), [[100, 200], [110, 200], [105, 205]]);
  assert.deepEqual(unpack([7, 100, 200, 10, 0], 1), [[100, 200], [110, 200]]);
});

test('the tiles in view include those west and south of the origin', () => {
  assert.deepEqual(tilesIn({ x0: -10, y0: 5, x1: 10, y1: 20 }, 100), ['-1,0', '0,0']);
  assert.deepEqual(viewBounds({ x: 0, y: 0, scale: 2 }, 100, 60), { x0: -25, y0: -15, x1: 25, y1: 15 });
});

test('the street layer is drawn again only when the view needs it', () => {
  const layer = { view: { x: 0, y: 0, scale: 1 }, width: 1000, height: 800 };
  const stale = (view, restingMs = 0) => layerIsStale(layer, { x: 0, y: 0, scale: 1, ...view }, 1000, 800, restingMs);
  assert.equal(layerIsStale(null, layer.view, 1000, 800, 0), true);
  assert.equal(layerIsStale(layer, layer.view, 1200, 800, 0), true, 'the window changed');
  assert.equal(stale({}, 1e6), false, 'at rest');
  assert.equal(stale({ x: 240, y: -190 }), false, 'dragged, but still inside the layer');
  assert.equal(stale({ x: 260 }), true, 'dragged past its edge');
  assert.equal(stale({ scale: 1.2 }), false, 'in the middle of a zoom: stretched');
  assert.equal(stale({ scale: 1.2 }, 500), true, 'the zoom has come to rest: drawn sharp');
  assert.equal(stale({ scale: 1.5 }), true, 'zoomed too far to stretch');
});

test('a name goes on a straight part of its street, never round a corner', () => {
  // East for 600 m, then north for 600 m.
  const corner = [[0, 0], [600, 0], [600, 600]];
  const spots = nameSpots(corner, 200);
  assert.ok(spots.length >= 4);
  for (const { x, y, angle, room } of spots) {
    const [fromCorner, way] = y === 0 ? [600 - x, 0] : [y, Math.PI / 2];
    assert.ok(near(angle, way, 0.15), `the name at ${x}, ${y} lies along its street`);
    assert.ok(room / 2 <= fromCorner + 40, `the name at ${x}, ${y} stops short of the corner`);
  }
  assert.deepEqual(nameSpots([[0, 0], [50, 0]], 200), [{ x: 25, y: 0, angle: 0, room: 50 }], 'a short street has one place, as long as it is');
});

test('the name of a bay steps aside without leaving its water, and a park keeps its place', () => {
  assert.ok(stepsOf({ shift: 0.6 }).every(([right]) => Math.abs(right) <= 0.6));
  assert.ok(stepsOf({ shift: 0.6 }).length > 5 && stepsOf({ shift: 2.2 }).length > stepsOf({ shift: 0.6 }).length);
  assert.deepEqual(stepsOf({}), [[0, 0]]);
});

test('names along streets read left to right', () => {
  for (const angle of [0, 1, Math.PI / 2, 2, Math.PI, -1, -2, -Math.PI / 2]) {
    const upright = uprightAngle(angle);
    assert.ok(upright > -Math.PI / 2 - 1e-9 && upright <= Math.PI / 2 + 1e-9);
    assert.ok(near(Math.sin(upright - angle), 0, 1e-9), 'the same line, or turned half round');
  }
});

test('a turned name marks the cells under it and leaves the corners of its box free', () => {
  const grid = createGrid(200, 200);
  for (const d of textDiscs(100, 100, 120, 12, Math.PI / 4)) markBox(grid, { x0: d.x - d.r, y0: d.y - d.r, x1: d.x + d.r, y1: d.y + d.r });
  assert.ok(covers(grid, { x0: 130, y0: 66, x1: 134, y1: 70 }), 'up and to the right, along the text');
  assert.ok(!covers(grid, { x0: 130, y0: 130, x1: 140, y1: 140 }), 'down and to the right, clear of it');
});

test('a stroke off the edge of the grid marks nothing and breaks nothing', () => {
  const grid = createGrid(100, 100);
  markStroke(grid, [-500, -500], [-400, 900], 5);
  markBox(grid, { x0: -50, y0: 10, x1: -20, y1: 20 });
  assert.ok(grid.cells.every((cell) => cell === 0));
  markStroke(grid, [-10, 50], [110, 50], 3);
  assert.ok(covers(grid, { x0: 96, y0: 48, x1: 200, y1: 52 }));
});

test('a way across a line crosses it, and one along its own side does not', () => {
  const grid = createGrid(200, 200);
  markStroke(grid, [100, 0], [100, 200], 4); // a line down the middle
  assert.ok(crosses(grid, [60, 100], [140, 100]), 'from the west side to the east');
  assert.ok(!crosses(grid, [60, 100], [60, 160]), 'south along the west side');
  assert.ok(!crosses(grid, [60, 100], [60, 100]), 'staying put');
  markStroke(grid, [150, 0], [150, 200], 4); // a second line east of the first
  assert.ok(!crosses(grid, [100, 100], [130, 100]), 'from on the first line, off it');
  assert.ok(crosses(grid, [100, 100], [170, 100]), 'from on the first line, across the second');
});

for (const file of ['streets.json', 'streets_near.json']) {
  const url = new URL(`../../assets/map/${file}`, import.meta.url);
  test(`${file}: every street is in the tile it is filed under, with a name from the list`, { skip: !existsSync(url) && `assets/map/${file} is not built` }, () => {
    const data = JSON.parse(readFileSync(url, 'utf8'));
    const kinds = new Set(ROADS.map(({ kind }) => kind));
    for (const [key, tile] of Object.entries(data.tiles)) {
      const [x0, y0] = key.split(',').map((n) => n * data.tileM);
      for (const [kind, streets] of Object.entries(tile)) {
        assert.ok(kinds.has(kind), `the map draws no ${kind}`);
        for (const street of streets) {
          assert.ok(street[0] < data.names.length && street.length >= 5 && street.length % 2 === 1);
          assert.ok(unpack(street, 1).every(([x, y]) => x >= x0 - 1 && x <= x0 + data.tileM + 1 && y >= y0 - 1 && y <= y0 + data.tileM + 1), `a ${kind} leaves tile ${key}`);
        }
      }
    }
    assert.ok(statSync(url).size < 2e6, 'the map must stay a small download');
  });
}
