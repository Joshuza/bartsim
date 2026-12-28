// The BART system map (ui/networkMap.js): its view arithmetic, and the map data that
// pipeline/build_geo_map.py builds (assets/map/bart_map.json). Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { LEGS, STATIONS } from '../src/ui/bartNetwork.js';
import { covers, createGrid, markStroke } from '../src/ui/mapGrid.js';
import { fitView, MAX_SCALE, offsetPolyline, orientLegs, ORDER, placeNames, roundCorners, stationRuns, thinPolyline, zoomAbout } from '../src/ui/networkMap.js';

const DATA = new URL('../../assets/map/bart_map.json', import.meta.url);
const near = (a, b, eps = 1e-9) => Math.abs(a - b) < eps;

test('a line beside another keeps the same distance from it round a corner', () => {
  // East, then north (y down on screen): the copy 10 px to the left runs 10 px north of the
  // first leg and 10 px west of the second, through a mitred corner.
  const moved = offsetPolyline([[0, 0], [100, 0], [100, -100]], 10);
  assert.ok(near(moved[0][1], -10) && near(moved[0][0], 0));
  assert.ok(near(moved[1][0], 90) && near(moved[1][1], -10));
  assert.ok(near(moved[2][0], 90) && near(moved[2][1], -100));
});

test('fitting the whole system, and zooming about a point that stays put', () => {
  const view = fitView({ x0: -1000, y0: -500, x1: 1000, y1: 500 }, 1100, 600, 50);
  assert.equal(view.scale, 0.5);
  const zoomed = zoomAbout(view, 2, 800, 100, 1100, 600);
  const place = (v, sx, sy) => [v.x + (sx - 550) / v.scale, v.y - (sy - 300) / v.scale];
  assert.deepEqual(place(zoomed, 800, 100), place(view, 800, 100));
  assert.equal(zoomed.scale, 1);
  assert.equal(zoomAbout(view, 1000, 800, 100, 1100, 600).scale, MAX_SCALE, 'never closer than its nearest zoom');
});

test('the system map has every station, every leg along real track, and the bay', { skip: !existsSync(DATA) && 'assets/map/bart_map.json is not built' }, () => {
  const map = JSON.parse(readFileSync(DATA, 'utf8'));
  assert.deepEqual(Object.keys(map.stations).sort(), Object.keys(STATIONS).sort());
  assert.equal(map.legs.length, LEGS.length);
  for (const leg of map.legs) {
    const [a, b] = [map.stations[leg.a], map.stations[leg.b]];
    assert.ok(Math.hypot(leg.points[0][0] - a.x, leg.points[0][1] - a.y) < 400, `${leg.a} to ${leg.b} starts at ${leg.a}`);
    assert.ok(Math.hypot(leg.points.at(-1)[0] - b.x, leg.points.at(-1)[1] - b.y) < 400, `${leg.a} to ${leg.b} ends at ${leg.b}`);
  }
  // The Transbay Tube runs under water: its middle is inside the bay's polygon.
  const tube = map.legs.find((leg) => [leg.a, leg.b].sort().join() === 'M10,M16');
  const steps = tube.points.slice(1).map(([x, y], k) => Math.hypot(x - tube.points[k][0], y - tube.points[k][1]));
  let half = steps.reduce((sum, d) => sum + d, 0) / 2;
  const k = steps.findIndex((d) => (half -= d) < 0);
  const middle = tube.points[k]; // the vertex nearest halfway along the tube
  const inside = (ring, [x, y]) => ring.reduce((odd, [x1, y1], k) => {
    const [x0, y0] = ring.at(k - 1);
    return (y1 > y) !== (y0 > y) && x < ((x0 - x1) * (y - y1)) / (y0 - y1) + x1 ? !odd : odd;
  }, false);
  assert.ok(map.water.some((polygon) => inside(polygon[0], middle) && !polygon.slice(1).some((hole) => inside(hole, middle))));
  assert.match(map.credit, /OpenStreetMap contributors/);
});

test('the map credits OpenStreetMap with a link and names no licence', () => {
  const credit = readFileSync(new URL('../src/ui/networkMap.js', import.meta.url), 'utf8').match(/<p class="network-map-credit">.*<\/p>/)[0];
  assert.match(credit, /© <a href="https:\/\/www\.openstreetmap\.org\/copyright"[^>]*>OpenStreetMap contributors<\/a>/);
  assert.doesNotMatch(credit, /ODbL/);
});

// Zoomed out, the offset lines folded back on themselves at bends and flickered as the zoom changed.
test('offset lines never run backwards at any zoom, once thinned', { skip: !existsSync(DATA) }, () => {
  const raw = JSON.parse(readFileSync(DATA, 'utf8'));
  const legs = orientLegs(raw.legs.map((leg) => ({ ...leg, lines: ORDER.filter((l) => leg.lines.includes(l)) })));
  for (const scale of [0.004, 0.006, 0.01, 0.02, 0.05, 0.1, 0.6, MAX_SCALE]) {
    const gap = Math.min(7, Math.max(2.5, scale * 50)) + 1;
    for (const leg of legs) {
      const screen = thinPolyline(leg.points.map(([x, y]) => [x * scale, -y * scale]), leg.lines.length * gap);
      leg.lines.forEach((name, k) => {
        const p = offsetPolyline(screen, ((leg.lines.length - 1) / 2 - k) * gap);
        for (let j = 1; j < p.length; j++) {
          const along = (screen[j][0] - screen[j - 1][0]) * (p[j][0] - p[j - 1][0]) + (screen[j][1] - screen[j - 1][1]) * (p[j][1] - p[j - 1][1]);
          assert.ok(along >= 0, `${name} between ${leg.a} and ${leg.b} folds back at scale ${scale}`);
        }
      });
    }
  }
});

test('thinPolyline keeps both ends and drops points closer than the minimum', () => {
  const thinned = thinPolyline([[0, 0], [1, 0], [2, 0], [10, 0], [10.5, 0]], 5);
  assert.deepEqual(thinned, [[0, 0], [10.5, 0]]);
  assert.deepEqual(thinPolyline([[0, 0], [6, 0], [12, 0]], 5), [[0, 0], [6, 0], [12, 0]]);
});

test('roundCorners keeps the ends and stays within the corner', () => {
  const curve = roundCorners([[0, 0], [100, 0], [100, 100]]);
  assert.deepEqual([curve[0], curve.at(-1)], [[0, 0], [100, 100]]);
  assert.ok(curve.length > 5 && curve.every(([x, y]) => x >= 0 && x <= 100 && y >= 0 && y <= 100));
  assert.ok(!curve.some(([x, y]) => x === 100 && y === 0), 'the corner itself is cut');
});

// A leg drawn the other way round from its neighbour swapped the bundle's order, so lines crossed at stations.
test('shared legs are turned so the lines they carry keep one direction', { skip: !existsSync(DATA) }, () => {
  const raw = JSON.parse(readFileSync(DATA, 'utf8'));
  const legs = orientLegs(raw.legs.map((leg) => ({ ...leg, lines: ORDER.filter((l) => leg.lines.includes(l)) })));
  for (const name of ['red', 'orange', 'green']) {
    const mine = legs.filter((leg) => leg.lines.includes(name));
    const headToHead = mine.filter((x) => mine.some((y) => y !== x && y.b === x.b));
    assert.deepEqual(headToHead, [], `${name} meets itself head to head`);
  }
});

// Station names alternated between the left and the right of the line.
test('stationRuns splits the network into runs between junctions', () => {
  // A line A-B-C-D with a branch C-E: C is a junction.
  const runs = stationRuns([{ a: 'A', b: 'B' }, { a: 'B', b: 'C' }, { a: 'C', b: 'D' }, { a: 'C', b: 'E' }]);
  // A run may be walked either way; turn each so it starts at a terminus.
  const fromEnd = (run) => (run.before === null ? run : { codes: [...run.codes].reverse(), before: run.after, after: run.before });
  const byStart = Object.fromEntries(runs.map(fromEnd).map((run) => [run.codes[0], run]));
  assert.equal(runs.length, 3);
  assert.deepEqual(byStart.A, { codes: ['A', 'B'], before: null, after: 'C' });
  assert.deepEqual(byStart.D, { codes: ['D'], before: null, after: 'C' });
  assert.deepEqual(byStart.E, { codes: ['E'], before: null, after: 'C' });
});

test('placeNames keeps a run on one side, and moves only the name whose side is taken', () => {
  // Five stations down a straight line, 40 px apart, each name 60 by 15 px.
  const dots = ['A', 'B', 'C', 'D', 'E'].map((code, i) => ({ code, x: 200, y: 40 + 40 * i, r: 4 }));
  const runs = [{ codes: ['A', 'B', 'C', 'D', 'E'], before: null, after: null }];
  const screen = { width: 400, height: 300 };
  const sizeOf = () => ({ w: 60, h: 15 });
  const sideOf = (box) => (box.x0 > 200 ? 'right' : 'left');
  const clear = placeNames(dots, runs, screen, sizeOf, () => false);
  assert.deepEqual([...clear.values()].map(sideOf), ['right', 'right', 'right', 'right', 'right']);
  // Something on the right of C and on the left of D: either side has room for four names, so
  // the run keeps the east side, and only C goes across the line.
  const blockers = [{ x0: 205, y0: 110, x1: 300, y1: 130 }, { x0: 100, y0: 150, x1: 195, y1: 170 }];
  const meets = (b) => blockers.some((k) => b.x0 < k.x1 && k.x0 < b.x1 && b.y0 < k.y1 && k.y0 < b.y1);
  const moved = placeNames(dots, runs, screen, sizeOf, meets);
  assert.deepEqual(['A', 'B', 'C', 'D', 'E'].map((code) => sideOf(moved.get(code))), ['right', 'right', 'left', 'right', 'right']);
});

test('placeNames keeps a long name on a diagonal line clear of the next station', () => {
  // Market Street as the map opens: stations 40 to 58 px apart up a 45 degree line, with long names.
  const dots = [['CIVC', 776, 358], ['POWL', 833, 301], ['MONT', 884, 250], ['EMBR', 924, 210]].map(([code, x, y]) => ({ code, x, y, r: 13 }));
  const runs = [{ codes: ['CIVC', 'POWL', 'MONT', 'EMBR'], before: null, after: null }];
  const names = placeNames(dots, runs, { width: 1440, height: 900 }, () => ({ w: 85, h: 15 }), () => false);
  const away = (b, d) => Math.hypot(Math.max(b.x0 - d.x, 0, d.x - b.x1), Math.max(b.y0 - d.y, 0, d.y - b.y1));
  assert.equal(names.size, 4);
  for (const [code, box] of names) {
    const own = dots.find((d) => d.code === code);
    for (const d of dots) if (d !== own) assert.ok(away(box, d) > 1.5 * away(box, own), `${code} is nearly as close to ${d.code}`);
  }
});

test('placeNames never puts a name nearer another station than its own', () => {
  // Stations up a steep diagonal, as through San Francisco on a short screen, with the line's thick
  // band keeping the names well out from their dots.
  const dots = ['A', 'B', 'C', 'D'].map((code, i) => ({ code, x: 100 + 26 * i, y: 140 - 26 * i, r: 7 }));
  const runs = [{ codes: ['A', 'B', 'C', 'D'], before: null, after: null }];
  const band = (b) => [b.x0, b.x1].some((x) => [b.y0, b.y1].some((y) => Math.abs(x + y - 240) < 22));
  const names = placeNames(dots, runs, { width: 400, height: 200 }, () => ({ w: 70, h: 15 }), band);
  const away = (b, d) => Math.hypot(Math.max(b.x0 - d.x, 0, d.x - b.x1), Math.max(b.y0 - d.y, 0, d.y - b.y1));
  assert.ok(names.size > 0);
  for (const [code, box] of names) {
    const own = dots.find((d) => d.code === code);
    assert.ok(dots.every((d) => away(box, own) <= away(box, d)), `${code} reads as another station`);
  }
});

// Zooming made the station names jump from one side of the line to the other and back.
test('names keep their side while the map zooms in and out', { skip: !existsSync(DATA) }, () => {
  const raw = JSON.parse(readFileSync(DATA, 'utf8'));
  const legs = orientLegs(raw.legs.map((leg) => ({ ...leg, lines: ORDER.filter((l) => leg.lines.includes(l)) })));
  const runs = stationRuns(legs);
  const screen = { width: 1440, height: 900 };
  const sizeOf = (code) => ({ w: raw.stations[code].name.length * 6, h: 15 });
  for (const centre of ['M16', 'K30', 'R20', 'W10']) {
    const { x: cx, y: cy } = raw.stations[centre];
    const last = new Map();
    const sides = new Map(); // code -> the sides its name has been on, without repeats
    const zooms = Array.from({ length: 300 }, (_, k) => 0.01 * 1.012 ** k);
    for (const scale of [...zooms, ...zooms.toReversed()]) {
      const at = ([x, y]) => [screen.width / 2 + (x - cx) * scale, screen.height / 2 - (y - cy) * scale];
      const width = Math.min(7, Math.max(2.5, scale * 50));
      const grid = createGrid(screen.width, screen.height);
      for (const leg of legs) {
        const line = thinPolyline(leg.points.map(at), leg.lines.length * (width + 1));
        for (let k = 1; k < line.length; k++) markStroke(grid, line[k - 1], line[k], (leg.lines.length * (width + 1)) / 2 + 1);
      }
      const dots = Object.entries(raw.stations).map(([code, st]) => {
        const [x, y] = at([st.x, st.y]);
        return { code, x, y, r: Math.min(width * 2, Math.max(2.5, scale * 300)) };
      });
      for (const [code, box] of placeNames(dots, runs, screen, sizeOf, (b) => covers(grid, b), () => false, last)) {
        const dot = dots.find((d) => d.code === code);
        const off = (box.x0 + box.x1) / 2 - dot.x;
        const side = off > 0 ? 'right' : 'left';
        const seen = sides.get(code) ?? [];
        if (Math.abs(off) > 2 && seen.at(-1) !== side) sides.set(code, [...seen, side]);
      }
    }
    const jumpy = [...sides].filter(([, seen]) => seen.length > 5).map(([code, seen]) => `${code} ${seen.length - 1}`);
    assert.deepEqual(jumpy, [], `around ${centre}, names that changed side more than four times over 36 times the scale and back`);
  }
});
