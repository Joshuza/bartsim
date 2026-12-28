// How the optimizer packs the models' pictures (scripts/webPictures.mjs).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import sharp from 'sharp';
import { GROUND_STEPS, HALF_STEPS, PATCH_STEPS, halfSize, patchSteps, pixelSteps, stretch, webPicture } from '../scripts/webPictures.mjs';

const SIDE = 128;
// A soft ramp with a little grain, as a baked lightmap has.
const ramp = Buffer.from(Array.from({ length: SIDE * SIDE * 3 }, (_, i) => 60 + ((i / 3) % SIDE) + ((i * 7919) % 5)));
const picture = sharp(ramp, { raw: { width: SIDE, height: SIDE, channels: 3 } });
const pixels = (bytes) => sharp(Buffer.from(bytes)).removeAlpha().raw().toBuffer();

test('a PNG is packed without losing anything, its see-through parts too', async () => {
  const png = await picture.clone().ensureAlpha(0.5).png().toBuffer();
  const { bytes, mimeType } = await webPicture(png, 'image/png');
  assert.equal(mimeType, 'image/webp');
  assert.ok(bytes.length < png.length);
  const whole = (file) => sharp(Buffer.from(file)).ensureAlpha().raw().toBuffer();
  assert.deepEqual(await whole(bytes), await whole(png));
});

test('a JPEG is packed smaller only as far as no patch of it changes colour', async () => {
  const jpeg = await picture.clone().jpeg({ quality: 98 }).toBuffer();
  const { bytes, mimeType } = await webPicture(jpeg, 'image/jpeg');
  assert.equal(mimeType, 'image/avif');
  assert.ok(bytes.length < jpeg.length);
  assert.ok(patchSteps(await pixels(jpeg), await pixels(bytes), SIDE) <= PATCH_STEPS);
});

test('a patch that turns a little green is noticed, and grain that evens out is not', () => {
  const grey = Buffer.alloc(16 * 16 * 3, 40);
  const blotch = Buffer.from(grey.map((v, i) => (i % 3 === 1 && Math.floor(i / 3) % 16 < 8 ? v + 2 : v)));
  const grain = Buffer.from(grey.map((v, i) => v + (Math.floor(i / 3) % 2 ? 3 : -3)));
  assert.equal(patchSteps(grey, blotch, 16), 2);
  assert.equal(patchSteps(grey, grain, 16), 0);
});

test('a street tile\'s aerial photo takes the looser ground rule and packs smaller', async () => {
  // Fields and roofs with fine grain, saved at the ground pipeline's JPEG quality (pipeline/red_line_ground.py).
  const field = (x, y) => 110 + 40 * Math.sin(x / 7) * Math.cos(y / 5) + (((x * 7919 + y * 104729) % 41) - 20);
  const raw = Buffer.from(Array.from({ length: SIDE * SIDE * 3 }, (_, i) => field(Math.floor(i / 3) % SIDE, Math.floor(i / 3 / SIDE)) + (i % 3) * 12));
  const jpeg = await sharp(raw, { raw: { width: SIDE, height: SIDE, channels: 3 } }).jpeg({ quality: 82 }).toBuffer();
  const usual = await webPicture(jpeg, 'image/jpeg');
  const ground = await webPicture(jpeg, 'image/jpeg', { ground: true });
  assert.equal(ground.mimeType, 'image/avif');
  assert.ok(ground.bytes.length < (usual?.bytes.length ?? jpeg.length), `${ground.bytes.length} bytes against ${usual?.bytes.length ?? jpeg.length}`);
  assert.ok(patchSteps(await pixels(jpeg), await pixels(ground.bytes), SIDE) <= GROUND_STEPS);
});

test('what is not a picture we know is left alone', async () => {
  assert.equal(await webPicture(null, 'image/png'), null);
  assert.equal(await webPicture(new Uint8Array(4), 'image/ktx2'), null);
});

// Big enough to be worth halving (webPictures.mjs HALF_FROM_PX).
const BIG = 1024;
const bigPicture = (value) => sharp(Buffer.from(Array.from({ length: BIG * BIG * 3 }, (_, i) => value(Math.floor(i / 3) % BIG, Math.floor(i / 3 / BIG)))), { raw: { width: BIG, height: BIG, channels: 3 } });

test('smooth baked light is stored at half size, and the GPU stretches it back to within a few steps', async () => {
  const light = await bigPicture((x, y) => 40 + 120 * Math.exp(-((x - 500) ** 2 + (y - 400) ** 2) / 90000)).png().toBuffer();
  const { bytes, mimeType } = await webPicture(light, 'image/png', { mayHalve: true });
  assert.equal(mimeType, 'image/webp');
  const { width } = await sharp(Buffer.from(bytes)).metadata();
  assert.equal(width, BIG / 2);
  const back = stretch(await sharp(Buffer.from(bytes)).removeAlpha().raw().toBuffer(), BIG, BIG, 3);
  const [most, nearly] = pixelSteps(await sharp(light).removeAlpha().raw().toBuffer(), back, 3);
  assert.ok(most <= HALF_STEPS[0] && nearly <= HALF_STEPS[1], `${most} and ${nearly} steps`);
});

test('fine detail such as tile joints keeps its size, and so does every picture the sim draws into', async () => {
  const tiles = await bigPicture((x, y) => (x % 6 === 0 || y % 6 === 0 ? 30 : 180)).png().toBuffer();
  assert.equal(await halfSize(tiles), null);
  const light = await bigPicture((x) => 60 + x / 8).png().toBuffer();
  const { bytes } = await webPicture(light, 'image/png');
  assert.equal((await sharp(Buffer.from(bytes)).metadata()).width, BIG, 'without mayHalve the size stays');
});

test('a pixel that moved is counted by its channel that moved most', () => {
  const a = Buffer.alloc(1000 * 3, 100);
  const b = Buffer.from(a);
  for (let i = 0; i < 20; i++) b[i * 3 + 1] = 109; // 2 in 100 pixels go 9 steps greener
  assert.deepEqual(pixelSteps(a, b, 3), [9, 9]);
  assert.deepEqual(pixelSteps(a, a, 3), [0, 0]);
});

test('a cut-out keeps its size: averaging would move the edge where it is cut', async () => {
  // flat colour, clear on the left: halving changes no colour, but the cut would still be averaged
  const cut = await sharp(Buffer.from(Array.from({ length: BIG * BIG * 4 }, (_, i) => (i % 4 === 3 ? (Math.floor(i / 4) % BIG < 500 ? 0 : 255) : 90))), { raw: { width: BIG, height: BIG, channels: 4 } }).png().toBuffer();
  assert.equal(await halfSize(cut), null);
});
