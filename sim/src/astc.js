// The ASTC 4x4 block format, which Apple's chips and most phones read directly, so a picture takes 1 byte a pixel on
// the GPU instead of 4. The models are downloaded as AVIF and WebP as before; the browser packs their biggest
// baked-light pictures again after loading (packPictures.worker.js, compressPictures.js), fitting each block with
// blockFit.js. Plain arithmetic, so node tests it (test/astc.test.js).
//
// Every block uses one simple layout of the format (Khronos Data Format Specification 1.3, chapter 23 "ASTC
// compressed texture image formats"):
//   - bits 0 to 10, the block mode: a 4 x 4 grid of weights, one plane, weights in 16 steps (4 bits each);
//   - bits 11 and 12: one partition; bits 13 to 16: colour endpoint mode 8, "LDR RGB direct";
//   - bits 17 to 62: the two end colours as r0 r1 g0 g1 b0 b1, each one of 192 levels (a trit and 6 bits, packed
//     five values at a time, "Integer sequence encoding"); 192 is the most levels that fit in the 47 bits left;
//   - bits 64 to 127: the 16 weights, written downward from bit 127 (the spec stores weights bit-reversed).
// Alpha is always 255 in this mode, so only opaque pictures are packed. The tables below are worked out from the
// spec's procedures, and checked against ARM's reference encoder (github.com/ARM-software/astc-encoder,
// astcenc_quantization.cpp color_scrambled_pquant_to_uquant_q192 and astcenc_integer_sequence.cpp trits_of_integer).

import { put } from './blockFit.js';

const BLOCK_MODE = 0x242; // 4 x 4 weights in 16 steps: R = 0b100 in bits 4, 0 and 1, H = 1 in bit 9, A = 2 in bits 5 and 6
const COLOUR_MODE_RGB_DIRECT = 8;
// The 16 weight steps as the decoder reads them: 4-bit values spread to 0..64 (spec "Weight unquantization").
const WEIGHTS = [0, 4, 8, 12, 17, 21, 25, 29, 35, 39, 43, 47, 52, 56, 60, 64];
const STEPS = WEIGHTS.length;

/**
 * The colour the GPU gives for 8-bit end colours a and b at a weight of w out of 64, in steps of 255. The spec mixes
 * 16-bit colours; WebGL hands the shader that 16-bit value over 65535 (decode mode FP16), so the nearest step is
 * the 16-bit value over 257 (measured against the GPU). This is the
 * plain (UNORM) decode. The baked light goes up as sRGB ASTC, whose decoder widens an end colour as (v << 8) | 0x80
 * (Khronos Data Format Specification 1.3, ASTC weight application): at most one step from this, well inside the
 * 4-step rule.
 */
const mix = (a, b, w) => Math.round(((a * 257 * (64 - w) + b * 257 * w + 32) >> 6) / 257);

/** The 8-bit colour a stored end value of the 192 levels means: a trit t and 6 bits b (spec "Colour unquantization"). */
const level192 = (stored) => {
  const t = stored >> 6;
  const b = stored & 63;
  const base = 4 * (b >> 1) + t;
  return b & 1 ? 255 - base : base;
};
// The stored value of each colour the 192 levels can give, and for every 8-bit colour the nearest of those.
const STORED = new Int16Array(256).fill(-1);
for (let value = 0; value < 192; value++) STORED[level192(value)] = value;
const NEAREST = Uint8Array.from({ length: 256 }, (_, v) => {
  for (let d = 0; ; d++) for (const near of [v - d, v + d]) if (near >= 0 && near < 256 && STORED[near] >= 0) return near;
});

/** The five trits an 8-bit packed value T stands for (spec "Integer sequence encoding", trit decoding). */
function tritsOf(T) {
  const bit = (v, k) => (v >> k) & 1;
  let c, t3, t4;
  if (((T >> 2) & 7) === 7) [c, t3, t4] = [(((T >> 5) & 7) << 2) | (T & 3), 2, 2];
  else {
    c = T & 31;
    [t3, t4] = ((T >> 5) & 3) === 3 ? [bit(T, 7), 2] : [(T >> 5) & 3, bit(T, 7)];
  }
  if ((c & 3) === 3) return [(bit(c, 3) << 1) | (bit(c, 2) & (1 - bit(c, 3))), bit(c, 4), 2, t3, t4];
  if (((c >> 2) & 3) === 3) return [c & 3, 2, 2, t3, t4];
  return [(bit(c, 1) << 1) | (bit(c, 0) & (1 - bit(c, 1))), (c >> 2) & 3, bit(c, 4), t3, t4];
}
// The packed value for five trits, by their number t0 + 3 t1 + 9 t2 + 27 t3 + 81 t4: the smallest T that decodes to them.
const PACKED_TRITS = new Uint8Array(243);
for (let T = 255; T >= 0; T--) {
  const [t0, t1, t2, t3, t4] = tritsOf(T);
  PACKED_TRITS[t0 + 3 * t1 + 9 * t2 + 27 * t3 + 81 * t4] = T;
}
// For each of the first five values: which value, and the bits of T that follow its own 6 (T0 T1, T2 T3, T4, T5 T6, T7).
const TRIT_BITS = [[0, 0, 2], [1, 2, 2], [2, 4, 1], [3, 5, 2], [4, 7, 1]];

/** Each end colour channel to the nearest of the 192 levels. */
function snap(ends) {
  for (let c = 0; c < 6; c++) ends[c] = NEAREST[ends[c]];
}

const stored = new Int32Array(6); // the stored end values in the block's order, r0 r1 g0 g1 b0 b1
// Each byte with its bits in the opposite order, for the weights, which the block stores bit-reversed from its top.
const REVERSED = Uint8Array.from({ length: 256 }, (_, v) => {
  let r = 0;
  for (let k = 0; k < 8; k++) r |= ((v >> k) & 1) << (7 - k);
  return r;
});

/** Write the block for ends[] and chosen[] at out[offset] (a block of zeros). Turns ends and weights round where needed. */
function writeBlock(out, offset, ends, chosen) {
  // The decoder swaps the ends and changes blue (blue contraction) when the second is the darker by
  // the sum of its channels; give it the lighter one second instead, and turn the weights round.
  if (ends[3] + ends[4] + ends[5] < ends[0] + ends[1] + ends[2]) {
    for (let c = 0; c < 3; c++) {
      const first = ends[c];
      ends[c] = ends[c + 3];
      ends[c + 3] = first;
    }
    for (let i = 0; i < 16; i++) chosen[i] = STEPS - 1 - chosen[i]; // WEIGHTS is symmetric: 64 - WEIGHTS[s] = WEIGHTS[15 - s]
  }
  put(out, offset, 0, BLOCK_MODE | (COLOUR_MODE_RGB_DIRECT << 13), 17); // one partition: bits 11 and 12 stay 0
  for (let c = 0; c < 3; c++) {
    stored[c * 2] = STORED[ends[c]];
    stored[c * 2 + 1] = STORED[ends[c + 3]];
  }
  // The first five values: each one's 6 low bits, then its share of the packed trits T.
  const T = PACKED_TRITS[(stored[0] >> 6) + 3 * (stored[1] >> 6) + 9 * (stored[2] >> 6) + 27 * (stored[3] >> 6) + 81 * (stored[4] >> 6)];
  let at = 17;
  for (const [k, from, count] of TRIT_BITS) {
    put(out, offset, at, (stored[k] & 63) | (((T >> from) & ((1 << count) - 1)) << 6), 6 + count);
    at += 6 + count;
  }
  // The sixth starts a second group of five, alone: its 6 bits and then T0 T1, which for one trit are the trit
  // itself, so the 8 bits are the stored value as it is.
  put(out, offset, at, stored[5], 8);
  // The weights, 4 bits each, from bit 127 downward: two to a byte, each byte's bits reversed, from byte 15 down.
  for (let k = 0; k < 8; k++) out[offset + 15 - k] = REVERSED[chosen[2 * k] | (chosen[2 * k + 1] << 4)];
}

/** The format for blockFit.js. @type {import('./blockFit.js').BlockFormat} */
export const ASTC = { weights: WEIGHTS, mix, snap, write: writeBlock };
