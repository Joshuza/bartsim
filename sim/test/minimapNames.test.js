// The route map as it is really drawn (ui/minimap.js on a stand-in canvas): wherever a trip starts, every station whose
// dots show has its name beside them, no name stands without dots, and no two names overlap.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LINES, STATIONS } from '../src/ui/bartNetwork.js';
import { boxesMeet } from '../src/ui/lineDiagram.js';
import { typeWidth } from './mapType.js';

const WIDTH = 420; // #route-map in hud.css, and --map-height
const HEIGHT = 330;
const LEG_M = 1000;
const SEEN = 0.05; // fainter than this is not seen
const BESIDE_PX = 52; // the other trains' lane, and the lines that turn off, lie between some stations and their names
const ROW_GAP_PX = 14; // dots closer than this are in one station's row: bands are 10 px apart, two stations' dots 18 or more
const CAPITALS = 0.7; // how tall they are, as a share of the type's size

/** A canvas that notes the dots and the words drawn on it, where they are in it and how strongly. */
function standInCanvas() {
  let at = { x: 0, y: 0 };
  let last = null; // the latest circle
  const saved = [];
  const seen = { dots: [], names: [] };
  const drawn = {
    font: '',
    globalAlpha: 1,
    setTransform: () => (at = { x: 0, y: 0 }),
    translate: (x, y) => (at = { x: at.x + x, y: at.y + y }),
    save: () => saved.push([at, drawn.globalAlpha]),
    restore: () => ([at, drawn.globalAlpha] = saved.pop()),
    arc: (x, y, r) => (last = { x: at.x + x, y: at.y + y, r }),
    fill() {
      if (last && last.r > 2.8 && last.r < 3.7) seen.dots.push({ ...last, alpha: drawn.globalAlpha });
      last = null;
    },
    measureText(text) {
      const size = Number(/ (\d+)px/.exec(drawn.font)[1]);
      return { width: typeWidth(text, size), actualBoundingBoxAscent: CAPITALS * size };
    },
    fillText(text, x, y) {
      const { width, actualBoundingBoxAscent } = drawn.measureText(text);
      seen.names.push({ text, alpha: drawn.globalAlpha, x0: x, x1: x + width, y: y - actualBoundingBoxAscent / 2 });
    },
    createLinearGradient: () => ({ addColorStop() {} }),
  };
  const ctx = new Proxy(drawn, { get: (target, key) => target[key] ?? (() => {}) });
  return { seen, element: { getContext: () => ctx, clientWidth: WIDTH, clientHeight: HEIGHT, getBoundingClientRect: () => ({ width: WIDTH, height: HEIGHT }) } };
}

globalThis.ResizeObserver ??= class { observe() {} };
globalThis.window ??= { devicePixelRatio: 1 };
globalThis.document ??= { documentElement: null };
globalThis.getComputedStyle ??= () => ({ getPropertyValue: () => '' });
const { createMinimap } = await import('../src/ui/minimap.js');

/** What shows on the map of a trip from codes[0] with the train at s and stations[target] next. */
function mapAt(codes, line, s, target) {
  const stations = codes.map((code, i) => ({ name: STATIONS[code].name, gtfs_stop_id: `${code}-1`, s_center: i * LEG_M }));
  const track = { stations, stopPoint: (station) => station.s_center, departurePoint: (station) => station.s_center };
  const { element, seen } = standInCanvas();
  createMinimap(element, track, line).update({ train: { s }, target, phase: 'boarding' }, [], 'imperial');
  const inside = ({ x, y }) => x > 0 && x < WIDTH && y > 0 && y < HEIGHT;
  return {
    dots: seen.dots.filter((dot) => inside(dot) && dot.alpha > SEEN),
    names: [...new Map(seen.names.filter((name) => name.alpha > SEEN).map((name) => [name.text, name])).values()], // each is drawn again over its shadows
  };
}

const gap = (name, dot) => Math.max(name.x0 - dot.x, dot.x - name.x1);
const belong = (name, dot) => Math.abs(name.y - dot.y) < 1 && gap(name, dot) > 0;

/** The dots in rows, one row a station: each square to the line, so at a slant its dots are at different heights. */
function rowsOf(dots) {
  return dots.reduce((rows, dot) => {
    const meets = (row) => row.some((other) => Math.hypot(dot.x - other.x, dot.y - other.y) < ROW_GAP_PX);
    return [...rows.filter((row) => !meets(row)), [dot, ...rows.filter(meets).flat()]];
  }, []);
}

function check(codes, line, s, target, where) {
  const { dots, names } = mapAt(codes, line, s, target);
  const rows = rowsOf(dots);
  assert.equal(rows.length, names.length, `${where}: ${rows.length} rows of dots for ${names.length} names`);
  for (const row of rows) assert.ok(names.some((name) => row.some((dot) => belong(name, dot))), `${where}: dots at ${row[0].x.toFixed()}, ${row[0].y.toFixed()} have no name`);
  for (const name of names) {
    const own = dots.filter((dot) => belong(name, dot)).map((dot) => gap(name, dot));
    assert.ok(own.length && Math.min(...own) < BESIDE_PX, `${where}: ${name.text} has no dots beside it (nearest ${Math.min(...own)} px)`);
    assert.ok(name.x0 >= 0 && name.x1 <= WIDTH, `${where}: ${name.text} is cut off`);
  }
  const boxes = names.map((name) => ({ ...name, y0: name.y - 7, y1: name.y + 7 }));
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => assert.ok(!boxesMeet(a, b), `${where}: ${a.text} and ${b.text} overlap`)));
  return names.map((name) => name.text);
}

for (const line of ['red', 'yellow']) {
  for (const whole of [LINES[line], [...LINES[line]].reverse()]) {
    const toward = STATIONS[whole.at(-1)].name;
    test(`${line} toward ${toward}: from every start station, dots and names go together`, () => {
      whole.slice(0, -1).forEach((code, i) => {
        const names = check(whole.slice(i), line, 0, 1, `starting at ${STATIONS[code].name}`);
        assert.ok(names.length >= 3, `starting at ${STATIONS[code].name} only ${names.join(', ')} show`);
      });
    });

    test(`${line} toward ${toward}: the same all the way along`, () => {
      for (let s = 0; s < (whole.length - 1) * LEG_M; s += LEG_M / 10) {
        check(whole, line, s, Math.floor(s / LEG_M) + 1, `${s / LEG_M} stations along`);
      }
    });
  }
}

test('from West Oakland and Embarcadero, the next stop and the train\'s own station are named', () => {
  for (const [line, from, reversed, wanted] of [
    ['red', 'M10', true, ['West Oakland', 'Embarcadero']], ['red', 'M16', false, ['Embarcadero', 'West Oakland', '12th St/Oakland City Center', '19th St/Oakland', 'MacArthur']],
    ['yellow', 'M10', true, ['West Oakland', 'Embarcadero']], ['yellow', 'M16', false, ['Embarcadero', 'West Oakland']],
  ]) {
    const whole = reversed ? [...LINES[line]].reverse() : LINES[line];
    const names = check(whole.slice(whole.indexOf(from)), line, 0, 1, from);
    for (const name of wanted) assert.ok(names.includes(name), `${line} from ${from}: ${name} is missing among ${names.join(', ')}`);
  }
});
