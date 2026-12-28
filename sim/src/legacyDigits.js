// The heavy square digits of the legacy cars' numbers, drawn after photos of cars 1208 and 1212 (docs/car-coverage.md).
// Used twice, so that both look the same: here for the number each car gets in the game, and by
// blender/legacy_paint.py, which reads DIGITS below for the number painted on the model.
// Each digit is a list of outlines on a grid 100 high, filled even-odd (the later outlines are its holes). A point is
// [x, y] or [x, y, r]: r is how far from the corner its rounding starts.
export const DIGITS = {
  "0": [[[0, 0, 22], [100, 0, 22], [100, 100, 22], [0, 100, 22]], [[40, 12], [60, 12], [60, 88], [40, 88]]],
  "1": [[[24, 0], [66, 0], [66, 100], [34, 100], [26, 86, 12], [0, 84], [0, 72], [24, 72]]],
  "2": [[[0, 0], [100, 0], [100, 34], [70, 34], [70, 13], [42, 13], [42, 23, 6], [100, 54, 16], [100, 100, 22], [0, 100, 22], [0, 66], [40, 66], [40, 88], [60, 88], [60, 62, 8], [0, 28, 14]]],
  "3": [[[0, 0, 22], [100, 0, 22], [100, 46, 12], [90, 51], [100, 57, 12], [100, 100, 22], [0, 100, 22], [0, 66], [40, 66], [40, 88], [60, 88], [60, 57], [36, 57], [36, 46], [60, 46], [60, 12], [40, 12], [40, 34], [0, 34]]],
  "4": [[[50, 0], [90, 0], [90, 20], [100, 20], [100, 33], [90, 33], [90, 100], [46, 100], [0, 36], [0, 20], [50, 20]], [[50, 33], [50, 76], [23, 33]]],
  "5": [[[0, 0, 22], [100, 0, 22], [100, 66, 20], [40, 66], [40, 84], [94, 84], [94, 100], [2, 100], [2, 49], [40, 49], [40, 54], [60, 54], [60, 12], [40, 12], [40, 34], [0, 34]]],
  "6": [[[0, 0, 22], [100, 0, 22], [100, 62, 20], [40, 62], [40, 88], [60, 88], [60, 72], [100, 72], [100, 100, 22], [0, 100, 22]], [[40, 12], [60, 12], [60, 50], [40, 50]]],
  "7": [[[16, 0], [58, 0], [58, 14, 6], [100, 68, 10], [100, 100], [0, 100], [0, 67], [28, 67], [28, 85], [60, 85], [60, 70, 6], [16, 16, 6]]],
  "8": [[[0, 0, 22], [100, 0, 22], [100, 46, 12], [92, 51], [100, 57, 12], [100, 100, 22], [0, 100, 22], [0, 57, 12], [8, 51], [0, 46, 12]], [[40, 12], [60, 12], [60, 45], [40, 45]], [[40, 57], [60, 57], [60, 88], [40, 88]]],
  "9": [[[100, 100, 22], [0, 100, 22], [0, 38, 20], [60, 38], [60, 12], [40, 12], [40, 28], [0, 28], [0, 0, 22], [100, 0, 22]], [[60, 88], [40, 88], [40, 50], [60, 50]]]
};
const GAP = 26; // between two digits, on the same grid

const widthOf = (digit) => Math.max(...DIGITS[digit][0].map(([x]) => x));

/** How far a corner's rounding reaches along its edges: r, but never more than 0.45 of either edge. */
const reach = ([bx, by, r = 0], [ax, ay], [cx, cy]) => Math.min(r, 0.45 * Math.hypot(ax - bx, ay - by), 0.45 * Math.hypot(cx - bx, cy - by));

/** The point t from corner b on the way to p. */
function toward([bx, by], [px, py], t) {
  const d = Math.hypot(px - bx, py - by);
  return [bx + ((px - bx) * t) / d, by + ((py - by) * t) / d];
}

/** Fill a car number on a canvas in its fillStyle: x is its left edge, base its foot, stretched to width by height. */
export function fillNumber(g, text, x, base, width, height) {
  const digits = [...String(text)];
  const natural = digits.reduce((sum, d) => sum + widthOf(d) + GAP, -GAP);
  g.save();
  g.translate(x, base);
  g.scale(width / natural, -height / 100);
  for (const digit of digits) {
    g.beginPath();
    for (const outline of DIGITS[digit]) {
      outline.forEach((b, i) => {
        const a = outline.at(i - 1), c = outline[(i + 1) % outline.length];
        const t = reach(b, a, c);
        const from = toward(b, a, t);
        if (i) g.lineTo(...from); else g.moveTo(...from);
        g.quadraticCurveTo(b[0], b[1], ...toward(b, c, t));
      });
      g.closePath();
    }
    g.fill('evenodd');
    g.translate(widthOf(digit) + GAP, 0);
  }
  g.restore();
}
