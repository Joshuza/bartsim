// The names on the system map's streets (ui/streetMap.js): towns, water, parks, airports and
// neighbourhoods set level, street names set along their streets, and freeways' route numbers on
// small plates. The BART stations' names come first (ui/networkMap.js placeNames); these take the
// room that is left, the most important first, and each shows only over the zooms it is useful at.
//
// Two steps. chooseLabels picks the names for a view a little larger than the screen, and runs only
// when the street layer is drawn again. drawLabels sets them each frame, and leaves out any that a
// line, a station or its name has moved onto.
import { covers, createGrid, crosses, markDisc } from './mapGrid.js';
import { COLOURS, tilesIn, unpack, viewBounds } from './streetMap.js';

const OVERSCAN = 0.25; // of the screen, past each edge: names are chosen for it too, ready to be dragged in
const SPOT_STEP_M = { freeway: 1500, primary: 600, secondary: 600, tertiary: 200, street: 200 }; // a name may go every this far along its street...
const ROOM_STEPS_M = [40, 80, 140, 220, 340, 520]; // ...and takes up to this much street each way...
const STRAIGHT_M = 5; // ...as long as the street bends no further than this from a straight line
const REPEAT_PX = 340; // between two places with the same name
const HALO_PX = 3;
const PLATE_PAD_PX = 4;
const SPARE_PX = 5; // the room a hidden name must find before it shows again

// How each kind of name is set. It shows from `from` to `to` (px per metre); `rank` puts the more
// important kinds first; `fit` asks for a name no wider than its area, or a little more; `shift`
// lets a name step aside where a line runs through its place (SHIFTS), sideways by so many of its own
// widths at most: water's little, or the name would stand on land.
const PLACES = {
  water: { rank: 1, from: 0, to: 0.4, size: 13, colour: '#5688a8', italic: true, spacing: 1.5, shift: 0.6 },
  city: { rank: 0, from: 0.006, to: 0.16, size: 13, colour: '#a3abb5', spacing: 1.2, capitals: true, shift: 2.2 },
  airport: { rank: 2, from: 0.02, to: 2, size: 12, colour: '#a3abb5', spacing: 1 },
  town: { rank: 4, from: 0.018, to: 0.25, size: 12, colour: '#98a0aa', spacing: 0.4, shift: 2.2 },
  suburb: { rank: 5, from: 0.05, to: 0.9, size: 12, colour: '#98a0aa', spacing: 1, capitals: true },
  park: { rank: 6, from: 0.015, to: 2, size: 11, colour: '#6f9b7f', fit: 1.5 },
  lake: { rank: 6, from: 0.03, to: 2, size: 11, colour: '#5688a8', italic: true, fit: 1.5 },
  neighbourhood: { rank: 7, from: 0.085, to: 2, size: 12, colour: '#8f97a1' },
};
const OWN_PLACE = [[0, 0]]; // a street's name stays on its street
const STREETS = {
  freeway: { rank: 3, from: 0, to: 2, size: 10, colour: '#d6d3c4', plate: '#3d3c33' },
  primary: { rank: 8, from: 0.16, to: 2, size: 11, colour: '#a9b0b9' },
  secondary: { rank: 9, from: 0.2, to: 2, size: 11, colour: '#a0a7b0' },
  tertiary: { rank: 10, from: 0.42, to: 2, size: 11, colour: '#949ba4' },
  street: { rank: 11, from: 0.8, to: 2, size: 11, colour: '#878e98' },
};

// Where a town's or a bay's name may go when its own place is taken, in shares of its width and height, nearest first.
const SHIFTS = [[0, 0], [0, -1.2], [0, 1.2], [-0.6, 0], [0.6, 0], [-0.6, -1.5], [0.6, -1.5], [-0.6, 1.5], [0.6, 1.5], [-0.5, -3], [0.5, -3], [-0.5, 3], [0.5, 3],
  [-1.1, 0], [1.1, 0], [-1.1, -1.6], [1.1, -1.6], [-1.1, 1.6], [1.1, 1.6], [-1.6, 0], [1.6, 0], [-1.6, -1.6], [1.6, -1.6], [-2.2, -1.6], [2.2, -1.6], [-2.2, 1.6], [2.2, 1.6]];

/** The places a kind of name may step to, its own place first. */
export const stepsOf = ({ shift = 0 }) => SHIFTS.filter(([right], i) => i === 0 || (shift > 0 && Math.abs(right) <= shift));
for (const style of Object.values(PLACES)) style.steps = stepsOf(style); // once, not for each name in each frame

/** The point a distance along a street, whose points' distances from its start are `along`. */
function pointAt(points, along, at) {
  let k = 1;
  while (k < points.length - 1 && along[k] < at) k++;
  const t = (at - along[k - 1]) / (along[k] - along[k - 1] || 1);
  return points[k - 1].map((from, axis) => from + (points[k][axis] - from) * t);
}

/**
 * Where a street's name can go: places along it with the direction it runs there and the length
 * of it that is near enough straight.
 * @param {number[][]} points the street, in metres
 * @param {number} stepM between two places
 * @returns {{x: number, y: number, angle: number, room: number}[]} angle counterclockwise from east, room in metres
 */
export function nameSpots(points, stepM) {
  const along = [0];
  for (let k = 1; k < points.length; k++) along.push(along[k - 1] + Math.hypot(points[k][0] - points[k - 1][0], points[k][1] - points[k - 1][1]));
  const length = along.at(-1);
  const count = Math.max(1, Math.floor(length / stepM));
  const spots = [];
  for (let i = 0; i < count; i++) {
    const at = (length * (i + 0.5)) / count;
    const [x, y] = pointAt(points, along, at);
    let spot = null;
    for (const half of [Math.min(ROOM_STEPS_M[0], length / 2), ...ROOM_STEPS_M.slice(1)]) {
      if (at - half < -1e-6 || at + half > length + 1e-6) break;
      const [a, b] = [pointAt(points, along, at - half), pointAt(points, along, at + half)];
      const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
      const chord = Math.hypot(dx, dy);
      const off = (p) => Math.abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / (chord || 1);
      // The middle and the quarter points: enough to see a bend either way.
      const bends = [at - half / 2, at, at + half / 2].some((d) => off(pointAt(points, along, d)) > STRAIGHT_M);
      if (bends || chord < half) break;
      spot = { x, y, angle: Math.atan2(dy, dx), room: 2 * half };
    }
    if (spot) spots.push(spot);
  }
  return spots;
}

/** An angle turned half round where need be, so that text along it reads left to right. */
export function uprightAngle(angle) {
  let a = Math.atan2(Math.sin(angle), Math.cos(angle));
  if (a > Math.PI / 2) a -= Math.PI;
  if (a <= -Math.PI / 2) a += Math.PI;
  return a;
}

/** Circles along a piece of text width by height pixels, turned by angle (counterclockwise) about its middle. */
export function textDiscs(x, y, width, height, angle) {
  const r = height / 2;
  const reach = Math.max(0, width / 2 - r);
  const count = Math.max(1, Math.ceil((2 * reach) / (1.5 * r)));
  return Array.from({ length: count + 1 }, (_, k) => {
    const d = -reach + (2 * reach * k) / count;
    return { x: x + Math.cos(angle) * d, y: y - Math.sin(angle) * d, r };
  });
}

const discBox = ({ x, y, r }) => ({ x0: x - r, y0: y - r, x1: x + r, y1: y + r });
const isFree = (grid, discs) => !discs.some((disc) => covers(grid, discBox(disc)));

/** The name spots of every street of a tile, worked out once and kept on its file: { kind: [{text, x, y, angle, room}] }. */
function tileSpots(file, key, kind, stepM) {
  file.spots ??= new Map();
  const id = `${key} ${kind}`;
  if (!file.spots.has(id)) {
    const streets = (file.tiles[key]?.[kind] ?? []).filter(([name]) => name);
    file.spots.set(id, streets.flatMap((street) => nameSpots(unpack(street, 1), stepM).map((spot) => ({ ...spot, text: file.names[street[0]] }))));
  }
  return file.spots.get(id);
}

/** Everything that could be named in a view, most important first. */
function candidates(files, view, bounds) {
  const inside = ({ x, y }) => x >= bounds.x0 && x <= bounds.x1 && y >= bounds.y0 && y <= bounds.y1;
  const showing = ({ from, to }) => view.scale >= from && view.scale < to;
  const found = [];
  for (const file of files) {
    for (const place of file.places) {
      const style = PLACES[place.kind];
      if (style && showing(style) && inside(place)) found.push({ style, text: style.capitals ? place.name.toUpperCase() : place.name, name: place.name, x: place.x, y: place.y, angle: 0, room: style.fit ? 2 * place.r * style.fit : Infinity });
    }
    const keys = tilesIn(bounds, file.tileM);
    for (const [kind, style] of Object.entries(STREETS)) {
      if (!showing(style)) continue;
      for (const key of keys) {
        for (const spot of tileSpots(file, key, kind, SPOT_STEP_M[kind])) {
          if (inside(spot)) found.push({ style, ...spot, name: spot.text, angle: uprightAngle(spot.angle) });
        }
      }
    }
  }
  return found.sort((a, b) => a.style.rank - b.style.rank); // a stable sort: the files list the larger places first
}

const fontOf = (style, family) => `${style.italic ? 'italic ' : ''}600 ${style.size}px ${family}`;

function setType(ctx, style, family) {
  ctx.font = fontOf(style, family);
  ctx.letterSpacing = `${style.spacing ?? 0}px`;
}

/**
 * The names for a view and a little past its edges, none over another.
 * @param {CanvasRenderingContext2D} ctx to measure with
 * @param {object[]} files from streetMap.shown
 * @param {string} family the typeface
 * @returns {object[]} labels, in metres: {text, name, style, x, y, angle, width, height}
 */
export function chooseLabels(ctx, files, view, width, height, family) {
  const [w, h] = [width * (1 + 2 * OVERSCAN), height * (1 + 2 * OVERSCAN)];
  const grid = createGrid(w, h);
  const used = new Map(); // name -> where it is already written
  const widths = new Map();
  const chosen = [];
  ctx.save();
  for (const found of candidates(files, view, viewBounds(view, width, height, OVERSCAN))) {
    const { style, text, name } = found;
    const x = w / 2 + (found.x - view.x) * view.scale;
    const y = h / 2 - (found.y - view.y) * view.scale;
    if ((used.get(name) ?? []).some((p) => Math.hypot(p.x - x, p.y - y) < REPEAT_PX)) continue;
    const key = `${style.rank} ${text}`;
    if (!widths.has(key)) {
      setType(ctx, style, family);
      widths.set(key, ctx.measureText(text).width + (style.plate ? 2 * PLATE_PAD_PX : 0));
    }
    const label = { ...found, width: widths.get(key), height: style.size + 5, angle: style.plate ? 0 : found.angle };
    if (!style.plate && label.width > found.room * view.scale) continue;
    const discs = textDiscs(x, y, label.width, label.height, label.angle);
    if (!isFree(grid, discs)) continue;
    for (const disc of discs) markDisc(grid, disc.x, disc.y, disc.r + 2);
    used.set(name, [...(used.get(name) ?? []), { x, y }]);
    chosen.push(label);
  }
  ctx.restore();
  return chosen;
}

/** A route number on its plate, at the origin. */
function drawPlate(ctx, { text, style, width, height }) {
  ctx.beginPath();
  ctx.roundRect(-width / 2, -height / 2, width, height, 3);
  ctx.fillStyle = style.plate;
  ctx.fill();
  ctx.lineWidth = 1;
  ctx.strokeStyle = COLOURS.casing;
  ctx.stroke();
  ctx.fillStyle = style.colour;
  ctx.fillText(text, 0, 0.5);
}

/**
 * Set the chosen names on the screen, but for those something is in the way of, and mark them in the grid.
 * @param {object[]} labels from chooseLabels
 * @param {object} blocked the grid of the lines, stations and station names (ui/mapGrid.js)
 * @param {Set<string>} stations the station names on screen: a town with the same name as its station is left to it
 * @param {Map<string, number[] | null>} shifts which way each name stepped aside last frame, or null if it was hidden; updated here
 * @param {object} [lines] the grid of the lines alone: a name may not step across one from its own place, or it would
 *   stand for the wrong side of it, as ALAMEDA did in the Oakland hills. One whose own place is under a line
 *   may step off that line, but not across another.
 */
export function drawLabels(ctx, labels, view, width, height, family, blocked, stations, shifts, lines = null) {
  ctx.save();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  for (const label of labels) {
    if (stations.has(label.name)) continue;
    let x = width / 2 + (label.x - view.x) * view.scale;
    let y = height / 2 - (label.y - view.y) * view.scale;
    if (x < -label.width || y < -label.width || x > width + label.width || y > height + label.width) continue;
    const discsAt = ([right, down], spare = 0) => textDiscs(x + right * label.width, y + down * label.height, label.width + 2 * spare, label.height + 2 * spare, label.angle);
    // Where it was last frame, else the nearest free place. One that was hidden needs a little room to
    // spare, or it would blink as the map zooms.
    const key = `${label.name} ${label.x} ${label.y}`;
    const was = shifts.get(key);
    const spare = was === undefined ? 0 : SPARE_PX;
    const reachable = ([right, down]) => !lines || !crosses(lines, [x, y], [x + right * label.width, y + down * label.height]);
    const isOpen = (shift, room) => reachable(shift) && isFree(blocked, discsAt(shift, room));
    const step = was && isOpen(was, 0) ? was : (label.style.steps ?? OWN_PLACE).find((shift) => isOpen(shift, spare));
    shifts.set(key, step ?? null);
    if (!step) continue;
    for (const disc of discsAt(step)) markDisc(blocked, disc.x, disc.y, disc.r + 2);
    [x, y] = [x + step[0] * label.width, y + step[1] * label.height];
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(-label.angle);
    setType(ctx, label.style, family);
    if (label.style.plate) drawPlate(ctx, label);
    else {
      ctx.lineWidth = HALO_PX;
      ctx.strokeStyle = label.style.italic ? COLOURS.water : COLOURS.land;
      ctx.strokeText(label.text, 0, 0);
      ctx.fillStyle = label.style.colour;
      ctx.fillText(label.text, 0, 0);
    }
    ctx.restore();
  }
  ctx.restore();
}
