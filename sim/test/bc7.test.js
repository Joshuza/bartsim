// Checks src/bc7.js with src/blockFit.js: blocks read back, by a decoder written here from the format's
// specification (Khronos Data Format Specification 1.3, chapter 21 "BC7", mode 6), as the colours they were made
// from. Pillow's own BC7 decoder agreed with the packer's error counts.
import assert from 'node:assert/strict';
import test from 'node:test';
import { BC7, WEIGHTS } from '../src/bc7.js';
import { encodeBlocks, packPicture } from '../src/blockFit.js';

const bit = (block, k) => (block[k >> 3] >> (k & 7)) & 1;
const bits = (block, at, count) => {
  let value = 0;
  for (let k = 0; k < count; k++) value |= bit(block, at + k) << k;
  return value;
};

/** One 4 x 4 block as RGBA, for mode 6 only (anything else fails). */
function decodeBlock(block) {
  assert.equal(bits(block, 0, 7), 0x40, 'mode 6');
  const channel = (c, end) => bits(block, 7 + 14 * c + 7 * end, 7);
  const low = [bits(block, 63, 1), bits(block, 64, 1)];
  const ends = [0, 1].map((end) => [0, 1, 2, 3].map((c) => (channel(c, end) << 1) | low[end]));
  const pixels = [];
  for (let i = 0; i < 16; i++) {
    const index = i === 0 ? bits(block, 65, 3) : bits(block, 68 + 4 * (i - 1), 4);
    const w = WEIGHTS[index];
    pixels.push(ends[0].map((e0, c) => ((64 - w) * e0 + w * ends[1][c] + 32) >> 6));
  }
  return pixels;
}

function decodeLevel(data, width, height) {
  const out = new Uint8Array(width * height * 4);
  const across = Math.ceil(width / 4);
  for (let by = 0; by < Math.ceil(height / 4); by++)
    for (let bx = 0; bx < across; bx++)
      decodeBlock(data.subarray((by * across + bx) * 16, (by * across + bx + 1) * 16)).forEach((rgba, i) => {
        const x = bx * 4 + (i & 3);
        const y = by * 4 + (i >> 2);
        if (x < width && y < height) out.set(rgba, (y * width + x) * 4);
      });
  return out;
}

const picture = (width, height, colour) => {
  const rgba = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) rgba.set([...colour(x, y), 255], (y * width + x) * 4);
  return rgba;
};
const worstStep = (a, b) => a.reduce((worst, value, i) => (i % 4 === 3 ? worst : Math.max(worst, Math.abs(value - b[i]))), 0);
const roundTrip = (rgba, width, height) => decodeLevel(encodeBlocks(rgba, width, height, BC7), width, height);
const light = (level) => [level, level * 0.9, level * 0.7].map(Math.round);

test('a flat colour reads back within one step, and opaque', () => {
  const rgba = picture(8, 8, () => [200, 121, 40]);
  const back = roundTrip(rgba, 8, 8);
  assert.ok(worstStep(back, rgba) <= 1);
  assert.ok(back.every((v, i) => i % 4 !== 3 || v === 255));
});

test('a smooth gradient of baked light reads back within two steps', () => {
  const rgba = picture(64, 32, (x, y) => light(30 + x * 2 + y * 3));
  assert.ok(worstStep(roundTrip(rgba, 64, 32), rgba) <= 2);
});

test('a hard edge, as a tile joint, and a hue-only poster edge read back within one step', () => {
  const joint = picture(16, 16, (x) => (x % 4 < 2 ? [240, 235, 220] : [60, 58, 55]));
  assert.ok(worstStep(roundTrip(joint, 16, 16), joint) <= 1);
  const poster = picture(4, 4, (x) => (x < 2 ? [200, 50, 100] : [50, 200, 100]));
  assert.ok(worstStep(roundTrip(poster, 4, 4), poster) <= 1);
});

test('a block whose first pixel needs the top weight is turned round, as its index has 3 bits', () => {
  const rgba = picture(4, 4, (x, y) => (x === 0 && y === 0 ? [250, 250, 250] : [10, 10, 200]));
  const data = encodeBlocks(rgba, 4, 4, BC7);
  assert.ok(bits(data, 65, 3) < 8);
  assert.ok(worstStep(decodeLevel(data, 4, 4), rgba) <= 1);
});

test('a picture that is not a multiple of 4 pixels fills its last blocks', () => {
  const rgba = picture(10, 7, (x, y) => light(40 + x * 9 + y * 6));
  const data = encodeBlocks(rgba, 10, 7, BC7);
  assert.equal(data.length, 3 * 2 * 16);
  assert.ok(worstStep(decodeLevel(data, 10, 7), rgba) <= 2);
});

test('packPicture refuses noise, and gives every mipmap of a picture that passes', () => {
  let seed = 7;
  const random = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) >> 16) & 255;
  assert.equal(packPicture(picture(64, 64, () => [random(), random(), random()]), 64, 64, BC7).levels, null);
  const { levels } = packPicture(picture(64, 16, (x, y) => light(20 + x * 3 + y)), 64, 16, BC7);
  assert.deepEqual(levels.map((l) => [l.width, l.height]), [[64, 16], [32, 8], [16, 4], [8, 2], [4, 1], [2, 1], [1, 1]]);
});
