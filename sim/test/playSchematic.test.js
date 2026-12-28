// The map on the Play screen (src/ui/playSchematic.js and assets/map/play_schematic.json): each line one path, the marks
// where stations cross their lines, where names stand, how the map fits its room or is framed on a phone, which station a pointer
// means, and that the drawing keeps the shape of BART's own system map with BART's track and service. Run with:
// npm test
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { anchorOf, cornersMeet, fitView, frameView, LEAST_UNIT_PX, linesOf, marksOf, nameBox, nameCorners, nearestStation } from '../src/ui/playSchematic.js';
import { STATION_FACTS } from '../src/ui/stationFacts.js';
import { STATION_STREETS } from '../src/ui/stationStreets.js';
import { stationCode } from '../src/ui/trip.js';

const ASSETS = process.env.BARTSIM_ASSETS ?? new URL('../../assets', import.meta.url).pathname;
const read = (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
const [SCHEMATIC, MAP, LINE] = ['/map/play_schematic.json', '/map/bart_map.json', '/sf/centerline_red.json'];
const built = [SCHEMATIC, MAP, LINE].every((url) => existsSync(ASSETS + url));
const SHAPE = '/map/bart_shape.json'; // BART's system map traced: the builder's input (pipeline/build_play_map.py)
const near = (a, b, what) => assert.ok(Math.abs(a - b) < 1e-6, `${what}: ${a} is not ${b}`);

test('each line is one path in pixels, and knows where on it each of its stations is', () => {
  const map = { lines: { red: { path: [[0, 0], [1, -0.5], [2, 0]], at: { A: 0, B: 2 } } } };
  const [band] = linesOf(map, { unit: 10, x: 5, y: 1 });
  assert.equal(band.line, 'red');
  assert.deepEqual(band.points, [[5, 1], [15, -4], [25, 1]], 'through the bend, not straight from A to B');
  assert.deepEqual(band.at, { A: 0, B: 2 });
});

test('a station\'s marks are where it crosses each of its lines, in pixels', () => {
  const map = { stations: { A: { x: 1, y: 1, marks: [[0.8, 1], [1, 1], [1.2, 1]] } } };
  assert.deepEqual(marksOf(map, { unit: 10, x: 0, y: 0 }).A, [[8, 10], [10, 10], [12, 10]]);
});

test('a name stands by the outermost mark on its side, so on a slant it lines up with the end of the marks', () => {
  const slant = [[10, 10], [20, 20], [30, 30]]; // marks across lines that run up to the right
  assert.deepEqual(anchorOf('left', slant), [10, 10]);
  assert.deepEqual(anchorOf('right', slant), [30, 30]);
  assert.deepEqual(anchorOf('above-left', slant), [10, 10]);
  assert.deepEqual(anchorOf('below', [[0, 5], [0, -5]]), [0, 5]);
});

test('a name stands beside its station on its side, clear of the bands', () => {
  assert.deepEqual(nameBox('right', [100, 50], { w: 80, h: 20 }, 12), { x0: 112, y0: 40, x1: 192, y1: 60 });
  assert.deepEqual(nameBox('left', [100, 50], { w: 80, h: 20 }, 12), { x0: 8, y0: 40, x1: 88, y1: 60 });
  assert.deepEqual(nameBox('below-right', [100, 50], { w: 80, h: 20 }, 12), { x0: 112, y0: 62, x1: 192, y1: 82 });
  assert.deepEqual(nameBox('above', [100, 50], { w: 80, h: 20 }, 12), { x0: 60, y0: 18, x1: 140, y1: 38 });
  assert.deepEqual(nameBox('below', [100, 50], { w: 80, h: 20 }, 12), { x0: 60, y0: 62, x1: 140, y1: 82 });
  const up = nameBox('up', [100, 50], { w: 80, h: 20 }, 12);
  assert.ok(up.y1 <= 38 && up.x0 >= 100 && up.y0 < up.y1 - 50, 'slanted up and to the right of a level run');
});

test('a slanted name meets a level one only where its turned words do, not wherever its box does', () => {
  const size = { w: 80, h: 16 };
  const slanted = nameCorners('up', nameBox('up', [100, 100], size, 10), size);
  const xs = slanted.map(([x]) => x);
  assert.ok(Math.abs(Math.min(...xs) - 100) < 1e-9, 'the turned words reach the left of their box');
  // Under the slant's high end: inside its box, clear of its words.
  const under = nameCorners('right', { x0: 150, y0: 72, x1: 180, y1: 88 }, { w: 30, h: 16 });
  assert.ok(!cornersMeet(slanted, under), 'clear of the words');
  // On its foot.
  const onFoot = nameCorners('right', { x0: 95, y0: 80, x1: 135, y1: 96 }, { w: 40, h: 16 });
  assert.ok(cornersMeet(slanted, onFoot), 'on the words');
  // Two slanted names a run apart pass side by side.
  const next = nameCorners('up', nameBox('up', [160, 100], size, 10), size);
  assert.ok(!cornersMeet(slanted, next));
});

test('the whole map fits its room, in the middle, the names counted in pixels that do not grow', () => {
  const things = [{ x: 0, y: 0, left: 100, right: 0, up: 10, down: 10 }, { x: 10, y: 20, left: 0, right: 80, up: 10, down: 10 }];
  const room = { x0: 0, y0: 0, x1: 1000, y1: 900 };
  const view = fitView(things, room, 64);
  assert.ok(Math.abs(view.unit - 44) < 0.1, `as tall as the room allows: ${view.unit}`);
  const [top, bottom] = [view.y - 10, view.y + 20 * view.unit + 10];
  assert.ok(Math.abs(top - (900 - bottom)) < 1, 'as much room over it as under it');
  assert.equal(fitView(things, { ...room, y1: 9000 }, 64).unit, 64, 'and no larger than asked');
});

test('a map too large for a phone keeps the station in view and shows as many names whole as it can', () => {
  const room = { x0: 0, y0: 0, x1: 390, y1: 500 };
  const all = { x0: -400, y0: -300, x1: 400, y1: 600 };
  const boxes = [{ x0: -380, y0: 0, x1: -250, y1: 20 }, { x0: 20, y0: 0, x1: 150, y1: 20 }, { x0: 160, y0: 0, x1: 300, y1: 20 }];
  const at = frameView({ x: 0, y: 10 }, boxes, [], room, all);
  const whole = boxes.filter((b) => b.x0 + at.x >= 0 && b.x1 + at.x <= 390).length;
  assert.equal(whole, 2, 'the two on the right fit together');
  assert.ok(at.x > 8 && at.x < 382, 'the station is still in view');
  assert.equal(frameView({ x: 0, y: 590 }, [], [], room, all).y, 500 - 600, 'never past the map\'s own edge');
});

test('a map goes as far as its own edge where only there the outermost name is whole', () => {
  const [room, all] = [{ x0: 18, y0: 0, x1: 540, y1: 500 }, { x0: -190, y0: 0, x1: 700, y1: 500 }];
  const boxes = [{ x0: -190, y0: 10, x1: -30, y1: 30 }];
  assert.equal(frameView({ x: 101, y: 10 }, boxes, [], room, all).x, 18 + 190); // Steps of 4 px from the middle passed it by
});

test('a name is not made whole by putting stations behind the panel', () => {
  const [room, all] = [{ x0: 18, y0: 0, x1: 462, y1: 500 }, { x0: -190, y0: 0, x1: 700, y1: 500 }];
  const boxes = [{ x0: -190, y0: 10, x1: -30, y1: 30 }];
  const marks = [[[290, 100], [306, 100]], [[290, 140], [306, 140]]];
  const at = frameView({ x: 60, y: 10 }, boxes, marks, room, all);
  assert.ok(marks.every((points) => points[0][0] + at.x <= 476), 'both still show');
});

test('the pointer means the station whose mark or name is nearest, and none when it is far from all', () => {
  const places = [
    { code: 'A', x: 100, y: 100, box: { x0: 20, y0: 90, x1: 80, y1: 110 } },
    { code: 'B', x: 100, y: 130, box: { x0: 20, y0: 120, x1: 80, y1: 140 } },
  ];
  assert.equal(nearestStation(places, 30, 100, 24), 'A', 'on its name');
  assert.equal(nearestStation(places, 104, 127, 24), 'B', 'by its mark');
  assert.equal(nearestStation(places, 300, 300, 24), null);
});

test('every Red Line stop is on the map, a unit or more from any other, so 44 px apart at the least', { skip: !built && 'the map is not built' }, () => {
  const { stations } = read(SCHEMATIC);
  const red = read(LINE).stations.map(stationCode);
  for (const code of red) assert.ok(stations[code], code);
  for (const [i, a] of red.entries()) {
    for (const b of red.slice(i + 1)) {
      const away = Math.hypot(stations[a].x - stations[b].x, stations[a].y - stations[b].y) * LEAST_UNIT_PX;
      assert.ok(away > LEAST_UNIT_PX - 0.1, `${a} and ${b} are ${away.toFixed(1)} px apart`);
    }
  }
});

/** A point is in the water: inside an odd number of rings (the ocean and the bay are one ring, Alameda one inside it). */
const inWater = ([x, y], rings) => rings.filter((ring) => ring.filter(([x0, y0], k) => {
  const [x1, y1] = ring[(k + 1) % ring.length];
  return y0 > y !== y1 > y && x < ((x1 - x0) * (y - y0)) / (y1 - y0) + x0;
}).length % 2).length % 2 === 1;

test('every station on every line is a step from any other, so 44 px apart at the least', { skip: !built && 'the map is not built' }, () => {
  const { stations } = read(SCHEMATIC);
  const codes = Object.keys(stations);
  for (const [i, a] of codes.entries()) {
    for (const b of codes.slice(i + 1)) {
      const away = Math.hypot(stations[a].x - stations[b].x, stations[a].y - stations[b].y);
      assert.ok(away > 1 - 1e-3, `${a} and ${b} are ${away.toFixed(2)} units apart`);
    }
  }
});

// The stations past no crowded run: Oakland's core, the East Bay south of it, Dublin and the airport (pipeline/build_play_map.py).
const STILL = ['K10', 'M10', 'A10', 'M16', 'A20', 'H10', 'A40', 'A50', 'A60', 'A70', 'A80', 'A90', 'S20', 'S40', 'S50', 'L10', 'L20', 'L30', 'H40'];

test('every station is where BART\'s system map puts it, or a little out along its line where BART\'s is crowded', { skip: !(built && existsSync(ASSETS + SHAPE)) && 'the map is not built' }, () => {
  const { stations } = read(SCHEMATIC);
  const traced = read(SHAPE).stations;
  const mean = (points) => [0, 1].map((k) => points.reduce((sum, p) => sum + p[k], 0) / points.length);
  const ours = (codes) => codes.map((c) => [stations[c].x, stations[c].y]);
  const bart = (codes) => codes.map((c) => traced[c].mark);
  const [om, bm] = [mean(ours(STILL)), mean(bart(STILL))];
  const pairs = STILL.map((_, i) => [ours(STILL)[i][0] - om[0], ours(STILL)[i][1] - om[1], bart(STILL)[i][0] - bm[0], bart(STILL)[i][1] - bm[1]]);
  const scale = pairs.reduce((s, [ox, oy, bx, by]) => s + ox * bx + oy * by, 0) / pairs.reduce((s, [ox, oy]) => s + ox * ox + oy * oy, 0); // BART's px in a unit
  for (const code of Object.keys(stations)) {
    const [x, y] = [bm[0] + (stations[code].x - om[0]) * scale, bm[1] + (stations[code].y - om[1]) * scale];
    const away = Math.hypot(x - traced[code].mark[0], y - traced[code].mark[1]) / scale; // BART's ticks stand beside the line: up to 0.6
    assert.ok(away < (STILL.includes(code) ? 0.75 : 1.5), `${code} is ${away.toFixed(2)} units from where BART's map marks it`);
  }
});

test('each line runs unbroken through its stations, every station stands on land and the Tube crosses the bay', { skip: !built && 'the map is not built' }, () => {
  const { stations, lines, water } = read(SCHEMATIC);
  for (const [name, { path, at }] of Object.entries(lines)) {
    for (const [code, k] of Object.entries(at)) {
      const { x, y, marks } = stations[code];
      assert.ok(Math.hypot(path[k][0] - x, path[k][1] - y) < 1, `${name} passes ${code}`);
      if (name !== 'grey') assert.ok(marks.some(([mx, my]) => Math.hypot(mx - path[k][0], my - path[k][1]) < 1e-3), `${code} has a mark on ${name}`);
    }
  }
  for (const [code, { x, y }] of Object.entries(stations)) assert.ok(!inWater([x, y], water), `${code} is in the water`);
  const [sf, oakland] = [stations.M16, stations.M10];
  assert.ok(inWater([(sf.x + oakland.x) / 2, (sf.y + oakland.y) / 2], water), 'between Embarcadero and West Oakland is the bay');
});

test('the map draws only real track, every station once, and BART\'s service until 9 pm on it', { skip: !built && 'the map is not built' }, () => {
  const { stations, lines, ends } = read(SCHEMATIC);
  const { legs, stations: real } = read(MAP);
  assert.deepEqual(Object.keys(stations).sort(), Object.keys(real).sort());
  const isLeg = (a, b) => legs.some((leg) => (leg.a === a && leg.b === b) || (leg.a === b && leg.b === a));
  const order = (name) => Object.keys(lines[name].at).sort((a, b) => lines[name].at[a] - lines[name].at[b]);
  for (const name of Object.keys(lines)) {
    const codes = order(name);
    codes.slice(1).forEach((code, k) => assert.ok(isLeg(codes[k], code), `${name}: ${codes[k]} to ${code}`));
  }
  const next = (name, a, b) => Math.abs(order(name).indexOf(a) - order(name).indexOf(b)) === 1 && order(name).includes(a);
  const linesOn = (a, b) => Object.keys(lines).filter((name) => name !== 'grey' && next(name, a, b));
  // The timetables in effect from 2026-08-10 (https://www.bart.gov/schedules/pdf), as pipeline/build_play_map.py
  assert.deepEqual(linesOn('K30', 'K20').toSorted(), ['orange', 'red', 'yellow']);
  assert.deepEqual(linesOn('K10', 'M10').toSorted(), ['red', 'yellow']);
  assert.deepEqual(linesOn('A10', 'M10').toSorted(), ['blue', 'green'], 'Green and Blue pass 12th St by');
  assert.deepEqual(linesOn('M16', 'M20').toSorted(), ['blue', 'green', 'red', 'yellow']);
  assert.deepEqual(linesOn('M90', 'W10').toSorted(), ['red', 'yellow']);
  assert.deepEqual(linesOn('Y10', 'W40'), ['red'], 'Yellow ends at SFO in the day');
  assert.deepEqual(linesOn('R30', 'R20').toSorted(), ['orange', 'red']);
  assert.deepEqual(ends.Y10.lines, ['yellow']);
  assert.deepEqual(ends.W40.lines, ['red']);
  assert.deepEqual(ends.M90.lines.toSorted(), ['blue', 'green']);
});

test('every Red Line station has its street, the year it opened and, where it is known, its kind of platform', { skip: !built && 'the line is not built' }, () => {
  for (const code of read(LINE).stations.map(stationCode)) {
    assert.ok(STATION_STREETS[code], `${code} street`);
    const facts = STATION_FACTS[code];
    assert.ok(facts && facts.opened >= 1972 && facts.opened <= 2003, `${code} year`);
    assert.ok(facts.platform === null || ['underground', 'elevated', 'ground', 'cut'].includes(facts.platform), code);
  }
  assert.equal(STATION_FACTS.W30.platform, null, 'San Bruno\'s sources disagree');
});
