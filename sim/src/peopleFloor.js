// Where passengers can walk, and their way from one place to another. The floor of every platform is
// a grid of 20 cm cells, each free or not, read from the finished station models by
// pipeline/people_floors.py (assets/people/floors.json). So people go round whatever really stands
// there. No three.js or DOM here, so node tests it (test-models/peopleFloor.test.js).
//
// A walk is found in two steps. Starting from the goal, every free cell gets its walking distance to
// it, ring by ring, like water spreading over the floor. Then the walker goes from cell to cell,
// always downhill, and the corners of that path are cut wherever the straight line is free.
// s and l are metres, as everywhere in the passengers' code (peoplePlacement.js).

const STRAIGHT = 5; // cost of a step to the next cell,
const DIAGONAL = 7; // and to the one across the corner: 7/5 is close to the square root of 2
const STRIP_TIMES = 3; // a step on the yellow strip costs this much more, so people stay behind it where there is room
const MOST = DIAGONAL * STRIP_TIMES + 1; // more than any one step costs
const FAR = 2 ** 30; // a cell no walk has reached
const LOOK_M = 1.5; // someone standing where nobody can (a seat, a place in a queue) starts from a free cell this near

/**
 * A station's floor in the frame of the route being driven (peoplePlacement.js inRouteFrame).
 * @param {{s0: number, l0: number, ns: number, nl: number, runs: number[], solid: number[], roof?: number[]}} map its entry in floors.json
 * @param {number} cell metres
 * @param {object} platform edge, strip, centre and kind
 * @param {number} refCentre the station's s_center in the Red north frame
 * @param {number} routeCentre its s_center on the route
 * @param {1 | -1} sign -1 when the route runs back
 */
export function floorInRouteFrame({ s0, l0, ns, nl, runs, solid, roof }, cell, platform, refCentre, routeCentre, sign) {
  const island = platform.kind !== 'side';
  const mirror = sign < 0 && island;
  const unpack = (lengths) => {
    const cells = new Uint8Array(ns * nl);
    let at = 0;
    lengths.forEach((length, k) => {
      for (let i = at; k % 2 && i < at + length; i++) {
        const [r, c] = [Math.floor(i / ns), i % ns];
        cells[(mirror ? nl - 1 - r : r) * ns + (sign < 0 ? ns - 1 - c : c)] = 1;
      }
      at += length;
    });
    return cells;
  };
  return {
    cell, ns, nl,
    free: unpack(runs),
    solid: unpack(solid),
    roof: roof ? unpack(roof) : null, // a map made before roofs were read has none: nobody is taken to be in the sun
    s0: routeCentre + (sign < 0 ? -(s0 + ns * cell - refCentre) : s0 - refCentre),
    l0: mirror ? 2 * platform.centre - l0 - nl * cell : l0,
    strip: [platform.strip, island ? 2 * platform.centre - platform.strip : Infinity],
  };
}

const column = (floor, s) => Math.floor((s - floor.s0) / floor.cell);
const row = (floor, l) => Math.floor((l - floor.l0) / floor.cell);
const middle = (floor, k) => ({ s: floor.s0 + ((k % floor.ns) + 0.5) * floor.cell, l: floor.l0 + (Math.floor(k / floor.ns) + 0.5) * floor.cell });
const onStrip = (floor, l) => l < floor.strip[0] || l > floor.strip[1];

const marked = (floor, cells, s, l) => {
  const i = column(floor, s), j = row(floor, l);
  return i >= 0 && j >= 0 && i < floor.ns && j < floor.nl && cells[j * floor.ns + i] === 1;
};
/** Whether somebody can be at (s, l): floor under them and nothing in their way. */
export const isFree = (floor, s, l) => marked(floor, floor.free, s, l);
/** Whether something stands at (s, l) itself, between a walker's knees and head. */
export const isSolid = (floor, s, l) => marked(floor, floor.solid, s, l);

/** Whether (s, l) is under open sky. Off the map (down a stair) nobody is, nor anywhere without a roof map. */
export function isUnderSky(floor, s, l) {
  const i = column(floor, s), j = row(floor, l);
  return Boolean(floor.roof) && i >= 0 && j >= 0 && i < floor.ns && j < floor.nl && floor.roof[j * floor.ns + i] === 0;
}

/**
 * Whether the straight line from a to b is free, and keeps off the yellow strip unless it starts or ends there.
 * It goes from cell to cell through every one the line touches: a test every few centimetres let lines clip
 * corners, and walkers who followed them were caught there.
 */
export function isLineFree(floor, a, b) {
  const { ns, nl, free, cell } = floor;
  const strip = onStrip(floor, a.l) || onStrip(floor, b.l);
  const ds = b.s - a.s, dl = b.l - a.l;
  const wayS = Math.sign(ds), wayL = Math.sign(dl);
  let i = column(floor, a.s), j = row(floor, a.l);
  const last = column(floor, b.s), lastRow = row(floor, b.l);
  // the share of the line, 0 to 1, at which it crosses into the next column and the next row
  const eachColumn = cell / Math.abs(ds), eachRow = cell / Math.abs(dl);
  let nextColumn = ds ? (floor.s0 + (i + (ds > 0)) * cell - a.s) / ds : Infinity;
  let nextRow = dl ? (floor.l0 + (j + (dl > 0)) * cell - a.l) / dl : Infinity;
  for (let left = Math.abs(last - i) + Math.abs(lastRow - j); ; left--) {
    if (i < 0 || j < 0 || i >= ns || j >= nl || !free[j * ns + i]) return false;
    if (!strip && onStrip(floor, floor.l0 + (j + 0.5) * cell)) return false;
    if (left === 0) return true;
    if (nextColumn < nextRow) {
      i += wayS;
      nextColumn += eachColumn;
    } else {
      j += wayL;
      nextRow += eachRow;
    }
  }
}

/** The free cell nearest to (s, l), or -1 if there is none within LOOK_M. */
function cellNear(floor, { s, l }) {
  const i = column(floor, s), j = row(floor, l);
  const reach = Math.ceil(LOOK_M / floor.cell);
  let best = -1, least = Infinity;
  for (let dj = -reach; dj <= reach; dj++) {
    for (let di = -reach; di <= reach; di++) {
      const far = di * di + dj * dj;
      if (far >= least || i + di < 0 || j + dj < 0 || i + di >= floor.ns || j + dj >= floor.nl) continue;
      const k = (j + dj) * floor.ns + i + di;
      if (floor.free[k]) [best, least] = [k, far];
    }
  }
  return best;
}

/**
 * The walking distance of every cell to a goal (5 for each cell), FAR where there is no way.
 * @param {{s: number, l: number}} to
 * @param {{s: number, l: number}} [from] stop once this place is reached; without it the whole platform is worked out
 * @returns {Int32Array | null} null if nobody can stand at the goal
 */
export function distancesTo(floor, to, from) {
  const { ns, nl, free } = floor;
  const goal = cellNear(floor, to);
  if (goal < 0) return null;
  const start = from ? cellNear(floor, from) : -1;
  const far = new Int32Array(ns * nl).fill(FAR);
  far[goal] = 0;
  // cells wait in lots by their distance; no step costs MOST, so that many lots in a ring are enough
  const lots = Array.from({ length: MOST }, () => []);
  lots[0].push(goal);
  for (let d = 0, waiting = 1; waiting > 0; d++) {
    const lot = lots[d % MOST];
    waiting -= lot.length;
    for (let k = lot.pop(); k !== undefined; k = lot.pop()) {
      if (far[k] !== d) continue; // a shorter way was found since
      if (k === start) return far;
      const i = k % ns, j = (k - i) / ns;
      for (let dj = -1; dj <= 1; dj++) {
        for (let di = -1; di <= 1; di++) {
          if ((!di && !dj) || i + di < 0 || i + di >= ns || j + dj < 0 || j + dj >= nl) continue;
          const next = k + dj * ns + di;
          // across a corner only if both cells beside it are free, or they would brush the wall
          if (!free[next] || (di && dj && !(free[k + di] && free[k + dj * ns]))) continue;
          const cost = (di && dj ? DIAGONAL : STRAIGHT) * (onStrip(floor, floor.l0 + (j + dj + 0.5) * floor.cell) ? STRIP_TIMES : 1);
          if (d + cost >= far[next]) continue;
          far[next] = d + cost;
          lots[(d + cost) % MOST].push(next);
          waiting += 1;
        }
      }
    }
  }
  return far;
}

/** How far it is on foot from a place to the goal of distancesTo, in its units; Infinity if there is no way. */
export function distanceFrom(floor, far, from) {
  const k = far ? cellNear(floor, from) : -1;
  return k < 0 || far[k] === FAR ? Infinity : far[k];
}

/**
 * The corners of the walk from one place to another, the goal last and the start left out; null if there is no way.
 * @param {Int32Array | null} [far] distancesTo(floor, to), if it is at hand
 */
export function walkTo(floor, from, to, far = isLineFree(floor, from, to) ? null : distancesTo(floor, to, from)) {
  if (isLineFree(floor, from, to)) return [{ s: to.s, l: to.l }];
  if (distanceFrom(floor, far, from) === Infinity) return null;
  const { ns } = floor;
  const path = [];
  for (let k = cellNear(floor, from); far[k] > 0; ) {
    path.push(middle(floor, k));
    let best = k;
    for (const dj of [-ns, 0, ns]) {
      for (const di of [-1, 0, 1]) {
        const next = k + dj + di;
        if (di && dj && !(floor.free[k + di] && floor.free[k + dj])) continue;
        if (far[next] < far[best]) best = next;
      }
    }
    k = best;
  }
  if (isFree(floor, to.s, to.l)) path.push({ s: to.s, l: to.l });
  else path.push(middle(floor, cellNear(floor, to))); // as near as anybody can get
  // from each corner straight on to the furthest place of the path in sight
  const corners = [];
  for (let at = from, k = -1; k < path.length - 1; ) {
    let next = k + 1;
    for (let m = path.length - 1; m > next; m--) if (isLineFree(floor, at, path[m])) next = m;
    corners.push(path[next]);
    [at, k] = [path[next], next];
  }
  return corners;
}

/**
 * Where a step from a to b ends: at b if that is free, else along the wall as far as the step goes
 * that way, else at a. Somebody who is already where nobody can be walks on out of it.
 */
export function stepOnFloor(floor, a, b) {
  if (isFree(floor, b.s, b.l) || !isFree(floor, a.s, a.l)) return b;
  if (isFree(floor, b.s, a.l)) return { s: b.s, l: a.l };
  if (isFree(floor, a.s, b.l)) return { s: a.s, l: b.l };
  return a;
}
