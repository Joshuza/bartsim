// The map on the Play screen: BART's own system map redrawn in the game's style, all five lines side by
// side where BART's map puts them, each one unbroken path, over its bay. The layout comes from
// assets/map/play_schematic.json (pipeline/build_play_map.py) and the geometry from ui/playSchematic.js. Only the Red
// Line can be picked. Each of its stations is a white pill across every line it stops at, with its name beside it. The
// other lines' stations are grey ticks.
//
// The map fills what the panel (ui/tripPicker.js) leaves of the window. Where all of it fits with the Red Line's
// stations far enough apart, it is shown whole and stays still. Where it does not (a phone, or a touch screen that
// would put them closer than 44 px), it is drawn larger than the room and placed on the station that matters, and a
// drag moves it. With a mouse the Red Line alone is fitted whole first, all its names shown. A pointer means
// the station whose pill or name is nearest. The map is drawn again only when something on it changes.
import { assetUrl } from '../assetUrl.js';
import { playPressClick, playReleaseClick } from './uiSound.js';
import { anchorOf, cornersMeet, fitView, frameView, keepIn, LEAST_UNIT_PX, linesOf, marksOf, nameBox, nameCorners, nearestStation, SLANT } from './playSchematic.js';

const DATA_URL = '/map/play_schematic.json';
const RETRY_MS = 1500; // a second try for the map's file, after a phone's connection drops for a moment
const MOST_UNIT_PX = 60; // the map no larger than this in a large window
const FINE_LEAST_PX = 28; // with a mouse the whole map may be smaller than a finger needs, down to this (1280 x 800 fits)
const RED_LEAST_PX = 24; // and the Red Line alone down to this: a pointer takes the nearest station within REACH_PX
const TOUCH_UNIT_PX = 46; // on a touch screen that cannot show it whole
const MARGIN_PX = 18; // between the map and the edges of its room
const BAND_UNITS = 0.19; // a line's width, in units: as wide for its spacing as on BART's map
const LEAST_BAND_PX = 3;
const LIT_GROW = 1.4; // the trip's stretch of the Red Line, wider
const PILL_UNITS = 0.3; // a Red Line station's pill across its lines, how wide, in units...
const LEAST_PILL_PX = 7;
const OUTLINE_PX = 1.5; // ...and the dark edge round it
const MARK_PX = 6; // from a station's outer mark to the end of its pill or tick (pipeline/build_play_map.py)
const NAME_CLEAR_PX = 10; // from there to a Red Line name...
const OTHER_CLEAR_PX = 7; // ...and to another line's
const BADGE_PX = 16; // a line's letter at its end
const BADGE_STEP_PX = 19;
const BADGE_GAP_PX = 10;
const REACH_PX = 26; // how near the pointer must come
const DRAG_PX = 6; // a press that moves further than this drags the map and picks nothing
const MOVE_MS = 420; // the map moving to another station
const KEY_GAP_PX = 36; // from Millbrae's name to the key of the lines
const KEY_FOOT_PX = 20; // the key's foot above the map's (play.css .trip-lines bottom)
const KEY_CLEAR_PX = 8; // and the least room between it and a name above it
const LINE_CLEAR_PX = 16; // round a station of the Red Line drawn whole: its pill and the bands beside it
const DIM = 0.22; // the other lines once a trip is picked...
const FADED = 0.3; // ...and the Red Line where the trip does not go
const OTHER = 0.4; // the other lines before then: dark, with the Red Line at full strength over them
const OTHER_SIDE = { left: 'right', right: 'left' }; // where a name may stand when its own side has no room
const NUDGES_PX = [0, -8, 8]; // ...and how far up or down from its mark there, past a name beside it (12th St by West Oakland)
const NOTE_UNITS = { x0: 8, x1: 21.6, mid: 7.3 }; // the land right of Oakland, between the Yellow and Blue lines
const NOTE_ROWS = Array.from({ length: 19 }, (_, k) => 3 + k * 0.5); // the heights it may stand at there, in units
const NOTE_MOST_LINES = 3; // nearest the middle in as many lines as this, else in the fewest
const NOTE_PAST_PX = 40; // from a name or letters beside it, so it is not read as part of them
const NOTE_MOST_EM = 24; // the widest it is set, so a wide map gives two short lines
const NOTE_CLEAR_PX = 12; // the least room from the note to a line, a name or the key
const LETTERS = { red: 'R', orange: 'O', yellow: 'Y', green: 'G', blue: 'B' };
const COLOURS = { land: '#1d232a', water: '#12324a', edge: '#0d1013', pill: '#ffffff', pillOff: '#9aa1a9', tick: '#9aa1a9', tickDim: '#4a5159', grey: '#a1a1a1' };

const ease = (t) => 1 - (1 - t) ** 3;
const shifted = (box, x, y) => ({ x0: box.x0 + x, y0: box.y0 + y, x1: box.x1 + x, y1: box.y1 + y });
const inside = (box, room) => box.x0 >= room.x0 && box.y0 >= room.y0 && box.x1 <= room.x1 && box.y1 <= room.y1;
/** A segment comes within `by` of a box (Liang-Barsky on the box grown by `by`); points as [x, y]. */
function crosses([ax, ay], [bx, by_], box, by) {
  const [dx, dy] = [bx - ax, by_ - ay];
  let [t0, t1] = [0, 1];
  for (const [p, q] of [[-dx, ax - (box.x0 - by)], [dx, box.x1 + by - ax], [-dy, ay - (box.y0 - by)], [dy, box.y1 + by - ay]]) {
    if (p === 0) {
      if (q < 0) return false;
      continue;
    }
    const t = q / p;
    if (p < 0) t0 = Math.max(t0, t);
    else t1 = Math.min(t1, t);
    if (t0 > t1) return false;
  }
  return true;
}
const union = (a, b) => ({ x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) });

/**
 * @param {HTMLElement} host the map's element, the whole of the screen
 * @param {{panel: HTMLElement, key: HTMLElement | null}} around panel: what covers part of the map; key: the key of the
 *   lines, put beside the end of the line at the foot of the map
 * @param {{line: string, onPoint(code: string | null): void, onPick(code: string, pointer: string): void}} options
 *   line: the one picked on; onPick is told the kind of pointer that picked ('mouse', 'touch', 'pen')
 */
export function createPlayMap(host, { panel, key, note }, { line, onPoint, onPick }) {
  const canvas = host.querySelector('canvas');
  const ctx = canvas.getContext('2d');
  const calm = () => document.documentElement.classList.contains('still-ui');
  const isTouch = () => window.matchMedia('(pointer: coarse)').matches;
  let data = null; // play_schematic.json, with `water` as a Path2D in units
  let keyRow = 0; // px kept clear along the foot for the key (keyRowOf)
  let loading = null;
  let stops = []; // the line's stations in order: codes
  let names = {}; // code -> its name on the page
  let colours = {};
  let layout = null; // at the unit drawn: {unit, bands, marks, boxes, sizes, extent, pannable}
  let view = null; // {x, y}: where the map's (0, 0) is on the screen
  let move = null; // {from, to, start}
  let room = null;
  let state = { here: null, near: null, clickable: false, lit: null, ends: [], focus: null };
  let frame = 0;
  let pointed = null;
  let pressed = null;
  let places = []; // the Red Line's stations on the screen now, for the pointer
  let [shownSides, shownBoxes] = [{}, {}]; // each name's side and box on the screen now (showNames)
  let overview = false; // the ways are asked: a map larger than its room draws the whole Red Line smaller, both ends in view

  const fetchMap = () =>
    fetch(assetUrl(DATA_URL)).then((response) => {
      if (!response.ok) throw new Error(`${DATA_URL} answered ${response.status}`);
      return response.json();
    });

  /** Fetch the map once a page, with one more try; it rejects if that fails too, so the screen can say so (tripPicker.js). */
  function load(codes) {
    stops = codes;
    for (const [code, name] of Object.entries(names)) { // the other direction came after the map: its last stop can be picked now
      name.classList.toggle('pick', stops.includes(code));
      name.classList.toggle('other', !stops.includes(code));
    }
    resize(); // a Red Line name is larger: laid out at its old size it ran over its mark (Richmond)
    loading ??= fetchMap()
      .catch(() => new Promise((resolve) => setTimeout(resolve, RETRY_MS)).then(fetchMap))
      .then(build)
      .catch((error) => {
        loading = null; // Try again fetches it anew
        throw error;
      });
    return loading;
  }

  function build(map) {
    const water = new Path2D();
    for (const ring of map.water) {
      ring.forEach(([x, y], k) => (k ? water.lineTo(x, y) : water.moveTo(x, y)));
      water.closePath();
    }
    data = { ...map, water };
    const css = getComputedStyle(document.documentElement);
    colours = Object.fromEntries(Object.keys(LETTERS).map((name) => [name, css.getPropertyValue(`--line-${name}`).trim()]));
    names = Object.fromEntries(Object.entries(map.stations).map(([code, { name, side }]) => {
      const element = Object.assign(document.createElement('span'), { textContent: name });
      element.className = `play-name ${stops.includes(code) ? 'pick' : 'other'} ${side}`;
      element.dataset.code = code;
      return [code, element];
    }));
    host.append(...Object.values(names));
    resize();
    document.fonts.ready.then(resize); // the names are measured again in the game's own font
  }

  const isShown = () => host.clientWidth > 0;

  /** How far into the map's room the key's row reaches, with room above it: 0 with no key. */
  function keyRowOf() {
    if (!key) return 0;
    const { fontSize, lineHeight } = getComputedStyle(key); // its type grows with the window (--z)
    const height = parseFloat(lineHeight) || parseFloat(fontSize) * 1.3;
    return Math.max(0, KEY_FOOT_PX + height + KEY_CLEAR_PX - MARGIN_PX);
  }

  /** What the panel leaves of the screen (shown), and that less the margin. */
  function roomOf() {
    const [box, cover] = [host.getBoundingClientRect(), panel.getBoundingClientRect()];
    const shown = { x0: 0, y0: 0, x1: box.width, y1: box.height };
    if (cover.width && cover.height) {
      if (cover.top - box.top > box.height / 3) shown.y1 = cover.top - box.top; // a sheet along the foot
      else shown.x1 = cover.left - box.left; // a panel down the side
    }
    return { x0: shown.x0 + MARGIN_PX, y0: shown.y0 + MARGIN_PX, x1: shown.x1 - MARGIN_PX, y1: shown.y1 - MARGIN_PX, shown };
  }

  /** A station's name beside the end of its marks (marks: marksOf with the map's (0, 0) at the screen's), on its side or another. */
  function boxOf(code, size, marks, side = data.stations[code].side) {
    const box = nameBox(side, anchorOf(side, marks[code]), size, MARK_PX + (stops.includes(code) ? NAME_CLEAR_PX : OTHER_CLEAR_PX));
    // where the page puts it: on a whole pixel (cornerOf), so the plan's names meet only where the drawn ones do
    const [left, top] = cornerOf(side, box, size);
    return shifted(box, Math.round(left) - left, Math.round(top) - top);
  }

  /** The point a name's element is put at (style.translate), from its box: a slanted one turns about its foot's left corner (play.css). */
  function cornerOf(side, box, { h }) {
    return side === 'up' ? [box.x0 + h * Math.sin(SLANT), box.y1 - h] : [box.x0, box.y0];
  }

  const marksAt = (unit) => marksOf(data, { unit, x: 0, y: 0 });

  /** Each station with the pixels its name, marks and end letters take round it at this unit, for fitView. */
  function thingsAt(unit, sizes, codes = null, clear = MARK_PX, named = () => true) {
    const marks = marksAt(unit);
    const whole = codes === null; // the whole map, the only view the key is shown with
    return (codes ?? Object.keys(data.stations)).map((code) => {
      const st = data.stations[code];
      const at = [st.x * unit, st.y * unit];
      const around = marks[code].reduce((box, [x, y]) => union(box, { x0: x - clear, y0: y - clear, x1: x + clear, y1: y + clear }), { x0: at[0] - clear, y0: at[1] - clear, x1: at[0] + clear, y1: at[1] + clear });
      const box = named(code) ? boxOf(code, sizes[code], marks) : null;
      const all = box ? [box, ...badgeBoxes(code, at, box, marks)].reduce(union, around) : around;
      // Past Millbrae the key's row along the foot is kept clear, so Berryessa stands above it.
      const keyed = whole && st.x > (data.stations[stops.at(-1)]?.x ?? Infinity) ? keyRow : 0; // no key before the line is known
      return { x: st.x, y: st.y, left: at[0] - all.x0, right: all.x1 - at[0], up: at[1] - all.y0, down: all.y1 - at[1] + keyed };
    });
  }

  /** fitView with each station's marks at the unit it gives (they grow with the map): fitted at a guess, then again. */
  function fitAt(sizes, space, most, ...rest) {
    const first = fitView(thingsAt(most, sizes, ...rest), space, most);
    return fitView(thingsAt(first.unit, sizes, ...rest), space, most);
  }

  /** The letters at the end of a line: beside the end's name, or along the line past its end. */
  function badgeBoxes(code, at, box, marks) {
    const end = data.ends[code];
    if (!end) return [];
    const count = end.lines.length;
    let x0;
    let y0;
    if (end.along) {
      const half = Math.max(...marks[code].map(([x, y]) => Math.hypot(x - at[0], y - at[1])));
      const reach = half + MARK_PX + BADGE_GAP_PX + BADGE_PX / 2;
      x0 = at[0] + end.along[0] * reach - (count * BADGE_STEP_PX - (BADGE_STEP_PX - BADGE_PX)) / 2;
      y0 = at[1] + end.along[1] * reach - BADGE_PX / 2;
    } else {
      const left = ['left', 'above-left'].includes(data.stations[code].side);
      x0 = left ? box.x0 - BADGE_GAP_PX - count * BADGE_STEP_PX + (BADGE_STEP_PX - BADGE_PX) : box.x1 + BADGE_GAP_PX;
      y0 = (box.y0 + box.y1) / 2 - BADGE_PX / 2;
    }
    return end.lines.map((name, k) => ({ x0: x0 + k * BADGE_STEP_PX, y0, x1: x0 + k * BADGE_STEP_PX + BADGE_PX, y1: y0 + BADGE_PX, name }));
  }

  /** The window or the panel has another size: lay the map out again. */
  function resize() {
    if (!data || !isShown()) return;
    const ratio = window.devicePixelRatio || 1;
    const [width, height] = [host.clientWidth, host.clientHeight];
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) [canvas.width, canvas.height] = [Math.round(width * ratio), Math.round(height * ratio)];
    room = roomOf();
    keyRow = keyRowOf();
    // Measured to the fraction: offsetHeight gives a 19.2 px name as 19, and the plan then let names meet once drawn
    const sizes = Object.fromEntries(Object.entries(names).map(([code, element]) => [code, sizeOf(element)]));
    const least = isTouch() ? LEAST_UNIT_PX : FINE_LEAST_PX;
    const fitted = fitAt(sizes, room, MOST_UNIT_PX);
    const pannable = fitted.unit < least || namesMeet(fitted.unit, sizes);
    const red = pannable && !isTouch() ? redView(sizes) : null; // on every step: it shows the ends the ways are named by too
    const whole = red ?? (overview && pannable ? lineView(sizes) : null);
    const unit = whole ? whole.unit : pannable ? Math.max(least, TOUCH_UNIT_PX) : fitted.unit;
    const marks = marksAt(unit);
    const boxes = Object.fromEntries(Object.keys(data.stations).map((code) => [code, boxOf(code, sizes[code], marks)]));
    const extent = thingsAt(unit, sizes).reduce((e, t) => union(e, { x0: t.x * unit - t.left, y0: t.y * unit - t.up, x1: t.x * unit + t.right, y1: t.y * unit + t.down }), { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity });
    layout = { unit, bands: linesOf(data, { unit, x: 0, y: 0 }), marks, boxes, sizes, extent, pannable, overview: red ? 'red' : whole ? 'ends' : null };
    host.classList.toggle('pannable', pannable && !red); // for the checks: the map moves with a drag
    host.dataset.fit = `${fitted.unit.toFixed(1)} ${Math.round(room.x1 - room.x0)}x${Math.round(room.y1 - room.y0)}`; // for the checks: the unit the whole map would take
    [view, move] = [null, null];
    place(whole ? { x: whole.x, y: whole.y } : pannable ? framed() : { x: fitted.x, y: fitted.y });
  }

  /**
   * The Red Line alone at the size that shows it whole in the room, for the step that asks the way: the ways are named
   * by its ends, so both must be in view. Only the start and the ends keep their names, as the rest could not
   * stand apart at this size; the other lines are drawn as they fall.
   */
  function lineView(sizes) {
    const named = new Set([state.here, ...state.ends].filter((k) => k !== null).map((k) => stops[k]));
    return fitAt(sizes, room, TOUCH_UNIT_PX, stops, LINE_CLEAR_PX, (code) => named.has(code));
  }

  /**
   * The Red Line whole with every one of its names, for a mouse where the whole map is too large for the room (a 1280 x
   * 800 window): every station there is to pick stays in view, and the other lines are drawn as they fall, unnamed
   * Null where even that would be smaller than RED_LEAST_PX or its names would meet.
   */
  function redView(sizes) {
    const fitted = fitAt(sizes, room, MOST_UNIT_PX, stops, LINE_CLEAR_PX);
    host.dataset.red = fitted.unit.toFixed(1); // for the checks: the unit the Red Line alone would take
    return fitted.unit >= RED_LEAST_PX && !namesMeet(fitted.unit, sizes, stops) ? fitted : null;
  }

  /** A name's width and height in CSS pixels, unturned, to the fraction. */
  function sizeOf(element) {
    const { width, height } = getComputedStyle(element);
    return { w: parseFloat(width), h: parseFloat(height) };
  }

  /** Two names cover each other at this unit (of all the stations, or of those listed): the map would be too small to read. */
  function namesMeet(unit, sizes, codes = null) {
    const marks = marksAt(unit);
    const outlines = (codes ?? Object.keys(data.stations)).map((code) => ({ code, corners: nameCorners(data.stations[code].side, boxOf(code, sizes[code], marks), sizes[code]) }));
    const pair = outlines.flatMap((a, i) => outlines.slice(i + 1).filter((b) => cornersMeet(a.corners, b.corners)).map((b) => `${a.code} ${b.code}`))[0];
    if (!codes) host.dataset.crowded = pair ?? ''; // for the checks: why the map is not shown whole
    return Boolean(pair);
  }

  /** On a map larger than its room: placed on the station that matters now, with as many stations in sight and names whole as can be. */
  function framed() {
    const code = stops[state.focus ?? state.here ?? state.near ?? Math.floor(stops.length / 2)];
    const st = data.stations[code];
    return frameView({ x: st.x * layout.unit, y: st.y * layout.unit }, stops.map((c) => layout.boxes[c]), stops.map((c) => layout.marks[c]), room, layout.extent);
  }

  /** A station and its name wholly in the room now. */
  function inView(k) {
    const st = data.stations[stops[k]];
    const [x, y] = [view.x + st.x * layout.unit, view.y + st.y * layout.unit];
    return inside(shifted(layout.boxes[stops[k]], view.x, view.y), room) && inside({ x0: x - 10, y0: y - 10, x1: x + 10, y1: y + 10 }, room);
  }

  function place(wanted) {
    const next = { x: Math.round(wanted.x), y: Math.round(wanted.y) }; // so each name stands where the plan put it (boxOf)
    if (!view || calm()) [view, move] = [next, null];
    else if (Math.hypot(next.x - view.x, next.y - view.y) > 0.5) move = { from: view, to: next, start: performance.now() };
    redraw();
  }

  const redraw = () => (frame ||= requestAnimationFrame(draw));

  function draw(now) {
    frame = 0;
    if (!layout || !view || !isShown()) return;
    if (move) {
      const t = Math.min(1, (now - move.start) / MOVE_MS);
      view = t === 1 ? move.to : { x: move.from.x + (move.to.x - move.from.x) * ease(t), y: move.from.y + (move.to.y - move.from.y) * ease(t) };
      if (t === 1) move = null;
    }
    const ratio = canvas.width / host.clientWidth;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = COLOURS.land;
    ctx.fillRect(0, 0, host.clientWidth, host.clientHeight);
    ctx.setTransform(ratio * layout.unit, 0, 0, ratio * layout.unit, ratio * view.x, ratio * view.y);
    ctx.fillStyle = COLOURS.water;
    ctx.fill(data.water, 'evenodd');
    ctx.setTransform(ratio, 0, 0, ratio, ratio * view.x, ratio * view.y);
    drawBands();
    drawStations();
    drawBadges();
    showNames();
    placeKey();
    placeNote();
    if (move) redraw();
  }

  const placeOf = (code) => stops.indexOf(code);
  const onTrip = (k) => !state.lit || (k - state.lit.from) * (k - state.lit.to) <= 0;
  const isMarked = (k) => k !== -1 && (k === state.here || k === state.near);
  const isEnd = (k) => k !== -1 && (state.ends.includes(k) || k === state.lit?.to);

  function stroke(points, width, colour, alpha = 1) {
    if (points.length < 2) return;
    ctx.globalAlpha = alpha;
    ctx.lineWidth = width;
    ctx.strokeStyle = colour;
    ctx.beginPath();
    points.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  const bandPx = () => Math.max(LEAST_BAND_PX, BAND_UNITS * layout.unit);

  /** The lines, then over the Red Line the trip's stretch of it. */
  function drawBands() {
    const { lit } = state;
    const width = bandPx();
    ctx.lineJoin = ctx.lineCap = 'round';
    const drawn = [...layout.bands.filter((b) => b.line !== line), ...layout.bands.filter((b) => b.line === line)];
    for (const band of drawn) {
      if (band.line === 'grey') {
        ctx.setLineDash([2, 5]);
        stroke(band.points, 3, COLOURS.grey, lit ? 0.6 * DIM : OTHER);
        ctx.setLineDash([]);
        continue;
      }
      const ours = band.line === line;
      if (ours && lit) stroke(band.points, width, COLOURS.land); // under the faded line, so the others do not show through
      stroke(band.points, width, colours[band.line], lit ? (ours ? FADED : DIM) : ours ? 1 : OTHER);
    }
    if (!lit) return;
    for (const band of layout.bands.filter((b) => b.line === line)) {
      const [i, j] = [band.at[stops[lit.from]], band.at[stops[lit.to]]];
      if (i !== undefined && j !== undefined) stroke(band.points.slice(Math.min(i, j), Math.max(i, j) + 1), width * LIT_GROW, colours[line]);
    }
  }

  /** Across the lines at a station: from its first mark to its last, or square to its one line. */
  function acrossAt(code, marks) {
    if (marks.length > 1) {
      const [[x0, y0], [x1, y1]] = [marks[0], marks.at(-1)];
      const length = Math.hypot(x1 - x0, y1 - y0) || 1;
      return [(x1 - x0) / length, (y1 - y0) / length];
    }
    const band = layout.bands.find((b) => code in b.at && b.line !== 'grey') ?? layout.bands.find((b) => code in b.at);
    const k = band.at[code];
    const [a, b] = [band.points[Math.max(0, k - 1)], band.points[Math.min(band.points.length - 1, k + 1)]];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    return [(b[1] - a[1]) / length, -(b[0] - a[0]) / length];
  }

  function drawStations() {
    const { unit, marks } = layout;
    const reach = bandPx() / 2 + 4;
    for (const code of Object.keys(data.stations)) {
      const at = marks[code];
      const k = placeOf(code);
      if (k === -1) { // a grey tick across its lines, as on BART's own map
        const [ux, uy] = acrossAt(code, at);
        stroke([[at[0][0] - ux * reach, at[0][1] - uy * reach], [at.at(-1)[0] + ux * reach, at.at(-1)[1] + uy * reach]], 2.5, COLOURS.tickDim);
        continue;
      }
      const marked = isMarked(k);
      const width = Math.max(LEAST_PILL_PX, PILL_UNITS * unit) * (marked && k !== pressed ? 1.3 : 1);
      const [ux, uy] = acrossAt(code, at);
      const ends = [[at[0][0] - ux * width * 0.25, at[0][1] - uy * width * 0.25], [at.at(-1)[0] + ux * width * 0.25, at.at(-1)[1] + uy * width * 0.25]];
      stroke(ends, width + 2 * OUTLINE_PX, COLOURS.edge);
      stroke(ends, width, onTrip(k) ? COLOURS.pill : COLOURS.pillOff);
      if (marked) stroke(ends, width * 0.4, colours[line]);
    }
  }

  function drawBadges() {
    ctx.font = `800 11px ${getComputedStyle(host).fontFamily}`;
    ctx.textAlign = 'center';
    for (const code of Object.keys(data.ends)) {
      const k = placeOf(code);
      if (unnamedIn(k)) continue; // its letters stand by its name, not drawn in the whole line's view
      const st = data.stations[code];
      for (const badge of badgeBoxes(code, [st.x * layout.unit, st.y * layout.unit], layout.boxes[code], layout.marks)) {
        if (!inside(shifted(badge, view.x, view.y), room.shown)) continue; // half a letter at the edge reads wrong, as a name does
        ctx.globalAlpha = badge.name === line ? 1 : state.lit ? DIM + 0.13 : OTHER + 0.1;
        ctx.fillStyle = colours[badge.name];
        ctx.fillRect(badge.x0, badge.y0, BADGE_PX, BADGE_PX);
        ctx.fillStyle = badge.name === 'yellow' ? '#0d1013' : '#ffffff';
        ctx.fillText(LETTERS[badge.name], badge.x0 + BADGE_PX / 2, badge.y0 + 12.5);
      }
    }
    ctx.globalAlpha = 1;
  }

  /** Unnamed in a whole-line view: asking the way it names the start and the ends only, the Red Line view its own stations only. */
  const unnamedIn = (k) => (layout.overview === 'ends' ? !isMarked(k) && !isEnd(k) : layout.overview === 'red' && k === -1);

  /**
   * The names in their places. A name not wholly in the room is hidden, since half a name off the edge reads wrong.
   * One whose side runs off the room, under the panel or past the window's edge, stands on the other side of its line
   * instead where that is clear of the edge, the lines and the names shown (MacArthur at 900 px wide).
   */
  function showNames() {
    const { shown } = room;
    places = [];
    const codes = Object.keys(names);
    shownSides = Object.fromEntries(codes.map((code) => [code, data.stations[code].side]));
    shownBoxes = Object.fromEntries(codes.map((code) => [code, shifted(layout.boxes[code], view.x, view.y)]));
    const named = (code) => inside(shownBoxes[code], shown) && !unnamedIn(placeOf(code));
    for (const code of codes.filter((c) => !named(c) && OTHER_SIDE[shownSides[c]] && !unnamedIn(placeOf(c)))) {
      const side = OTHER_SIDE[shownSides[code]];
      const [x, y] = anchorOf(side, layout.marks[code]).map((at, k) => at + [view.x, view.y][k]);
      if (!inside({ x0: x, y0: y, x1: x, y1: y }, shown)) continue; // no name for a station out of sight itself
      const others = codes.filter((c) => c !== code && named(c));
      const boxes = NUDGES_PX.map((down) => shifted(boxOf(code, layout.sizes[code], layout.marks, side), view.x, view.y + down));
      const box = boxes.find((b) => inside(b, shown) && clearOf(b, others));
      if (box) [shownSides[code], shownBoxes[code]] = [side, box];
    }
    for (const [code, element] of Object.entries(names)) {
      const k = placeOf(code);
      const box = shownBoxes[code];
      const whole = inside(box, shown);
      const unnamed = unnamedIn(k);
      element.style.visibility = whole && !unnamed ? '' : 'hidden';
      for (const side of Object.keys(OTHER_SIDE)) element.classList.toggle(side, side === shownSides[code]);
      element.classList.toggle('plate', isMarked(k));
      element.classList.toggle('pressed', k !== -1 && k === pressed);
      element.classList.toggle('big', isMarked(k) || isEnd(k));
      element.classList.toggle('off', k !== -1 && !onTrip(k) && !isEnd(k));
      element.classList.toggle('dim', k === -1);
      // On whole pixels, as the plan has it (boxOf): the map at rest stands on a whole pixel too (place)
      const [left, top] = cornerOf(shownSides[code], box, layout.sizes[code]);
      element.style.translate = `${Math.round(left)}px ${Math.round(top)}px`;
      const st = data.stations[code];
      const [x, y] = [view.x + st.x * layout.unit, view.y + st.y * layout.unit];
      if (k !== -1 && inside({ x0: x, y0: y, x1: x, y1: y }, shown)) places.push({ code, x, y, box: whole ? box : { x0: x, y0: y, x1: x, y1: y } });
    }
  }

  /** A name's box on the screen meets none of the lines and none of these names (their boxes as shown). */
  function clearOf(box, others) {
    const onScreen = ([x, y]) => [x + view.x, y + view.y];
    const across = bandPx() / 2;
    return !layout.bands.some((band) => band.points.some((p, k) => k > 0 && crosses(onScreen(band.points[k - 1]), onScreen(p), box, across)))
      && !others.some((code) => { const b = shownBoxes[code]; return b.x0 < box.x1 && box.x0 < b.x1 && b.y0 < box.y1 && box.y0 < b.y1; });
  }

  /** The key of the lines along the foot of the map, past the end of the line there and its letters. */
  function placeKey() {
    if (!key) return;
    const end = stops.at(-1);
    key.classList.toggle('placed', Boolean(end) && !layout.pannable);
    if (!end || layout.pannable) return;
    const st = data.stations[end];
    const badges = badgeBoxes(end, [st.x * layout.unit, st.y * layout.unit], layout.boxes[end], layout.marks);
    const left = Math.max(layout.boxes[end].x1, ...badges.map((b) => b.x1)) + view.x + KEY_GAP_PX;
    key.style.left = `${Math.round(left)}px`;
    key.style.maxWidth = `${Math.max(0, Math.round(room.shown.x1 - left - MARGIN_PX))}px`;
  }

  /**
   * The note that only the Red Line can be ridden, in the empty land between the Yellow and Blue lines: at the
   * height there nearest the middle where it stands wholly in the room, past and clear of every line, name, letter and the
   * key, in few lines. Nowhere is clear: it waits unseen. Placed again only when the map or what it names has changed.
   */
  let noteFor = '';
  function placeNote() {
    if (!note) return;
    if (move) { // unseen while the map moves, so it is not measured again each frame
      note.classList.remove('placed');
      noteFor = '';
      return;
    }
    const asked = [layout.unit, view.x, view.y, room.x0, room.y0, room.x1, room.y1, layout.overview, state.here, state.ends, key?.className, document.fonts?.status].join(' ');
    if (asked === noteFor) return;
    noteFor = asked;
    const { unit } = layout;
    const across = bandPx() / 2 + NOTE_CLEAR_PX;
    const onScreen = ([x, y]) => [x + view.x, y + view.y];
    const nameBoxes = Object.entries(names).filter(([, element]) => element.style.visibility !== 'hidden').map(([code]) => shownBoxes[code]);
    const badges = Object.keys(data.ends).flatMap((code) => badgeBoxes(code, [data.stations[code].x * unit, data.stations[code].y * unit], layout.boxes[code], layout.marks)).map((b) => shifted(b, view.x, view.y));
    const things = [...nameBoxes, ...badges, ...(key?.classList.contains('placed') ? [boxIn(key)] : [])];
    const points = layout.bands.flatMap((band) => band.points.map(onScreen));
    // Past everything at its height: the names keep their size as the map shrinks, so a place in units alone would meet them
    const pastAll = (y0, y1) => Math.max(-Infinity,
      ...things.filter((b) => b.y0 < y1 + NOTE_CLEAR_PX && b.y1 > y0 - NOTE_CLEAR_PX).map((b) => b.x1 + NOTE_PAST_PX),
      ...points.filter(([, y]) => y > y0 - across && y < y1 + across).map(([x]) => x + across));
    const [least, right] = [view.x + NOTE_UNITS.x0 * unit, Math.min(view.x + NOTE_UNITS.x1 * unit, room.x1)];
    const { lineHeight, fontSize } = getComputedStyle(note);
    const line = parseFloat(lineHeight) || 20;
    const most = NOTE_MOST_EM * (parseFloat(fontSize) || 14);
    const fit = (row) => {
      let [x0, width, w, h, top] = [least, 0, 0, 0, 0];
      for (let pass = 0; pass < 3; pass += 1) { // its width sets its height, and its height what it must stand past
        width = Math.max(0, Math.floor(Math.min(right - x0, most)));
        note.style.maxWidth = `${width}px`;
        [w, h] = [note.offsetWidth, note.offsetHeight];
        top = Math.round(view.y + row * unit - h / 2);
        x0 = Math.max(least, pastAll(top, top + h));
      }
      const left = Math.round((x0 + right - w) / 2);
      const box = { x0: left, y0: top, x1: left + w, y1: top + h };
      const near = (b) => b.x0 < box.x1 + NOTE_CLEAR_PX && b.x1 > box.x0 - NOTE_CLEAR_PX && b.y0 < box.y1 + NOTE_CLEAR_PX && b.y1 > box.y0 - NOTE_CLEAR_PX;
      const clear = inside(box, room) && right - x0 >= w
        && !layout.bands.some((band) => band.points.some((p, k) => k > 0 && crosses(onScreen(band.points[k - 1]), onScreen(p), box, across)))
        && !things.some(near);
      return clear ? { left, top, width, lines: Math.round(h / line), off: Math.abs(row - NOTE_UNITS.mid) } : null;
    };
    const best = NOTE_ROWS.map(fit).filter(Boolean).sort((a, b) => (a.lines > NOTE_MOST_LINES) - (b.lines > NOTE_MOST_LINES) || (a.lines > NOTE_MOST_LINES ? a.lines - b.lines : 0) || a.off - b.off)[0];
    if (best) {
      note.style.maxWidth = `${best.width}px`;
      note.style.translate = `${best.left}px ${best.top}px`;
    }
    note.classList.toggle('placed', Boolean(best));
  }

  /** An element's box in the map's pixels. */
  function boxIn(element) {
    const [a, b] = [element.getBoundingClientRect(), host.getBoundingClientRect()];
    return { x0: a.left - b.left, y0: a.top - b.top, x1: a.right - b.left, y1: a.bottom - b.top };
  }

  // --- The pointer ------------------------------------------------------------------
  let held = null; // the press that may become a drag: {id, x, y, dragged}
  let lastType = 'mouse';
  let justDragged = false; // the click that ends a drag picks nothing
  const under = (event) => {
    const origin = host.getBoundingClientRect();
    return nearestStation(places, event.clientX - origin.left, event.clientY - origin.top, REACH_PX);
  };
  function point(code = null) {
    if (code === pointed) return;
    pointed = code;
    onPoint(code);
  }
  function press(code) {
    const k = code === null ? null : placeOf(code);
    if (k === pressed) return;
    pressed = k;
    redraw();
  }

  host.addEventListener('pointerdown', (event) => {
    lastType = event.pointerType;
    held = { id: event.pointerId, x: event.clientX, y: event.clientY, dragged: false };
    if (!(state.clickable || event.pointerType !== 'mouse')) return;
    const code = under(event);
    press(code);
    if (code) playPressClick(); // the station names are drawn, not buttons, so the menus' click does not reach them
  });
  host.addEventListener('pointermove', (event) => {
    if (!held) return event.pointerType === 'mouse' && (event.movementX || event.movementY) && point(under(event)); // one lying still, as the map changes under it, points at nothing new
    if (event.pointerId !== held.id || !layout?.pannable || layout.overview) return; // the whole line in view needs no drag
    const [dx, dy] = [event.clientX - held.x, event.clientY - held.y];
    if (!held.dragged && Math.hypot(dx, dy) < DRAG_PX) return;
    if (!held.dragged) {
      host.setPointerCapture(event.pointerId);
      press(null);
    }
    held = { ...held, x: event.clientX, y: event.clientY, dragged: true };
    move = null;
    const { extent } = layout;
    view = { x: keepIn(view.x + dx, room.x1 - extent.x1, room.x0 - extent.x0), y: keepIn(view.y + dy, room.y1 - extent.y1, room.y0 - extent.y0) };
    redraw();
  });
  for (const type of ['pointerup', 'pointercancel']) {
    window.addEventListener(type, () => {
      justDragged = Boolean(held?.dragged);
      held = null;
      if (data) press(null);
    });
  }
  host.addEventListener('pointerleave', () => held || point());
  host.addEventListener('click', (event) => {
    if (justDragged || event.detail > 1) return; // nor does the second half of a double click
    const code = under(event);
    if (!code) return;
    playReleaseClick();
    onPick(code, lastType);
  });

  // The screen opening, closing and turning on its side, and the panel changing size, all move the room.
  const watcher = new ResizeObserver(() => {
    if (isShown()) return resize();
    view = null;
    point();
  });
  watcher.observe(host);
  watcher.observe(panel);

  return {
    /** Fetch the map and mark the line's stations on it, given their codes in order. */
    load,
    /**
     * What the map shows, as places in the line's order.
     * @param {{here: number | null, near: number | null, clickable: boolean, lit: {from: number, to: number} | null, ends: number[], focus: number | null}} next
     *   here: the start picked; near: the station pointed at or reached with the keys; clickable: a click where the
     *   pointer is picks something; lit: the trip's stretch, or null for the whole line; ends: the ends of the line the
     *   ways run to; focus: the station a map larger than its room keeps in view
     */
    show(next) {
      const refocus = next.focus !== state.focus; // a map the player has dragged stays where they left it till then
      state = next;
      host.style.cursor = next.clickable ? 'pointer' : '';
      if (overview !== next.ends.length > 0) {
        overview = next.ends.length > 0;
        if (data && isShown()) return resize(); // to the whole line and back, laid out anew
      }
      if (refocus && layout && view && layout.pannable && !layout.overview && next.focus !== null && !inView(next.focus)) place(framed());
      redraw();
    },
    /** Where a station is drawn, in the map's units (x to the right, y down); null before the map has loaded (tripPicker.js). */
    placeAt: (code) => (data?.stations[code] ? [data.stations[code].x, data.stations[code].y] : null),
    /** A station's name as the map writes it, which is how BART's own map writes it; none before it has loaded. */
    nameOf: (code) => data?.stations[code]?.name ?? null,
    /** The lines that call at a station, as the map draws them; none before it has loaded. */
    linesAt: (code) => (data ? Object.entries(data.lines).filter(([name, { at }]) => code in at && name in LETTERS).map(([name]) => name) : []),
  };
}
