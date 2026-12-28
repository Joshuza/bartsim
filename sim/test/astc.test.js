// Checks src/astc.js with src/blockFit.js: blocks read back, by a decoder written here from the format's
// specification (Khronos Data Format Specification 1.3, chapter 23), as the colours they were made from. The GPU's
// own reading is checked in the browser.
import assert from 'node:assert/strict';
import test from 'node:test';
import { ASTC } from '../src/astc.js';
import { encodeBlocks, halveBox, packPicture as packAs } from '../src/blockFit.js';

const encodeLevel = (rgba, width, height) => encodeBlocks(rgba, width, height, ASTC);
const packPicture = (rgba, width, height) => packAs(rgba, width, height, ASTC);

const bit = (block, k) => (block[k >> 3] >> (k & 7)) & 1;
const bits = (block, at, count) => {
  let value = 0;
  for (let k = 0; k < count; k++) value |= bit(block, at + k) << k;
  return value;
};
const WEIGHT_STEPS = [0, 4, 8, 12, 17, 21, 25, 29, 35, 39, 43, 47, 52, 56, 60, 64]; // 4-bit weights: bits replicated to 6, plus one above 32

/** The five trits a packed 8-bit T stands for (spec "Integer sequence encoding"; ARM's trits_of_integer agrees). */
function tritsOf(T) {
  const b = (k) => (T >> k) & 1;
  let c, t3, t4;
  if (((T >> 2) & 7) === 7) [c, t3, t4] = [(((T >> 5) & 7) << 2) | (T & 3), 2, 2];
  else [c, t3, t4] = [T & 31, ...(((T >> 5) & 3) === 3 ? [b(7), 2] : [(T >> 5) & 3, b(7)])];
  const cb = (k) => (c >> k) & 1;
  if ((c & 3) === 3) return [(cb(3) << 1) | (cb(2) & (1 - cb(3))), cb(4), 2, t3, t4];
  if (((c >> 2) & 3) === 3) return [c & 3, 2, 2, t3, t4];
  return [(cb(1) << 1) | (cb(0) & (1 - cb(1))), (c >> 2) & 3, cb(4), t3, t4];
}

/** A stored end value of the 192 levels as 8 bits (ARM's color_scrambled_pquant_to_uquant_q192). */
const level192 = (stored) => {
  const base = 4 * ((stored & 63) >> 1) + (stored >> 6);
  return stored & 1 ? 255 - base : base;
};

/** One 4 x 4 block as RGBA, for the one layout astc.js writes (and only that: anything else fails). */
function decodeBlock(block) {
  assert.equal(bits(block, 0, 11), 0x242, 'block mode: 4 x 4 weights in 16 steps, one plane');
  assert.equal(bits(block, 11, 2), 0, 'one partition');
  assert.equal(bits(block, 13, 4), 8, 'colour endpoint mode 8, LDR RGB direct');
  // Six end values of 192 levels from bit 17: five with their packed trits between, then one alone.
  const low = [];
  let T = 0;
  let at = 17;
  for (const [from, count] of [[0, 2], [2, 2], [4, 1], [5, 2], [7, 1]]) {
    low.push(bits(block, at, 6));
    T |= bits(block, at + 6, count) << from;
    at += 6 + count;
  }
  const v = tritsOf(T).map((t, k) => level192((t << 6) | low[k]));
  v.push(level192((bits(block, at + 6, 2) << 6) | bits(block, at, 6)));
  let e0 = [v[0], v[2], v[4]];
  let e1 = [v[1], v[3], v[5]];
  // The spec's blue contraction, which astc.js must never call for.
  if (v[1] + v[3] + v[5] < v[0] + v[2] + v[4]) {
    const contract = ([r, g, b]) => [(r + b) >> 1, (g + b) >> 1, b];
    [e0, e1] = [contract(e1), contract(e0)];
  }
  const pixels = [];
  for (let i = 0; i < 16; i++) {
    let w = 0;
    for (let k = 0; k < 4; k++) w |= bit(block, 127 - (4 * i + k)) << k; // weights are stored bit-reversed from the top
    const weight = WEIGHT_STEPS[w];
    pixels.push([0, 1, 2].map((c) => ((e0[c] * 257 * (64 - weight) + e1[c] * 257 * weight + 32) >> 6) >> 8));
  }
  return pixels;
}

/** A whole level as RGBA bytes. */
function decodeLevel(data, width, height) {
  const out = new Uint8Array(width * height * 4);
  const across = Math.ceil(width / 4);
  for (let by = 0; by < Math.ceil(height / 4); by++)
    for (let bx = 0; bx < across; bx++) {
      const pixels = decodeBlock(data.subarray((by * across + bx) * 16, (by * across + bx + 1) * 16));
      pixels.forEach(([r, g, b], i) => {
        const x = bx * 4 + (i & 3);
        const y = by * 4 + (i >> 2);
        if (x < width && y < height) out.set([r, g, b, 255], (y * width + x) * 4);
      });
    }
  return out;
}

const picture = (width, height, colour) => {
  const rgba = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) rgba.set([...colour(x, y), 255], (y * width + x) * 4);
  return rgba;
};
const worstStep = (a, b) => a.reduce((worst, value, i) => (i % 4 === 3 ? worst : Math.max(worst, Math.abs(value - b[i]))), 0);

test('a flat colour reads back within one step (the ends have 192 levels)', () => {
  const rgba = picture(8, 8, () => [200, 120, 43]);
  assert.ok(worstStep(decodeLevel(encodeLevel(rgba, 8, 8), 8, 8), rgba) <= 1);
});

// Baked light: a brightness that changes across the picture, under one warm tint.
const light = (level) => [level, level * 0.9, level * 0.7].map(Math.round);

test('a smooth gradient of baked light reads back within two steps', () => {
  const rgba = picture(64, 32, (x, y) => light(30 + x * 2 + y * 3));
  assert.ok(worstStep(decodeLevel(encodeLevel(rgba, 64, 32), 64, 32), rgba) <= 2);
});

test('a hard edge between two colours, such as a tile joint, reads back within one step', () => {
  const rgba = picture(16, 16, (x) => (x % 4 < 2 ? [240, 235, 220] : [60, 58, 55]));
  assert.ok(worstStep(decodeLevel(encodeLevel(rgba, 16, 16), 16, 16), rgba) <= 1);
});

test('a block of two colours of like brightness, as a red and green poster edge, reads back within one step', () => {
  const rgba = picture(4, 4, (x) => (x < 2 ? [200, 50, 100] : [50, 200, 100]));
  assert.ok(worstStep(decodeLevel(encodeLevel(rgba, 4, 4), 4, 4), rgba) <= 1);
});

test('a block whose darker colour comes last is turned round, not blue-contracted (which would be far off)', () => {
  const rgba = picture(4, 4, (x) => (x < 2 ? [250, 250, 250] : [10, 10, 200]));
  assert.ok(worstStep(decodeLevel(encodeLevel(rgba, 4, 4), 4, 4), rgba) <= 1);
});

test('a picture that is not a multiple of 4 pixels fills its last blocks', () => {
  const rgba = picture(10, 7, (x, y) => light(40 + x * 9 + y * 6));
  const data = encodeLevel(rgba, 10, 7);
  assert.equal(data.length, 3 * 2 * 16);
  assert.ok(worstStep(decodeLevel(data, 10, 7), rgba) <= 3);
});

test('packPicture gives every mipmap down to 1 x 1, each a box step of the one above', () => {
  const rgba = picture(1024, 300, (x, y) => [x & 255, y & 255, 128]);
  const { levels } = packPicture(rgba, 1024, 300);
  assert.deepEqual(levels.map((l) => [l.width, l.height]).slice(-3), [[4, 1], [2, 1], [1, 1]]);
  assert.equal(levels.length, 11);
  for (const l of levels) assert.equal(l.data.length, Math.ceil(l.width / 4) * Math.ceil(l.height / 4) * 16);
  assert.deepEqual([...halveBox(Uint8Array.from([0, 0, 0, 255, 4, 8, 12, 255]), 2, 1).data], [2, 4, 6, 255]);
});

test('packPicture refuses a picture whose blocks hold many colours, as noise or small print would', () => {
  let seed = 7;
  const random = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) >> 16) & 255;
  const rgba = picture(64, 64, () => [random(), random(), random()]);
  const result = packPicture(rgba, 64, 64);
  assert.equal(result.levels, null);
  assert.ok(result.within4 < 0.99);
});
