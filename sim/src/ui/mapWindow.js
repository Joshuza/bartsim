// Which stretch of the line the route map shows (ui/minimap.js), with no DOM, so node tests it.
//
// The canvas is narrower than the line with its names is in places: from San Francisco to Oakland the names stand on
// both sides of the tube. The map used to show what fell inside the canvas, so a name could stand alone with its dots
// past the edge, or dots without their name. Now it shows a run of stations round the train that fits with every
// name whole. The bands fade out past the last station at either end, where the line goes on.
import { STEP_PX, strokeSamples } from './lineDiagram.js';

export const TAIL_PX = 22; // the bands go on this far past the last dot shown, fading out
const ARROW_REACH_PX = 14; // the train's arrow reaches this far along the line

/**
 * @param {object} layout from diagramLayout
 * @param {{name: {x0: number, x1: number} | null}[]} labels from placeLabels
 * @returns {(view: {trainU: number, nextU: number, y0: number, y1: number, room: number}) => {first: number, last: number, from: number, to: number, right: number, fits: boolean}}
 *   for the train at trainU and the next stop at nextU, the stations first to last to show between the heights y0 and y1
 *   (diagram pixels) in a width of `room`, the line's stretch to draw, and where all that ends on the right
 */
export function createMapWindow(layout, labels) {
  const strokes = strokeSamples(layout);
  const rows = layout.stops.map((stop, i) => {
    return { u: stop.u, y: layout.pointAt(stop.u).y, name: labels[i].name };
  });
  const lastRow = rows.length - 1;

  /** The stretch of line drawn with the stations i to j. It ends at the line's own ends, or a little past the last dots. */
  function stretch(i, j, trainU) {
    return {
      from: i === 0 ? layout.start : Math.min(rows[i].u, trainU - ARROW_REACH_PX) - TAIL_PX,
      to: j === lastRow ? layout.end : Math.max(rows[j].u, trainU + ARROW_REACH_PX) + TAIL_PX,
    };
  }

  /** How far left and right that stretch reaches between two heights, with its names. */
  function sides(i, j, { trainU, y0, y1 }) {
    const { from, to } = stretch(i, j, trainU);
    let left = Infinity;
    let right = -Infinity;
    for (const { x, y, r, u } of strokes) {
      if (u < from || u > to || y < y0 || y > y1) continue;
      left = Math.min(left, x - r);
      right = Math.max(right, x + r);
    }
    for (let k = i; k <= j; k++) {
      const { name } = rows[k];
      if (!name) continue;
      left = Math.min(left, name.x0);
      right = Math.max(right, name.x1);
    }
    return { left, right };
  }

  return (view) => {
    const { trainU, nextU, y0, y1, room } = view;
    const inView = (i) => i >= 0 && i <= lastRow && rows[i].y > y0 && rows[i].y < y1;
    const weight = (i) => (rows[i].u >= trainU ? 2 : 1) / (1 + Math.abs(rows[i].u - trainU) / STEP_PX);
    // The next stop always shows. The rest join one by one, those near the train and ahead of it first, while they fit.
    const nextAt = rows.findIndex(({ u }) => u === nextU);
    const nearest = rows.reduce((best, { u }, i) => (Math.abs(u - trainU) < Math.abs(rows[best].u - trainU) ? i : best), 0);
    let first = inView(nextAt) ? nextAt : nearest;
    let last = first;
    let { left, right } = sides(first, last, view);
    const open = { back: true, on: true };
    for (;;) {
      open.back = open.back && inView(first - 1);
      open.on = open.on && inView(last + 1);
      if (!open.back && !open.on) break;
      const on = open.on && (!open.back || weight(last + 1) >= weight(first - 1));
      const [i, j] = on ? [first, last + 1] : [first - 1, last];
      const wider = sides(i, j, view);
      if (wider.right - wider.left > room) {
        open[on ? 'on' : 'back'] = false;
        continue;
      }
      [first, last] = [i, j];
      ({ left, right } = wider);
    }
    const fits = right - left <= room;
    // A very narrow canvas may not hold the next stop and the train: then the stop's name stays whole.
    const { name } = rows[first];
    if (!fits && name) right = Math.max(name.x1, Math.min(right, name.x0 + room));
    return { first, last, ...stretch(first, last, trainU), right, fits };
  };
}
