// Which parts of the system map's screen are taken (ui/networkMap.js, ui/mapLabels.js): a grid of
// small cells, marked where a line, a station, a button or a name is drawn, so that the next name
// can be kept off them. No DOM, so node tests it (test/streetMap.test.js).
const CELL_PX = 4;

/** An empty grid over a screen of width by height pixels. */
export function createGrid(width, height) {
  const cols = Math.ceil(width / CELL_PX);
  const rows = Math.ceil(height / CELL_PX);
  return { cols, rows, cells: new Uint8Array(cols * rows) };
}

/** Whether a grid is the right size for a screen, so it can be cleared and used again. */
export const gridFits = (grid, width, height) => grid?.cols === Math.ceil(width / CELL_PX) && grid.rows === Math.ceil(height / CELL_PX);

/** Mark every cell a box { x0, y0, x1, y1 } touches. */
export function markBox(grid, { x0, y0, x1, y1 }) {
  const c0 = Math.max(0, Math.floor(x0 / CELL_PX));
  const c1 = Math.min(grid.cols - 1, Math.floor(x1 / CELL_PX));
  const r0 = Math.max(0, Math.floor(y0 / CELL_PX));
  const r1 = Math.min(grid.rows - 1, Math.floor(y1 / CELL_PX));
  if (c1 < c0) return;
  for (let row = r0; row <= r1; row++) grid.cells.fill(1, row * grid.cols + c0, row * grid.cols + c1 + 1);
}

/** Mark the square round a disc: near enough for a line's width or a station's dot. */
export const markDisc = (grid, x, y, r) => markBox(grid, { x0: x - r, y0: y - r, x1: x + r, y1: y + r });

/** Mark a straight stroke from one point to another, `half` pixels to each side. */
export function markStroke(grid, [x0, y0], [x1, y1], half) {
  const [width, height] = [grid.cols * CELL_PX, grid.rows * CELL_PX];
  if (Math.max(x0, x1) < -half || Math.min(x0, x1) > width + half || Math.max(y0, y1) < -half || Math.min(y0, y1) > height + half) return;
  const steps = Math.ceil(Math.hypot(x1 - x0, y1 - y0) / (CELL_PX / 2)) || 1;
  for (let j = 0; j <= steps; j++) markDisc(grid, x0 + ((x1 - x0) * j) / steps, y0 + ((y1 - y0) * j) / steps, half);
}

/**
 * Whether the straight way from one point to another passes over marked cells. A way that starts on marked cells
 * may leave them: only what it meets after that counts.
 */
export function crosses(grid, [x0, y0], [x1, y1]) {
  const steps = Math.ceil(Math.hypot(x1 - x0, y1 - y0) / (CELL_PX / 2));
  const markedAt = (j) => {
    const [x, y] = [x0 + ((x1 - x0) * j) / (steps || 1), y0 + ((y1 - y0) * j) / (steps || 1)];
    return covers(grid, { x0: x, y0: y, x1: x, y1: y });
  };
  let away = !markedAt(0);
  for (let j = 1; j <= steps; j++) {
    const marked = markedAt(j);
    if (marked && away) return true;
    away ||= !marked;
  }
  return false;
}

/** Whether a box { x0, y0, x1, y1 } covers any marked cell. */
export function covers(grid, b) {
  const c0 = Math.max(0, Math.floor(b.x0 / CELL_PX));
  const c1 = Math.min(grid.cols - 1, Math.floor(b.x1 / CELL_PX));
  const r1 = Math.min(grid.rows - 1, Math.floor(b.y1 / CELL_PX));
  for (let row = Math.max(0, Math.floor(b.y0 / CELL_PX)); row <= r1; row++) {
    for (let col = c0; col <= c1; col++) if (grid.cells[row * grid.cols + col]) return true;
  }
  return false;
}
