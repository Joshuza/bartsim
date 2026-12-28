// Where each station's small name stands on the map of the screens by the doors: BART's screen names every
// station in small type beside its dot. Without the DOM, so the tests can
// run it: trainSigns.js drawMap measures the words and draws them.

const GAPS_PX = [3, 7, 11]; // from the dot to the name: close first, then a little further where that is taken
const STEPS = [0, -0.35, 0.35, -0.7, 0.7, -1.05, 1.05, -1.4, 1.4, -2.1, 2.1, -2.8, 2.8, -3.5, 3.5]; // up and down by these shares of the type's height

/** How far a dot is from a name's box. */
const awayFrom = (box, { x, y }) => Math.hypot(Math.max(box.x0 - x, 0, x - box.x1), Math.max(box.y0 - y, 0, y - box.y1));
export const meet = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

/**
 * Each station's name beside its dot, on the right or the left, a little up or down where that is taken, else over or
 * under it: nearer to its own dot than to any other, clear of the names placed before it and of the boxes already taken,
 * and inside the room. A name with no room is left out.
 * @param {{id: string, text: string, x: number, y: number}[]} stations in pixels, in the order they are named
 * @param {(text: string) => number} widthOf the name's width in pixels
 * @param {number} height the type's
 * @param {{w: number, h: number}} room
 * @param {{x0: number, y0: number, x1: number, y1: number}[]} [taken] boxes other words have, the large names
 * @param {{id: string, x: number, y: number}[]} [dots] every dot on the map, also of stations named in large type
 * @returns {{id: string, text: string, x0: number, y0: number, x1: number, y1: number}[]}
 */
export function placeNames(stations, widthOf, height, room, taken = [], dots = stations) {
  const first = placeInOrder(stations, dots, widthOf, height, room, taken);
  const left = stations.filter((st) => !first.some((n) => n.id === st.id));
  if (!left.length) return first;
  // a name squeezed out by one placed before it (an end of the screen, a crowded branch) gets first pick, once
  const again = placeInOrder([...left, ...stations.filter((st) => !left.includes(st))], dots, widthOf, height, room, taken);
  return again.length > first.length ? again : first;
}

function placeInOrder(order, dots, widthOf, height, room, taken) {
  const placed = [];
  const used = [...taken];
  for (const { id, text, x, y } of order) {
    const w = widthOf(text);
    const spots = [];
    for (const gap of GAPS_PX) for (const step of STEPS) for (const side of [1, -1]) {
      const x0 = side > 0 ? x + gap : x - gap - w;
      const y0 = y - height / 2 + step * height;
      spots.push({ x0, y0, x1: x0 + w, y1: y0 + height });
    }
    for (const side of [-1, 1]) spots.push({ x0: x - w / 2, y0: side < 0 ? y - 2 - height : y + 2, x1: x + w / 2, y1: side < 0 ? y - 2 : y + 2 + height });
    const isItsOwn = (box) => dots.every((dot) => dot.id === id || awayFrom(box, dot) > awayFrom(box, { x, y })); // else it reads as the other station's
    const spot = spots.find((box) => box.x0 >= 0 && box.x1 <= room.w && box.y0 >= 0 && box.y1 <= room.h && !used.some((u) => meet(u, box)) && isItsOwn(box));
    if (!spot) continue;
    placed.push({ id, text, ...spot });
    used.push(spot);
  }
  return placed;
}
