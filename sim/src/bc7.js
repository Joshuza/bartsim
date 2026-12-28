// The BC7 block format, mode 6, for the GPUs of Windows PCs: Chrome there reads BC7 (EXT_texture_compression_bptc)
// and not ASTC, so without it those players keep the plain pictures at 4 bytes a pixel. blockFit.js fits
// each block; this file says how mode 6 stores it (Khronos Data Format Specification 1.3, chapter 21 "BC7").
//
// Mode 6 is one line of colours over the whole block, the layout the baked light needs, with 16 weights:
//   - bits 0 to 6: the mode, six 0 bits and a 1;
//   - bits 7 to 62: the two end colours, 7 bits a channel, as r0 r1 g0 g1 b0 b1 a0 a1;
//   - bits 63 and 64: one more low bit for each end colour, shared by its four channels;
//   - bits 65 to 127: the 16 weights, 4 bits each, the first pixel's 3 (its top bit is taken as 0).
// The low bits are always 1 here, so alpha is 255 and each colour channel is odd: at most one step from the
// colour asked for. Only opaque pictures are packed, as with ASTC.
//
// The decoder mixes 8-bit numbers exactly as mix() below, so the error the packer counts is the error drawn: Chrome's
// software GPU (SwiftShader) drew a lightmap's blocks, and Pillow's decoder a test picture's, with the packer's error
// counts to the pixel. test/bc7.test.js
// decodes by the spec.

import { put } from './blockFit.js';

// The 16 weight steps (spec table "BC7 interpolation weights", 4-bit indices).
export const WEIGHTS = [0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64];
const STEPS = WEIGHTS.length;

/** The colour the decoder gives for 8-bit ends a and b at a weight of w out of 64. */
const mix = (a, b, w) => ((64 - w) * a + w * b + 32) >> 6;

/** Each end colour channel to an odd number next to it, as the low bit is 1. */
function snap(ends) {
  for (let c = 0; c < 6; c++) ends[c] |= 1;
}

/** Write the block for ends[] and chosen[] at out[offset] (a block of zeros). Turns ends and weights round where needed. */
function writeBlock(out, offset, ends, chosen) {
  // The first pixel's weight has room for 3 bits: when it needs the fourth, swap the ends and turn the weights round
  // (WEIGHTS is symmetric: 64 - WEIGHTS[s] = WEIGHTS[15 - s], and mix gives the same numbers either way).
  if (chosen[0] >= STEPS / 2) {
    for (let c = 0; c < 3; c++) {
      const first = ends[c];
      ends[c] = ends[c + 3];
      ends[c + 3] = first;
    }
    for (let i = 0; i < 16; i++) chosen[i] = STEPS - 1 - chosen[i];
  }
  out[offset] = 1 << 6; // mode 6
  let at = 7;
  for (let c = 0; c < 3; c++)
    for (let end = 0; end < 2; end++, at += 7) put(out, offset, at, ends[end * 3 + c] >> 1, 7);
  put(out, offset, at, 0xffff, 16); // alpha 127 for both ends (bits 49 to 62), then both low bits 1 (63 and 64)
  at += 16;
  put(out, offset, at, chosen[0], 3);
  at += 3;
  for (let i = 1; i < 16; i++, at += 4) put(out, offset, at, chosen[i], 4);
}

/** The format for blockFit.js. @type {import('./blockFit.js').BlockFormat} */
export const BC7 = { weights: WEIGHTS, mix, snap, write: writeBlock };
