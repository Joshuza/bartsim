// The route map's type, for tests in node, which has no canvas to measure with (minimapOverlap, minimapNames).
// Advance widths of the map's type, bold Open Sans Condensed, as a share of the type size,
// measured with canvas measureText in Chromium. Summing them gives each station
// name's measured width to within 0.1%.
const ADVANCE = {
  0: 0.521, 1: 0.521, 2: 0.521, 3: 0.521, 4: 0.521, 5: 0.521, 6: 0.521, 7: 0.521, 8: 0.521, 9: 0.521,
  ' ': 0.219, '.': 0.27, '/': 0.408, A: 0.608, B: 0.599, C: 0.56, D: 0.65, E: 0.493, F: 0.481, G: 0.649, H: 0.672,
  I: 0.298, J: 0.298, L: 0.485, M: 0.857, N: 0.718, O: 0.694, P: 0.559, R: 0.586, S: 0.494, U: 0.659, V: 0.582,
  W: 0.871, a: 0.534, b: 0.566, c: 0.457, d: 0.566, e: 0.524, f: 0.343, g: 0.511, h: 0.579, i: 0.275, k: 0.547,
  l: 0.274, m: 0.865, n: 0.579, o: 0.553, p: 0.566, r: 0.401, s: 0.436, t: 0.375, u: 0.579, v: 0.506, w: 0.771,
  y: 0.506, z: 0.424,
};

/** A text's width in pixels at a type size. */
export const typeWidth = (text, size) => [...text].reduce((sum, c) => sum + (ADVANCE[c] ?? 0.9) * size, 0);

// The same for the screens by the car doors (trainSigns.js): Open Sans at its full width, medium and bold, read from the
// font file src/ui/fonts/open-sans-latin.woff2.
const SCREEN_ADVANCE = {
  500: {
    ' ': 0.26, '&': 0.734, "'": 0.231, '-': 0.322, '.': 0.269, '/': 0.378, 0: 0.572, 1: 0.572, 2: 0.572, 3: 0.572, 4: 0.572,
    5: 0.572, 6: 0.572, 7: 0.572, 8: 0.572, 9: 0.572, A: 0.647, B: 0.652, C: 0.632, D: 0.729, E: 0.557, F: 0.524, G: 0.727,
    H: 0.744, I: 0.292, J: 0.284, K: 0.625, L: 0.533, M: 0.91, N: 0.768, O: 0.782, P: 0.608, Q: 0.782, R: 0.628, S: 0.549,
    T: 0.558, U: 0.736, V: 0.61, W: 0.934, X: 0.6, Y: 0.575, Z: 0.574, a: 0.568, b: 0.617, c: 0.488, d: 0.617, e: 0.569,
    f: 0.349, g: 0.548, h: 0.625, i: 0.266, j: 0.266, k: 0.549, l: 0.266, m: 0.94, n: 0.625, o: 0.606, p: 0.617, q: 0.617,
    r: 0.42, s: 0.482, t: 0.376, u: 0.625, v: 0.517, w: 0.795, x: 0.537, y: 0.518, z: 0.474,
  },
  700: {
    ' ': 0.26, '&': 0.75, "'": 0.266, '-': 0.322, '.': 0.285, '/': 0.413, 0: 0.572, 1: 0.572, 2: 0.572, 3: 0.572, 4: 0.572,
    5: 0.572, 6: 0.572, 7: 0.572, 8: 0.572, 9: 0.572, A: 0.69, B: 0.672, C: 0.637, D: 0.74, E: 0.56, F: 0.549, G: 0.724,
    H: 0.765, I: 0.331, J: 0.331, K: 0.664, L: 0.565, M: 0.943, N: 0.813, O: 0.796, P: 0.628, Q: 0.796, R: 0.66, S: 0.551,
    T: 0.579, U: 0.756, V: 0.65, W: 0.967, X: 0.667, Y: 0.624, Z: 0.579, a: 0.604, b: 0.633, c: 0.514, d: 0.633, e: 0.591,
    f: 0.387, g: 0.565, h: 0.657, i: 0.305, j: 0.305, k: 0.62, l: 0.305, m: 0.982, n: 0.657, o: 0.619, p: 0.633, q: 0.633,
    r: 0.454, s: 0.497, t: 0.434, u: 0.657, v: 0.569, w: 0.856, x: 0.578, y: 0.569, z: 0.488,
  },
};

/** The width in pixels of a name on those screens: small names are medium, the larger ones bold. */
export const screenWidth = (text, size) => [...text].reduce((sum, c) => sum + (SCREEN_ADVANCE[size < 9 ? 500 : 700][c] ?? 0.9) * size, 0);
