// The BART system map: a full-screen geographic map of the whole network, opened with the
// BART Map button on the HUD bar or the N key, from the title screen or while driving (the train
// keeps running). Unlike the route map in the corner (ui/minimap.js), a diagram, this one is
// to scale: the bay and the ocean from OpenStreetMap's coastline, each line along its real
// track from BART's GTFS shapes, every station at its real place, and the train where it
// really is, pointing the way it is going. The data is assets/map/bart_map.json, built by
// pipeline/build_geo_map.py in the sim's own map frame (metres east and north of the
// centerlines' origin), so the train's position from track.at() needs no conversion.
// Under the lines are the streets, parks and place names (ui/streetMap.js and ui/mapLabels.js).
//
// Drag to move it, scroll or pinch to zoom, or use the buttons; on the keyboard the arrow keys
// move, + and - zoom, 0 shows the whole system, C finds the train again, and Esc or N closes it.
//
// Lines that share track run side by side, offset across the screen in the route map's order
// (Red, Orange, Yellow, Blue, Green, then the grey airport connector), as on BART's own map
// (https://www.bart.gov/system-map). Station names keep to one side of the line along each
// stretch between junctions, as on BART's map, and are left out where they would cover
// another name, station or line; zoom in and the rest appear (placeNames).
import { assetUrl } from '../assetUrl.js';
import { codeOf, isStop } from './input.js';
import { shortName } from './mapGeometry.js';
import { covers, createGrid, gridFits, markBox, markDisc, markStroke } from './mapGrid.js';
import { chooseLabels, drawLabels } from './mapLabels.js';
import { LINES } from './routes.js';
import { COLOURS as GROUND, createStreetMap } from './streetMap.js';
import { DEFAULT_TRIP } from './trip.js';

const DATA_URL = '/map/bart_map.json';
const STYLE_URL = new URL('./networkMap.css', import.meta.url).href;
export const ORDER = ['red', 'orange', 'yellow', 'blue', 'green', 'grey'];
const GREY_LINE = '#b0bec7'; // GTFS routes.txt route_color for the Oakland Airport line
const COLOURS = { halo: 'rgb(10 12 14 / 85%)', dot: '#ffffff', dotEdge: '#111316' };
const FOLLOW_SCALE = 0.1; // px per metre when the map opens on the train: about 14 km across a laptop screen
export const MAX_SCALE = 1.6; // about 900 m across a laptop screen: every street has its name
const MARGIN_PX = 48; // round the whole system when it is fitted to the screen
const BAR_PX = 56; // the title and the buttons at the top, which the whole system is fitted under
const PAN_STEP = 0.15; // of the screen, per arrow key press
const ZOOM_STEP = 1.5;
const CURVES_SCALE = 0.15; // from here on the track's corners show, and are rounded
const LABEL_PX = 13;
const SPARE_PX = 6; // the room a name must find round a new place before it moves there (placeNames)...
const GIVE_PX = 2; // ...and how far something may push into a name before it leaves its old one
const SETTLE_MS = 250; // after the zoom stops, the names are laid out afresh, each run on one side again
const SLIDE = 0.2; // of the way to its new place that a name slides each frame
const TRAIN_ROOM_PX = 22; // names keep this far from the train

/**
 * A polyline moved sideways by d pixels, to the left of its direction (screen y down), with
 * each corner mitred so parallel lines stay the same distance apart.
 * @param {number[][]} points [[x, y], ...] in screen pixels
 */
export function offsetPolyline(points, d) {
  if (d === 0 || points.length < 2) return points;
  const normals = points.slice(1).map(([x1, y1], k) => {
    const [x0, y0] = points[k];
    const length = Math.hypot(x1 - x0, y1 - y0) || 1;
    return [(y1 - y0) / length, -(x1 - x0) / length];
  });
  return points.map(([x, y], k) => {
    const a = normals[Math.max(0, k - 1)];
    const b = normals[Math.min(normals.length - 1, k)];
    let [nx, ny] = [a[0] + b[0], a[1] + b[1]];
    const length = Math.hypot(nx, ny) || 1;
    [nx, ny] = [nx / length, ny / length];
    const mitre = Math.min(2, 1 / Math.max(0.5, nx * a[0] + ny * a[1]));
    return [x + nx * d * mitre, y + ny * d * mitre];
  });
}

/**
 * A screen polyline without the points that crowd the one kept before them: kept points are at
 * least minPx apart, and the last point always stays. Zoomed out, a leg's points fall a pixel or
 * two apart, and offsetting such short segments sideways folds them back on themselves at every
 * bend, so the lines flickered and looped as the zoom changed.
 * @param {number[][]} points [[x, y], ...]
 * @param {number} minPx
 */
export function thinPolyline(points, minPx) {
  if (points.length < 3) return points;
  const kept = [points[0]];
  for (let k = 1; k < points.length - 1; k++) {
    const [x, y] = kept.at(-1);
    if (Math.hypot(points[k][0] - x, points[k][1] - y) >= minPx) kept.push(points[k]);
  }
  const last = points.at(-1);
  // The last point replaces a kept one too close to it, so the end stays where the leg ends.
  if (kept.length > 1 && Math.hypot(last[0] - kept.at(-1)[0], last[1] - kept.at(-1)[1]) < minPx) kept.pop();
  kept.push(last);
  return kept;
}

/**
 * A polyline with its corners cut, so the track bends as a curve when the map is close in: each
 * segment keeps its middle half, twice over (Chaikin's corner cutting). The ends stay.
 * @param {number[][]} points [[x, y], ...]
 */
export function roundCorners(points, times = 2) {
  if (times === 0 || points.length < 3) return points;
  const along = ([x0, y0], [x1, y1], t) => [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t];
  const cut = points.slice(1).flatMap((b, k) => [along(points[k], b, 0.25), along(points[k], b, 0.75)]);
  return roundCorners([points[0], ...cut.slice(1, -1), points.at(-1)], times - 1);
}

/**
 * The legs turned, where need be, so that every line runs the same way along each leg it uses,
 * as far as the lines allow. A line's bundle order is set across the screen to the left of a
 * leg's direction (offsetPolyline), so a leg drawn the other way round from its neighbour put
 * the lines in the opposite order there and they crossed over at the station. Lines are
 * taken in ORDER: each is walked from one end to the other, the way that agrees with more of
 * the legs already turned, and the legs it alone has so far are turned to match it.
 * @param {{a: string, b: string, lines: string[], points: number[][]}[]} legs
 */
export function orientLegs(legs) {
  const forward = new Map(); // leg index -> true when it is drawn from a to b
  for (const name of ORDER) {
    const walk = walkLine(legs, name);
    if (!walk.length) continue;
    const agree = walk.filter(({ leg, ahead }) => forward.has(leg) && forward.get(leg) === ahead).length;
    const disagree = walk.filter(({ leg, ahead }) => forward.has(leg) && forward.get(leg) !== ahead).length;
    const flip = disagree > agree;
    for (const { leg, ahead } of walk) if (!forward.has(leg)) forward.set(leg, ahead !== flip);
  }
  return legs.map((leg, i) => (forward.get(i) === false ? { ...leg, a: leg.b, b: leg.a, points: [...leg.points].reverse() } : leg));
}

/** A line's legs in order from one of its ends: [{leg: index, ahead: true when walked a to b}]. */
function walkLine(legs, name) {
  const mine = legs.map((leg, i) => ({ leg, i })).filter(({ leg }) => leg.lines.includes(name));
  const degree = {};
  for (const { leg } of mine) for (const code of [leg.a, leg.b]) degree[code] = (degree[code] ?? 0) + 1;
  let at = Object.keys(degree).sort().find((code) => degree[code] === 1) ?? mine[0]?.leg.a;
  const walk = [];
  const used = new Set();
  for (let next; (next = mine.find(({ leg, i }) => !used.has(i) && (leg.a === at || leg.b === at))); ) {
    used.add(next.i);
    const ahead = next.leg.a === at;
    walk.push({ leg: next.i, ahead });
    at = ahead ? next.leg.b : next.leg.a;
  }
  return walk;
}

/**
 * The runs of stations between junctions, each in order along the line: [{codes, before,
 * after}], where before and after are the junctions (or null at a terminus) the run comes
 * from and goes to. A station with two neighbours is inside a run; a junction (three or
 * more) is in none, and its name is placed on its own.
 * @param {{a: string, b: string}[]} legs
 */
export function stationRuns(legs) {
  const next = new Map();
  for (const { a, b } of legs) {
    for (const [from, to] of [[a, b], [b, a]]) {
      if (!next.has(from)) next.set(from, new Set());
      next.get(from).add(to);
    }
  }
  const through = (code) => next.get(code)?.size <= 2;
  const seen = new Set();
  const runs = [];
  for (const start of [...next.keys()].sort()) {
    if (seen.has(start) || !through(start)) continue;
    // Walk back to one end of the run, then forward to the other, collecting its stations.
    let from = null;
    let at = start;
    for (;;) {
      const back = [...next.get(at)].find((code) => code !== from);
      if (back === undefined || !through(back) || back === start) break;
      [from, at] = [at, back];
    }
    const before = [...next.get(at)].find((code) => code !== from && !through(code)) ?? null;
    const codes = [];
    let prev = before;
    for (let code = at; code !== undefined && through(code) && !seen.has(code); ) {
      seen.add(code);
      codes.push(code);
      const ahead = [...next.get(code)].find((c) => c !== prev && !seen.has(c));
      [prev, code] = [code, ahead];
    }
    const last = codes.at(-1);
    const after = [...next.get(last)].find((code) => code !== codes.at(-2) && code !== before && !through(code)) ?? null;
    runs.push({ codes, before, after });
  }
  return runs;
}

/**
 * Where each station's name goes. The rule: along a run of stations between junctions
 * (stationRuns) every name sits on the same side of the line, left or right of the way the run
 * is walked, whichever side fits more of the run's names. The side follows the line through
 * its bends, so a name changes side of the screen only where the line turns. A name moves to
 * the other side only where its own side is taken by a line, a station or a name placed
 * earlier, even a little further out, and further round its dot only if both are; a name
 * that fits nowhere is left out.
 * Junctions are named last, on the first free side. Runs where `first` holds for a station
 * (the driven line) are named before the others.
 * While the map zooms, the room round each dot changes with every frame. `last` remembers where each
 * name was: a name stays there while it fits, and a new place needs a little room to spare, so names
 * do not jump from side to side. An empty `last` lays them all out afresh.
 * @param {{code: string, x: number, y: number, r: number}[]} dots screen circles
 * @param {{codes: string[], before: string | null, after: string | null}[]} runs
 * @param {{width: number, height: number}} screen
 * @param {(code: string) => {w: number, h: number}} sizeOf the name's box
 * @param {(box: {x0: number, y0: number, x1: number, y1: number}) => boolean} blocked lines and the train
 * @param {(code: string) => boolean} [first]
 * @param {Map<string, {n: number[], gap: number} | 'left' | 'right' | null>} [last] updated here: pass the same one each frame
 * @returns {Map<string, {x0: number, y0: number, x1: number, y1: number}>}
 */
export function placeNames(dots, runs, screen, sizeOf, blocked, first = () => false, last = new Map()) {
  const at = new Map(dots.map((dot) => [dot.code, dot]));
  const placed = new Map();
  const meets = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
  // How far a point is from a box. A name must be nearest its own dot, or it reads as another station's.
  const distance = (box, d) => Math.hypot(Math.max(box.x0 - d.x, 0, d.x - box.x1), Math.max(box.y0 - d.y, 0, d.y - box.y1));
  const fits = (box, dot, spare = 0) => isFree(spare ? { x0: box.x0 - spare, y0: box.y0 - spare, x1: box.x1 + spare, y1: box.y1 + spare } : box, dot);
  const isFree = (box, dot) =>
    box.x0 >= 0 && box.y0 >= 0 && box.x1 <= screen.width && box.y1 <= screen.height &&
    !blocked(box) &&
    ![...placed.values()].some((p) => meets(box, p)) &&
    !dots.some((d) => d !== dot && (distance(box, d) < d.r || distance(box, d) < distance(box, dot)));
  // A w by h box beside the dot, gap pixels out from it in the direction [nx, ny]. On a diagonal its
  // nearest corner faces the dot, so a long name runs away from the line and clear of the next dot.
  const lean = (n) => Math.min(1, Math.max(-1, n * Math.SQRT2));
  const beside = (dot, [nx, ny], gap, { w, h }) => {
    const cx = dot.x + nx * gap + (lean(nx) * w) / 2;
    const cy = dot.y + ny * gap + (lean(ny) * h) / 2;
    return { x0: cx - w / 2, y0: cy - h / 2, x1: cx + w / 2, y1: cy + h / 2 };
  };
  // Close to the dot, then clear of a thick bundle, then clear of the line's next bend.
  const GAPS = (dot) => [dot.r + 4, dot.r + 14, dot.r + 24];
  const ROUND = [[1, 0], [-1, 0], [0, -1], [0, 1], [0.7, -0.7], [0.7, 0.7], [-0.7, -0.7], [-0.7, 0.7]];
  const spareFor = (code) => (last.has(code) ? SPARE_PX : 0); // a name's first place needs none
  const put = (dot, n, gap, box) => {
    last.set(dot.code, { n, gap });
    return placed.set(dot.code, box);
  };
  // Each direction is tried at every gap before the next direction, so a name moves out on its
  // own side before it crosses the line.
  const place = (dot, directions) => {
    const size = sizeOf(dot.code);
    for (const n of directions) {
      for (const [gap, px] of GAPS(dot).entries()) {
        const box = beside(dot, n, px, size);
        if (fits(box, dot, spareFor(dot.code))) return put(dot, n, gap, box);
      }
    }
    return null;
  };
  // Leave a name where it was, or bring it closer on the same side once there is room to spare.
  const keep = (dot) => {
    const was = last.get(dot.code);
    if (!was) return;
    const size = sizeOf(dot.code);
    for (const [gap, px] of GAPS(dot).slice(0, was.gap + 1).entries()) {
      const box = beside(dot, was.n, px, size);
      if (fits(box, dot, gap === was.gap ? -GIVE_PX : SPARE_PX)) return void put(dot, was.n, gap, box);
    }
  };
  // The left of the run's direction at its i-th station, on screen (y down): [dy, -dx] turned.
  const leftOf = (run, i) => {
    const point = (code) => at.get(code);
    const a = point(run.codes[i - 1] ?? run.before) ?? point(run.codes[i]);
    const b = point(run.codes[i + 1] ?? run.after) ?? point(run.codes[i]);
    const [dx, dy] = [b.x - a.x, b.y - a.y];
    const length = Math.hypot(dx, dy) || 1;
    return [dy / length, -dx / length];
  };

  const ordered = [...runs].sort((p, q) => q.codes.some(first) - p.codes.some(first));
  const inRuns = new Set(runs.flatMap((run) => run.codes));
  const junctions = dots.filter((dot) => !inRuns.has(dot.code)).sort((p, q) => first(q.code) - first(p.code));
  // First every name that can stay, then the rest, so no name takes the place of one already there.
  for (const dot of [...ordered.flatMap((run) => run.codes.map((code) => at.get(code)).filter(Boolean)), ...junctions]) keep(dot);

  for (const run of ordered) {
    const stations = run.codes.map((code, i) => ({ dot: at.get(code), left: leftOf(run, i) })).filter((s) => s.dot && !placed.has(s.dot.code));
    if (!stations.length) continue;
    const flip = ([x, y]) => [-x, -y];
    const key = `run ${run.codes[0]}`;
    const roomOn = (dot, n) => GAPS(dot).some((gap) => fits(beside(dot, n, gap, sizeOf(dot.code)), dot, spareFor(dot.code)));
    const count = (side) => stations.filter(({ dot, left }) => roomOn(dot, side === 'left' ? left : flip(left))).length;
    // Ties go to the side that faces east on average, where a name reads away from its line.
    const east = stations.reduce((sum, { left }) => sum + left[0], 0) >= 0 ? 'left' : 'right';
    const leftCount = count('left');
    const rightCount = count('right');
    const side = last.get(key) ?? (leftCount === rightCount ? east : leftCount > rightCount ? 'left' : 'right');
    last.set(key, side);
    for (const { dot, left } of stations) {
      const own = side === 'left' ? left : flip(left);
      place(dot, [own, flip(own)]) ?? place(dot, ROUND);
    }
  }
  for (const dot of junctions) if (!placed.has(dot.code)) place(dot, ROUND);
  for (const { code } of dots) if (!placed.has(code)) last.set(code, null);
  return placed;
}

/** The scale and centre that fit a box of metres { x0, y0, x1, y1 } into a screen of width by height. */
export function fitView(bounds, width, height, margin = MARGIN_PX) {
  const scale = Math.min((width - 2 * margin) / (bounds.x1 - bounds.x0), (height - 2 * margin) / (bounds.y1 - bounds.y0));
  return { x: (bounds.x0 + bounds.x1) / 2, y: (bounds.y0 + bounds.y1) / 2, scale };
}

/** The view zoomed by a factor about a screen point, which stays over the same place. */
export function zoomAbout(view, factor, sx, sy, width, height, minScale = 0) {
  const scale = Math.min(MAX_SCALE, Math.max(minScale, view.scale * factor));
  const [mx, my] = [view.x + (sx - width / 2) / view.scale, view.y - (sy - height / 2) / view.scale];
  return { x: mx - (sx - width / 2) / scale, y: my + (sy - height / 2) / scale, scale };
}

/** Which of the map's lines Play offers: "You can drive the Red Line between Millbrae and Richmond." */
export const drivable = (lines) => `You can drive the ${lines.map(({ name, ends }) => `${name} between ${ends}`).join(' and the ')}.`;

/** The asset with each station's line count and the box round every station. */
function prepare(json) {
  const count = {};
  for (const leg of json.legs) for (const code of [leg.a, leg.b]) count[code] = Math.max(count[code] ?? 0, leg.lines.length);
  const xs = Object.values(json.stations).map((st) => st.x);
  const ys = Object.values(json.stations).map((st) => st.y);
  const legs = orientLegs(json.legs.map((leg) => ({ ...leg, lines: ORDER.filter((l) => leg.lines.includes(l)) }))).map((leg) => ({ ...leg, curve: roundCorners(leg.points) }));
  return { ...json, legs, count, runs: stationRuns(legs), bounds: { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) } };
}

/**
 * The map, closed, with its BART map button on the HUD bar or the line map's corner (#bar-network-map); game.js binds the N key.
 * @returns {{open(): void, close(): void, toggle(): void, isOpen(): boolean, follow(train: () => {x: number, y: number, angle: number} | null, line: string): void}}
 */
export function createNetworkMap() {
  const link = Object.assign(document.createElement('link'), { rel: 'stylesheet', href: STYLE_URL });
  document.head.append(link);
  const root = document.createElement('section');
  root.id = 'network-map';
  root.hidden = true;
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-modal', 'true');
  root.setAttribute('aria-labelledby', 'network-map-title');
  root.innerHTML = `
    <canvas aria-hidden="true"></canvas>
    <header class="network-map-bar">
      <h2 id="network-map-title">BART system map</h2>
      <div class="network-map-buttons">
        <button type="button" data-do="train" title="Key: C">Find train</button>
        <button type="button" data-do="all" title="Key: 0">Whole system</button>
        <button type="button" data-do="out" aria-label="Zoom out" title="Key: −">−</button>
        <button type="button" data-do="in" aria-label="Zoom in" title="Key: +">+</button>
        <button type="button" data-do="close" title="Key: Esc or N">Close<kbd>Esc</kbd></button>
      </div>
    </header>
    <p class="network-map-hint">${drivable(LINES.filter(({ id }) => id === DEFAULT_TRIP.line))}</p>
    <p class="network-map-credit">Map data © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>. Lines and stations: BART GTFS.</p>
    <p class="network-map-status" role="status"></p>`;
  document.body.append(root);
  const canvas = root.querySelector('canvas');
  const ctx = canvas.getContext('2d');
  const $ = (selector) => root.querySelector(selector);

  let data = null;
  let loading = null;
  let view = null;
  let following = true;
  let train = () => null;
  let line = null;
  let frame = 0;
  let grid = null; // what is taken on screen, marked again each frame (markTaken)
  let lineGrid = null; // and of that, the lines alone
  let labels = []; // the streets' and places' names, chosen again when the street layer is (mapLabels.js)
  const namePlaces = new Map(); // where each station's name was last frame (placeNames)
  const nameOffsets = new Map(); // where each name is drawn from its dot, sliding to its place
  let zoomed = { scale: 0, at: 0 }; // the last scale drawn, and when it last changed (0 once the names have settled)
  const labelShifts = new Map(); // and which way each town's or bay's name had stepped aside (mapLabels.js)
  let panels = []; // the boxes over the map that names keep clear of (measurePanels)
  const streets = createStreetMap();
  const calm = () => document.documentElement.classList.contains('still-ui'); // then names move without sliding
  let lastFocus = null;
  let ink = null; // the line colours and the type, from the design tokens (base.css), read on opening
  const pointers = new Map();

  // The same HUD-bar style button as View, HUD and Menu, added to the bar when there is one.
  const button = Object.assign(document.createElement('button'), { type: 'button', id: 'bar-network-map', title: 'Every line and station' });
  button.append('BART map', Object.assign(document.createElement('kbd'), { textContent: 'N' }));
  button.addEventListener('click', () => toggle());
  document.getElementById('bar-menu')?.before(button); // hud.js puts it on the line map's corner while that shows

  function load() {
    loading ??= fetch(assetUrl(DATA_URL))
      .then((response) => {
        if (!response.ok) throw new Error(`${DATA_URL} answered ${response.status}`);
        return response.json();
      })
      .then((json) => {
        data = prepare(json);
        $('.network-map-status').textContent = '';
      })
      .catch((error) => {
        console.error('The system map did not load', error);
        $('.network-map-status').textContent = 'The map did not load. Check the connection and try again.';
        loading = null;
      });
    return loading;
  }

  const size = () => ({ width: canvas.clientWidth, height: canvas.clientHeight });
  // Zoomed out a little past the whole system, but never so far that the edge of the water data shows.
  const minScale = () => {
    const { width, height } = size();
    const { x0, y0, x1, y1 } = data.extent;
    return Math.max(fitView(data.bounds, width, height).scale * 0.9, width / (x1 - x0), height / (y1 - y0));
  };
  /** The view moved, if need be, so the screen stays inside the water data. */
  const keepInside = (v) => {
    const { width, height } = size();
    const { x0, y0, x1, y1 } = data.extent;
    const scale = Math.max(v.scale, minScale());
    const clamp = (c, lo, hi) => Math.min(hi, Math.max(lo, c));
    return { scale, x: clamp(v.x, x0 + width / 2 / scale, x1 - width / 2 / scale), y: clamp(v.y, y0 + height / 2 / scale, y1 - height / 2 / scale) };
  };
  const toScreen = (x, y, { width, height }) => [width / 2 + (x - view.x) * view.scale, height / 2 - (y - view.y) * view.scale];

  function showAll() {
    following = false;
    const { width, height } = size();
    const fitted = fitView(data.bounds, width, height - BAR_PX);
    view = { ...fitted, y: fitted.y + BAR_PX / 2 / fitted.scale };
  }

  function findTrain() {
    const at = train();
    if (!at) return showAll();
    following = true;
    view = { x: at.x, y: at.y, scale: Math.max(view?.scale ?? 0, FOLLOW_SCALE) };
  }

  function zoom(factor, sx = size().width / 2, sy = size().height / 2) {
    if (following && train()) view = { ...view, scale: Math.min(MAX_SCALE, Math.max(minScale(), view.scale * factor)) };
    else view = zoomAbout(view, factor, sx, sy, size().width, size().height, minScale());
  }

  function pan(dx, dy) {
    following = false;
    view = { ...view, x: view.x - dx / view.scale, y: view.y + dy / view.scale };
  }

  function draw() {
    frame = requestAnimationFrame(draw);
    const box = size();
    const ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(box.width * ratio) || canvas.height !== Math.round(box.height * ratio)) {
      canvas.width = Math.round(box.width * ratio);
      canvas.height = Math.round(box.height * ratio);
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = GROUND.land;
    ctx.fillRect(0, 0, box.width, box.height);
    if (!data) return;
    const at = train();
    if (following && at) view = { ...view, x: at.x, y: at.y };
    view = keepInside(view);
    if (streets.draw(ctx, view, box.width, box.height)) labels = chooseLabels(ctx, streets.shown(view.scale), view, box.width, box.height, ink.font);
    const width = Math.min(7, Math.max(2.5, view.scale * 50)); // each line's stroke
    const paths = drawLines(box, width);
    const dots = drawStations(box, width);
    const blocked = markTaken(box, paths, width);
    const trainAt = at && toScreen(at.x, at.y, box);
    if (trainAt) markDisc(blocked, ...trainAt, TRAIN_ROOM_PX);
    const names = drawNames(box, dots, blocked);
    for (const { x, y, r } of dots) markDisc(blocked, x, y, r + 2);
    for (const b of names.values()) markBox(blocked, { x0: b.x0 - 4, y0: b.y0 - 2, x1: b.x1 + 4, y1: b.y1 + 2 });
    drawLabels(ctx, labels, view, box.width, box.height, ink.font, blocked, new Set([...names.keys()].map(nameOf)), labelShifts, lineGrid);
    if (trainAt) drawTrain(trainAt, at.angle);
  }

  function drawLines(box, width) {
    const gap = width + 1;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    // Points closer together than the bundle is wide are dropped before the lines are offset (thinPolyline).
    const paths = data.legs.map((leg) => ({ leg, screen: thinPolyline((view.scale < CURVES_SCALE ? leg.points : leg.curve).map(([x, y]) => toScreen(x, y, box)), leg.lines.length * gap) }));
    // A dark casing under each bundle, then each line on top, side by side.
    for (const { leg, screen } of paths) {
      ctx.beginPath();
      screen.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.lineWidth = leg.lines.length * gap + 2;
      ctx.strokeStyle = COLOURS.dotEdge;
      ctx.stroke();
    }
    for (const { leg, screen } of paths) {
      leg.lines.forEach((name, k) => {
        const points = offsetPolyline(screen, ((leg.lines.length - 1) / 2 - k) * gap);
        ctx.beginPath();
        points.forEach(([x, y], j) => (j ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
        ctx.lineWidth = width;
        ctx.strokeStyle = ink.lines[name];
        ctx.globalAlpha = !line || name === line ? 1 : 0.75;
        ctx.stroke();
      });
    }
    ctx.globalAlpha = 1;
    return paths;
  }

  /**
   * What the names must keep clear of, as a grid (mapGrid.js): the title, the buttons and the notes
   * over the map, and every line, half its bundle to each side. The grid is reused frame to frame.
   */
  function markTaken(box, paths, width) {
    if (!gridFits(grid, box.width, box.height)) [grid, lineGrid] = [createGrid(box.width, box.height), createGrid(box.width, box.height)];
    grid.cells.fill(0);
    for (const { leg, screen } of paths) {
      const half = (leg.lines.length * (width + 1)) / 2 + 1;
      for (let k = 1; k < screen.length; k++) markStroke(grid, screen[k - 1], screen[k], half);
    }
    lineGrid.cells.set(grid.cells); // the lines alone, which a town's name may not step across
    for (const b of panels) markBox(grid, b);
    return grid;
  }

  /** The boxes of the title, the buttons and the notes, measured when the map opens and when the window changes. */
  function measurePanels() {
    const boxes = ['#network-map-title', '.network-map-buttons', '.network-map-hint', '.network-map-credit'].map((selector) => $(selector).getBoundingClientRect());
    panels = boxes.filter((b) => b.width > 0).map((b) => ({ x0: b.left, y0: b.top, x1: b.right, y1: b.bottom }));
  }

  /** White dots with a dark edge, as wide as the lines through them. Returns their screen circles. */
  function drawStations(box, width) {
    const dots = [];
    for (const [code, st] of Object.entries(data.stations)) {
      const [x, y] = toScreen(st.x, st.y, box);
      // As wide as the lines through it, but never so wide that neighbours run together when zoomed out.
      const r = Math.min(Math.max(3.5, ((data.count[code] ?? 1) * (width + 1)) / 2 + 1), Math.max(2.5, view.scale * 300));
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fillStyle = COLOURS.dot;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = COLOURS.dotEdge;
      ctx.stroke();
      dots.push({ code, x, y, r });
    }
    return dots;
  }

  /** The train: a ring in its line's colour with an arrow the way it is heading, under a soft glow. */
  function drawTrain([x, y], angle) {
    const colour = ink.lines[line] ?? '#ffffff';
    ctx.save();
    ctx.translate(x, y);
    ctx.beginPath();
    ctx.arc(0, 0, 18 + 3 * Math.sin(performance.now() / 300), 0, Math.PI * 2);
    ctx.fillStyle = 'rgb(255 255 255 / 18%)';
    ctx.fill();
    ctx.rotate(-angle); // map angle is counterclockwise from east; the screen's y runs down
    ctx.beginPath();
    ctx.moveTo(13, 0);
    ctx.lineTo(-8, -9);
    ctx.lineTo(-4, 0);
    ctx.lineTo(-8, 9);
    ctx.closePath();
    ctx.fillStyle = '#ffffff';
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = colour;
    ctx.stroke();
    ctx.restore();
  }

  const nameOf = (code) => shortName(data.stations[code].name);

  /** Forget where the names were once a zoom has stopped, so they are laid out afresh: held in place all the way, a run's names end up on both sides. */
  function settleNames() {
    if (view.scale !== zoomed.scale) zoomed = { scale: view.scale, at: performance.now() };
    else if (zoomed.at && performance.now() - zoomed.at > SETTLE_MS) {
      namePlaces.clear();
      zoomed = { ...zoomed, at: 0 };
    }
  }

  /** Each station's name beside its dot, where placeNames puts it; returns their boxes. The driven line's stations are named first. */
  function drawNames(box, dots, blocked) {
    ctx.font = `600 ${LABEL_PX}px ${ink.font}`;
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    const onLine = (code) => data.legs.some((leg) => leg.lines.includes(line) && (leg.a === code || leg.b === code));
    const sizeOf = (code) => ({ w: ctx.measureText(nameOf(code)).width, h: LABEL_PX + 2 });
    settleNames();
    const still = calm();
    const names = placeNames(dots, data.runs, box, sizeOf, (b) => covers(blocked, b), onLine, namePlaces);
    for (const { code, x, y } of dots) {
      const b = names.get(code);
      if (!b) {
        nameOffsets.delete(code);
        continue;
      }
      const to = [b.x0 - x, (b.y0 + b.y1) / 2 - y];
      const from = nameOffsets.get(code) ?? to;
      const offset = still ? to : from.map((v, axis) => v + (to[axis] - v) * SLIDE);
      nameOffsets.set(code, offset);
      ctx.lineWidth = 3;
      ctx.strokeStyle = COLOURS.halo;
      ctx.strokeText(nameOf(code), x + offset[0], y + offset[1]);
      ctx.fillStyle = '#f2f3f5';
      ctx.fillText(nameOf(code), x + offset[0], y + offset[1]);
    }
    return names;
  }

  async function open() {
    if (!root.hidden) return;
    lastFocus = document.activeElement;
    const css = getComputedStyle(document.documentElement);
    const lines = Object.fromEntries(ORDER.map((name) => [name, css.getPropertyValue(`--line-${name}`).trim()]));
    ink = { lines: { ...lines, grey: GREY_LINE }, font: css.getPropertyValue('--font-condensed') };
    root.hidden = false;
    for (const memory of [namePlaces, nameOffsets, labelShifts]) memory.clear();
    $('[data-do="close"]').focus();
    $('[data-do="train"]').hidden = !train();
    frame = requestAnimationFrame(draw);
    await load();
    if (root.hidden || !data) return; // closed again, or failed, while it loaded
    streets.open(data.water);
    measurePanels();
    if (!view) (train() ? findTrain() : showAll());
  }

  function close() {
    if (root.hidden) return;
    root.hidden = true;
    cancelAnimationFrame(frame);
    pointers.clear();
    streets.close();
    lastFocus?.focus?.();
  }

  window.addEventListener('resize', () => root.hidden || measurePanels());

  const toggle = () => (root.hidden ? open() : close());

  root.addEventListener('click', (event) => {
    const action = event.target.closest('button')?.dataset.do;
    if (!data && action !== 'close') return;
    ({ train: findTrain, all: showAll, out: () => zoom(1 / ZOOM_STEP), in: () => zoom(ZOOM_STEP), close })[action]?.();
  });

  // Mouse, pen and touch: one pointer drags the map, two pinch it.
  canvas.addEventListener('pointerdown', (event) => {
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, [event.offsetX, event.offsetY]);
  });
  canvas.addEventListener('pointermove', (event) => {
    const was = pointers.get(event.pointerId);
    if (!was || !data) return;
    const now = [event.offsetX, event.offsetY];
    if (pointers.size === 1) pan(now[0] - was[0], now[1] - was[1]);
    else if (pointers.size === 2) {
      const other = [...pointers].find(([id]) => id !== event.pointerId)[1];
      const factor = Math.hypot(now[0] - other[0], now[1] - other[1]) / (Math.hypot(was[0] - other[0], was[1] - other[1]) || 1);
      following = false;
      view = zoomAbout(view, factor, (now[0] + other[0]) / 2, (now[1] + other[1]) / 2, size().width, size().height, minScale());
      pan((now[0] - was[0]) / 2, (now[1] - was[1]) / 2);
    }
    pointers.set(event.pointerId, now);
  });
  for (const type of ['pointerup', 'pointercancel']) canvas.addEventListener(type, (event) => pointers.delete(event.pointerId));
  canvas.addEventListener(
    'wheel',
    (event) => {
      event.preventDefault();
      if (data) zoom(Math.exp(-event.deltaY * 0.0015), event.offsetX, event.offsetY);
    },
    { passive: false },
  );

  // Keys. N opens and closes the map anywhere; while it is open it takes the keys it uses, ahead
  // of the driving keys (ui/input.js), and lets the rest through to the train. Space and Enter press
  // the map's own button in focus (Close, at first), so they never reach the train's brake.
  /** Tab stays on the map: the menu or the HUD behind it cannot be seen. */
  function focusButton(step) {
    const stops = [...root.querySelectorAll('button, a')].filter(isStop);
    stops[(stops.indexOf(document.activeElement) + step + stops.length) % stops.length].focus();
  }
  const KEYS = {
    Escape: close,
    KeyN: close,
    ArrowLeft: () => pan(size().width * PAN_STEP, 0),
    ArrowRight: () => pan(-size().width * PAN_STEP, 0),
    ArrowUp: () => pan(0, size().height * PAN_STEP),
    ArrowDown: () => pan(0, -size().height * PAN_STEP),
    Equal: () => zoom(ZOOM_STEP),
    NumpadAdd: () => zoom(ZOOM_STEP),
    Minus: () => zoom(1 / ZOOM_STEP),
    NumpadSubtract: () => zoom(1 / ZOOM_STEP),
    Digit0: showAll,
    KeyC: findTrain,
    Tab: (event) => focusButton(event.shiftKey ? -1 : 1),
  };
  window.addEventListener(
    'keydown',
    (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
      if (root.hidden) {
        if (codeOf(event) !== 'KeyN' || typing || event.repeat) return;
        open();
      } else {
        if (event.code === 'Space' || event.code === 'Enter') return event.stopPropagation();
        const act = KEYS[codeOf(event)];
        if (!act) return;
        if (data || event.code === 'Tab' || act === close) act(event); // Tab stays on the map while its lines load, too
      }
      event.preventDefault();
      event.stopPropagation();
    },
    { capture: true },
  );

  return {
    open,
    close,
    toggle,
    isOpen: () => !root.hidden,
    /**
     * Show the train while driving: where it is, in the map's metres, and the line it runs on.
     * @param {() => {x: number, y: number, angle: number} | null} where angle counterclockwise from east, radians
     * @param {string} lineId
     */
    follow(where, lineId) {
      train = where;
      line = lineId;
      if (data && !root.hidden) findTrain(); // opened while the trip was loading: show the train now
      else view = null; // opens on the train next time
      $('[data-do="train"]').hidden = false;
    },
  };
}
