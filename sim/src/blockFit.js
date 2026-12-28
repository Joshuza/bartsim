// Fits 4 x 4 blocks of a picture to a line of colours, the part every block format the sim packs to shares
// Each pixel of a block becomes a mix of two end colours, at one of a few weights; the format says which
// weights, how its decoder mixes, what end colours it can store and how the block's bits are laid out:
//   ASTC 4x4 (astc.js), for Apple's chips and most phones;
//   BC7 mode 6 (bc7.js), for Windows PCs, whose GPUs in Chrome read BC7 and not ASTC.
// Baked light changes slowly within a 4 x 4 block (12 cm in a station), so one line fits it almost exactly; a block
// that a poster's edge cuts in three colours does not, and packPicture counts those pixels and refuses the picture.
// Plain arithmetic, so node tests it (test/astc.test.js, test/bc7.test.js).

/**
 * @typedef {object} BlockFormat
 * @property {number[]} weights the weight steps as the decoder reads them, 0 to 64, symmetric (64 - w[s] = w[last - s])
 * @property {(a: number, b: number, w: number) => number} mix the colour the decoder gives for 8-bit ends a and b at weight w
 * @property {(ends: Int32Array) => void} snap moves ends (r0 g0 b0 r1 g1 b1) to the nearest the format can store
 * @property {(out: Uint8Array, offset: number, ends: Int32Array, chosen: Uint8Array) => void} write the 16-byte block
 */

/** Put the low `count` bits of value into the block from bit `at`, lowest bit first. */
export function put(out, offset, at, value, count) {
  for (let k = 0; k < count; k++) if ((value >> k) & 1) out[offset + ((at + k) >> 3)] |= 1 << ((at + k) & 7);
}

/**
 * One 2 x 2 box step down, as a GPU makes a mipmap: each pixel the mean of the up to four under it. The mean is of the
 * stored numbers; a GPU averages an sRGB picture in linear light, so far levels of a strong light against a dark wall come
 * out a little darker here. Baked light changes slowly enough that this does not show.
 * @param {Uint8Array | Uint8ClampedArray} rgba
 * @returns {{data: Uint8Array, width: number, height: number}}
 */
export function halveBox(rgba, width, height) {
  const w = Math.max(1, width >> 1);
  const h = Math.max(1, height >> 1);
  const out = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const y0 = Math.min(2 * y, height - 1);
    const y1 = Math.min(2 * y + 1, height - 1);
    for (let x = 0; x < w; x++) {
      const x0 = Math.min(2 * x, width - 1);
      const x1 = Math.min(2 * x + 1, width - 1);
      const a = (y0 * width + x0) * 4;
      const b = (y0 * width + x1) * 4;
      const c = (y1 * width + x0) * 4;
      const d = (y1 * width + x1) * 4;
      const o = (y * w + x) * 4;
      for (let k = 0; k < 4; k++) out[o + k] = (rgba[a + k] + rgba[b + k] + rgba[c + k] + rgba[d + k] + 2) >> 2;
    }
  }
  return { data: out, width: w, height: h };
}

// Reused for every block: this runs a million times for a station's lightmaps.
const block = new Int32Array(48); // 16 pixels, r g b
const chosen = new Uint8Array(16);
const ends = new Int32Array(6); // r0 g0 b0 r1 g1 b1
const endsBefore = new Int32Array(6);
const palette = new Int32Array(16 * 3); // the colours a block's weights can give, up to 16

/**
 * The nearest weight step to each pixel, for ends[], into chosen[]; returns the squared error.
 * The palette's colours lie on a line, so the nearest is next to where the pixel falls along it: three are tried.
 */
function pickWeights({ weights, mix }) {
  const steps = weights.length;
  for (let s = 0; s < steps; s++) for (let c = 0; c < 3; c++) palette[s * 3 + c] = mix(ends[c], ends[c + 3], weights[s]);
  const last = (steps - 1) * 3;
  const dr = palette[last] - palette[0];
  const dg = palette[last + 1] - palette[1];
  const db = palette[last + 2] - palette[2];
  const length2 = dr * dr + dg * dg + db * db;
  let error = 0;
  for (let i = 0; i < 16; i++) {
    const r = block[i * 3];
    const g = block[i * 3 + 1];
    const b = block[i * 3 + 2];
    const along = length2 > 0 ? ((r - palette[0]) * dr + (g - palette[1]) * dg + (b - palette[2]) * db) / length2 : 0;
    const middle = Math.max(0, Math.min(steps - 1, Math.round(along * (steps - 1))));
    let best = middle;
    let bestError = Infinity;
    for (let s = Math.max(0, middle - 1); s <= Math.min(steps - 1, middle + 1); s++) {
      const er = palette[s * 3] - r;
      const eg = palette[s * 3 + 1] - g;
      const eb = palette[s * 3 + 2] - b;
      const e = er * er + eg * eg + eb * eb;
      if (e < bestError) {
        best = s;
        bestError = e;
      }
    }
    chosen[i] = best;
    error += bestError;
  }
  return error;
}

const clamp255 = (v) => Math.max(0, Math.min(255, Math.round(v)));

/** The end colours that fit the block best for the weights in chosen[] (least squares, each channel apart). */
function refitEnds({ weights }) {
  let aa = 0;
  let ab = 0;
  let bb = 0;
  for (let i = 0; i < 16; i++) {
    const t = weights[chosen[i]] / 64;
    aa += (1 - t) * (1 - t);
    ab += (1 - t) * t;
    bb += t * t;
  }
  const det = aa * bb - ab * ab;
  if (Math.abs(det) < 1e-9) return false; // every pixel on one weight: nothing to solve
  for (let c = 0; c < 3; c++) {
    let ap = 0;
    let bp = 0;
    for (let i = 0; i < 16; i++) {
      const t = weights[chosen[i]] / 64;
      ap += (1 - t) * block[i * 3 + c];
      bp += t * block[i * 3 + c];
    }
    ends[c] = clamp255((bb * ap - ab * bp) / det);
    ends[c + 3] = clamp255((aa * bp - ab * ap) / det);
  }
  return true;
}

/** End colours along the block's main axis of colour (its first principal component). */
function fitLine() {
  let mr = 0;
  let mg = 0;
  let mb = 0;
  for (let i = 0; i < 16; i++) {
    mr += block[i * 3];
    mg += block[i * 3 + 1];
    mb += block[i * 3 + 2];
  }
  mr /= 16;
  mg /= 16;
  mb /= 16;
  let rr = 0;
  let rg = 0;
  let rb = 0;
  let gg = 0;
  let gb = 0;
  let bb = 0;
  for (let i = 0; i < 16; i++) {
    const r = block[i * 3] - mr;
    const g = block[i * 3 + 1] - mg;
    const b = block[i * 3 + 2] - mb;
    rr += r * r;
    rg += r * g;
    rb += r * b;
    gg += g * g;
    gb += g * b;
    bb += b * b;
  }
  // Power iteration from the covariance column with the most spread: four steps find the main axis well enough
  // for a 16-pixel block. Not from grey: a block that changes only in hue has no spread along grey.
  let [ar, ag, ab] = rr >= gg && rr >= bb ? [rr, rg, rb] : gg >= bb ? [rg, gg, gb] : [rb, gb, bb];
  if (Math.max(rr, gg, bb) === 0) [ar, ag, ab] = [1, 1, 1]; // a flat block: any axis will do
  for (let k = 0; k < 4; k++) {
    const nr = rr * ar + rg * ag + rb * ab;
    const ng = rg * ar + gg * ag + gb * ab;
    const nb = rb * ar + gb * ag + bb * ab;
    const n = Math.hypot(nr, ng, nb);
    if (n < 1e-9) break; // a flat block: any axis will do
    ar = nr / n;
    ag = ng / n;
    ab = nb / n;
  }
  const n = Math.hypot(ar, ag, ab);
  ar /= n;
  ag /= n;
  ab /= n;
  let lo = Infinity;
  let hi = -Infinity;
  for (let i = 0; i < 16; i++) {
    const t = (block[i * 3] - mr) * ar + (block[i * 3 + 1] - mg) * ag + (block[i * 3 + 2] - mb) * ab;
    lo = Math.min(lo, t);
    hi = Math.max(hi, t);
  }
  ends[0] = clamp255(mr + ar * lo);
  ends[1] = clamp255(mg + ag * lo);
  ends[2] = clamp255(mb + ab * lo);
  ends[3] = clamp255(mr + ar * hi);
  ends[4] = clamp255(mg + ag * hi);
  ends[5] = clamp255(mb + ab * hi);
}

/** Add this block's pixels (those inside the picture) to the error counts: errors[n] counts pixels off by n steps. */
function countErrors(errors, bx, by, width, height) {
  const top = errors.length - 1;
  for (let i = 0; i < 16; i++) {
    if (bx * 4 + (i & 3) >= width || by * 4 + (i >> 2) >= height) continue;
    const s = chosen[i] * 3;
    const worst = Math.max(Math.abs(palette[s] - block[i * 3]), Math.abs(palette[s + 1] - block[i * 3 + 1]), Math.abs(palette[s + 2] - block[i * 3 + 2]));
    errors[Math.min(worst, top)] += 1;
  }
}

/**
 * Pack one picture level into 4 x 4 blocks of 16 bytes.
 * @param {Uint8Array | Uint8ClampedArray} rgba width x height pixels, first row first, alpha ignored
 * @param {BlockFormat} format
 * @param {Int32Array} [errors] if given, errors[n] counts the pixels whose worst channel is off by n steps of 255 (the last counts all beyond)
 * @returns {Uint8Array} 16 bytes for each block, rows of blocks first to last
 */
export function encodeBlocks(rgba, width, height, format, errors) {
  const across = Math.ceil(width / 4);
  const down = Math.ceil(height / 4);
  const out = new Uint8Array(across * down * 16);
  for (let by = 0; by < down; by++) {
    for (let bx = 0; bx < across; bx++) {
      // A block over the picture's edge repeats its last row and column; the decoder ignores those pixels.
      for (let row = 0; row < 4; row++) {
        const line = Math.min(by * 4 + row, height - 1) * width;
        for (let column = 0; column < 4; column++) {
          const p = (line + Math.min(bx * 4 + column, width - 1)) * 4;
          const i = (row * 4 + column) * 3;
          block[i] = rgba[p];
          block[i + 1] = rgba[p + 1];
          block[i + 2] = rgba[p + 2];
        }
      }
      fitLine();
      format.snap(ends);
      let error = pickWeights(format);
      // One least-squares refit of the ends, kept only where it helps.
      if (error > 0) {
        endsBefore.set(ends);
        if (refitEnds(format)) {
          format.snap(ends);
          const after = pickWeights(format);
          if (after > error) {
            ends.set(endsBefore);
            pickWeights(format); // the palette and weights of the ends kept
          } else error = after;
        }
      }
      if (errors) countErrors(errors, bx, by, width, height);
      format.write(out, (by * across + bx) * 16, ends, chosen);
    }
  }
  return out;
}

/**
 * The share of pixels within 4 and within 8 steps of 255 that a picture must keep to look the same: the rule
 * the optimizer uses to store a picture at half size (scripts/webPictures.mjs halfSize).
 */
export const LOOKS_SAME = { within4: 0.99, within8: 0.999 };

/**
 * Pack a picture and its mipmaps (each a 2 x 2 box step down, as the GPU would make them), or say it would show.
 * @param {Uint8Array | Uint8ClampedArray} rgba
 * @param {BlockFormat} format
 * @returns {{levels: {data: Uint8Array, width: number, height: number}[] | null, within4: number, within8: number}}
 *   levels is null when the full-size level breaks LOOKS_SAME; the shares are of its pixels
 */
export function packPicture(rgba, width, height, format) {
  const errors = new Int32Array(10);
  const first = encodeBlocks(rgba, width, height, format, errors);
  const total = width * height;
  const upTo = (n) => errors.slice(0, n + 1).reduce((a, b) => a + b, 0) / total;
  const shares = { within4: upTo(4), within8: upTo(8) };
  if (shares.within4 < LOOKS_SAME.within4 || shares.within8 < LOOKS_SAME.within8) return { levels: null, ...shares };
  const levels = [{ data: first, width, height }];
  let level = { data: rgba, width, height };
  while (level.width > 1 || level.height > 1) {
    level = halveBox(level.data, level.width, level.height);
    levels.push({ data: encodeBlocks(level.data, level.width, level.height, format), width: level.width, height: level.height });
  }
  return { levels, ...shares };
}
