// The geometry of the map on the Play screen, without the DOM: BART's lines, each one path in the shape
// of BART's own system map, the boxes the names take, the one scale that fits the whole map into its room, and on a
// phone, where it cannot fit, the part of it to show. The layout itself is assets/map/play_schematic.json
// (pipeline/build_play_map.py), in units: one unit is the least distance between two stations. ui/playMap.js draws it.

/** The least a unit is drawn, so every Red Line station is a target a finger can find (44 px, as --touch in base.css). */
export const LEAST_UNIT_PX = 44;
/** A name slanted up from a level run, as play.css turns it. */
export const SLANT = (40 * Math.PI) / 180;

/**
 * Each line in pixels, as one path through its stations (assets/map/play_schematic.json `lines`), so it never breaks
 * where it leaves one stretch of shared track for another. Beside each other the lines keep the spacing BART's
 * map gives them, so it grows with the map.
 * @param {{lines: Record<string, {path: number[][], at: Record<string, number>}>}} map in units
 * @param {{unit: number, x: number, y: number}} view the pixels a unit takes, and where the map's (0, 0) is
 * @returns {{line: string, points: number[][], at: Record<string, number>}[]} at: where on points each station is
 */
export function linesOf(map, view) {
  return Object.entries(map.lines).map(([line, { path, at }]) => ({ line, at, points: path.map(([x, y]) => [view.x + x * view.unit, view.y + y * view.unit]) }));
}

/**
 * Where each station's mark crosses each line that stops there, in pixels and in order across the lines.
 * @param {{stations: Record<string, {marks: number[][]}>}} map
 * @param {{unit: number, x: number, y: number}} view
 * @returns {Record<string, number[][]>}
 */
export function marksOf(map, view) {
  return Object.fromEntries(Object.entries(map.stations).map(([code, { marks }]) => [code, marks.map(([x, y]) => [view.x + x * view.unit, view.y + y * view.unit])]));
}

/**
 * The end of a station's marks its name stands by: the outermost mark on that side. On a slanted run the name so lines
 * up with the end of the marks, as on BART's map, and clears the lines running on below it (pipeline/build_play_map.py
 * anchor).
 * @param {string} side as nameBox
 * @param {number[][]} marks from marksOf
 * @returns {number[]}
 */
export function anchorOf(side, marks) {
  const key = { left: ([x]) => -x, right: ([x]) => x, above: ([, y]) => -y, up: ([, y]) => -y, below: ([, y]) => y, 'above-left': ([x, y]) => -x - y, 'below-right': ([x, y]) => x + y }[side];
  return marks.reduce((best, m) => (key(m) > key(best) ? m : best));
}

/**
 * Where a station's name stands, beside its mark and clear of the bands through it.
 * @param {string} side left, right, above-left, below-right, or up (slanted up from a level run, its box taken as the
 *   slant's bounds)
 * @param {number[]} at the end of its marks (anchorOf), in pixels
 * @param {{w: number, h: number}} size the name's, level
 * @param {number} clear from there to the name
 * @returns {{x0: number, y0: number, x1: number, y1: number}}
 */
export function nameBox(side, [x, y], { w, h }, clear) {
  if (side === 'right') return { x0: x + clear, y0: y - h / 2, x1: x + clear + w, y1: y + h / 2 };
  if (side === 'left') return { x0: x - clear - w, y0: y - h / 2, x1: x - clear, y1: y + h / 2 };
  if (side === 'above-left') return { x0: x - clear - w, y0: y - clear - h, x1: x - clear, y1: y - clear };
  if (side === 'below-right') return { x0: x + clear, y0: y + clear, x1: x + clear + w, y1: y + clear + h };
  if (side === 'above') return { x0: x - w / 2, y0: y - clear - h, x1: x + w / 2, y1: y - clear }; // level, centred
  if (side === 'below') return { x0: x - w / 2, y0: y + clear, x1: x + w / 2, y1: y + clear + h };
  const [cos, sin] = [Math.cos(SLANT), Math.sin(SLANT)]; // 'up'
  return { x0: x, y0: y - clear - w * sin - h * cos, x1: x + w * cos + h * sin, y1: y - clear };
}

/**
 * A name's outline: its box, or for a slanted name the turned rectangle its box bounds (turned about its foot's left
 * corner, as play.css turns it).
 * @param {string} side as nameBox
 * @param {{x0: number, y0: number, x1: number, y1: number}} box from nameBox
 * @param {{w: number, h: number}} size the name's, level
 * @returns {number[][]} four corners in order round
 */
export function nameCorners(side, box, { w, h }) {
  if (side !== 'up') return [[box.x0, box.y0], [box.x1, box.y0], [box.x1, box.y1], [box.x0, box.y1]];
  const [cos, sin] = [Math.cos(SLANT), Math.sin(SLANT)];
  const [x, y] = [box.x0 + h * sin, box.y1];
  return [[x, y], [x + w * cos, y - w * sin], [x + w * cos - h * sin, y - w * sin - h * cos], [x - h * sin, y - h * cos]];
}

/** Two outlines from nameCorners cover each other by more than slack pixels (the separating axis test for rectangles). */
export function cornersMeet(a, b, slack = 2) {
  for (const outline of [a, b]) {
    for (let k = 0; k < 2; k++) { // a rectangle has two directions of side
      const [[x1, y1], [x2, y2]] = [outline[k], outline[k + 1]];
      const length = Math.hypot(x2 - x1, y2 - y1);
      const along = (points) => points.map(([x, y]) => ((y2 - y1) * x - (x2 - x1) * y) / length);
      const [pa, pb] = [along(a), along(b)];
      if (Math.max(...pa) - slack <= Math.min(...pb) || Math.max(...pb) - slack <= Math.min(...pa)) return false;
    }
  }
  return true;
}

/**
 * The view that fits everything into a room as large as it can be. Each thing is a point in units with the pixels it
 * takes round it (a name beside its station), so its pixels do not grow with the map.
 * @param {{x: number, y: number, left: number, right: number, up: number, down: number}[]} things
 * @param {{x0: number, y0: number, x1: number, y1: number}} room
 * @param {number} most the largest unit wanted
 * @returns {{unit: number, x: number, y: number}} the unit, and where the map's (0, 0) goes so it is in the middle
 */
export function fitView(things, room, most) {
  const extent = (unit) => ({
    x0: Math.min(...things.map((t) => t.x * unit - t.left)),
    x1: Math.max(...things.map((t) => t.x * unit + t.right)),
    y0: Math.min(...things.map((t) => t.y * unit - t.up)),
    y1: Math.max(...things.map((t) => t.y * unit + t.down)),
  });
  const fits = (unit) => {
    const e = extent(unit);
    return e.x1 - e.x0 <= room.x1 - room.x0 && e.y1 - e.y0 <= room.y1 - room.y0;
  };
  let [low, high] = [1, most];
  if (fits(high)) low = high;
  for (let k = 0; k < 40 && high - low > 0.05; k++) {
    const middle = (low + high) / 2;
    [low, high] = fits(middle) ? [middle, high] : [low, middle];
  }
  const e = extent(low);
  return { unit: low, x: (room.x0 + room.x1 - e.x0 - e.x1) / 2, y: (room.y0 + room.y1 - e.y0 - e.y1) / 2 };
}

/** A value kept between two limits, or halfway between them where they have crossed. */
export const keepIn = (value, low, high) => (low > high ? (low + high) / 2 : Math.max(low, Math.min(high, value)));

/** How far past the room a mark still shows, between the room and the panel, in CSS pixels. */
const PAST_ROOM_PX = 14;

/**
 * Where a map too large for its room is placed: the station wanted in the middle, then moved sideways as far as needs
 * be so that as many names as can be are wholly in the room (a name half off the edge reads wrong), with the station
 * still in view and the map never further in than its own edge. A station in sight counts like a whole name, so no
 * station goes behind the panel for the sake of a name.
 * @param {{x: number, y: number}} wanted the station, in pixels from the map's (0, 0)
 * @param {{x0: number, y0: number, x1: number, y1: number}[]} boxes the names, in the same pixels
 * @param {number[][][]} marks the stations' marks, each a list of [x, y], in the same pixels
 * @param {{x0: number, y0: number, x1: number, y1: number}} room
 * @param {{x0: number, y0: number, x1: number, y1: number}} all the whole map's extent, in the same pixels
 * @returns {{x: number, y: number}} where the map's (0, 0) goes on the screen
 */
export function frameView(wanted, boxes, marks, room, all) {
  const y = keepIn((room.y0 + room.y1) / 2 - wanted.y, room.y1 - all.y1, room.y0 - all.y0);
  const [lowest, highest] = [room.x1 - all.x1, room.x0 - all.x0];
  const centred = keepIn((room.x0 + room.x1) / 2 - wanted.x, lowest, highest);
  const whole = (x) => boxes.filter((b) => b.x0 + x >= room.x0 && b.x1 + x <= room.x1 && b.y0 + y >= room.y0 && b.y1 + y <= room.y1).length;
  const inSight = (x) => marks.filter((points) => points.some(([px, py]) => px + x >= room.x0 - PAST_ROOM_PX && px + x <= room.x1 + PAST_ROOM_PX && py + y >= room.y0 && py + y <= room.y1)).length;
  const worth = (x) => whole(x) + inSight(x);
  const seen = (x) => wanted.x + x > room.x0 + 8 && wanted.x + x < room.x1 - 8;
  let best = { x: centred, count: worth(centred) };
  for (let shift = 4; shift <= (room.x1 - room.x0) / 2; shift += 4) {
    // held at the edge of the map: a step over it missed the one place where the outermost name is whole
    for (const x of [Math.max(centred - shift, Math.min(lowest, centred)), Math.min(centred + shift, Math.max(highest, centred))]) {
      if (!seen(x)) continue;
      const count = worth(x);
      if (count > best.count) best = { x, count };
    }
  }
  return { x: best.x, y };
}

/**
 * The station a point on the screen means: the one whose mark or name is nearest, within reach.
 * @param {{code: string, x: number, y: number, box: {x0: number, y0: number, x1: number, y1: number}}[]} places
 * @returns {string | null} its code
 */
export function nearestStation(places, x, y, reach) {
  const distance = ({ box, ...mark }) =>
    Math.min(Math.hypot(mark.x - x, mark.y - y), Math.hypot(Math.max(box.x0 - x, 0, x - box.x1), Math.max(box.y0 - y, 0, y - box.y1)));
  const near = places.map((place) => ({ code: place.code, away: distance(place) })).sort((a, b) => a.away - b.away)[0];
  return near && near.away <= reach ? near.code : null;
}
