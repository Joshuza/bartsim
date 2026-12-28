// Packs a model's picture smaller for the web (optimize-models.mjs calls it). The station lightmaps were
// 78 of the 220 MB a trip down the whole Red Line downloaded, before this.
//
// A PNG is packed as WebP without any loss. A JPEG is packed as AVIF, which loses a little more, so the result
// is measured against the JPEG: the lowest quality is used where 99 of 100 patches of 8 by 8 pixels keep their
// colour to within one of the screen's 255 steps (two for the street tiles' aerial ground and the stations' baked
// light, GROUND_STEPS below). The JPEG stays when none does or when nothing is saved.
// WebP was tried for these too: it stores colour at half the size, and at Ashby that showed as faint green and
// red blotches on the dark walls, though the picture as a whole measured the same.
//
// Before that, a large picture is stored at half its size where that changes almost nothing, which takes a quarter
// of its GPU memory: stretched back as the GPU's linear filter does, 99 in 100 of its pixels must keep within
// HALF_STEPS[0] steps of 255 and 999 in 1000 within HALF_STEPS[1]. Smooth baked light and the tunnel kit's normal maps
// pass. The stations' lightmaps carry the tiles' joints and the posters, and change by 8 to 15 steps on 1 pixel in 100,
// so they keep their size. Further off the GPU reads a smaller copy of
// either (its mipmaps), so only a close look can tell.
import sharp from 'sharp';

export const HALF_STEPS = [4, 8];
const HALF_SHARES = [0.99, 0.999];
const HALF_FROM_PX = 1024; // only pictures at least this long on a side: smaller ones save too little to be worth a change
export const PATCH_STEPS = 1;
const PATCH_SHARE = 0.99;
const PATCH = 8; // pixels along a patch's side
const QUALITIES = [85, 90, 94];
/** Written beside each copy in optimized.json: change it when the packing changes, and the copies are made again. */
export const PICTURES = `avif, patches within ${PATCH_STEPS} step; half size where pixels keep within ${HALF_STEPS.join('/')} steps`;
// The street tiles' ground is an aerial photo, saved as a JPEG at quality 82 (pipeline/red_line_ground.py photo()), and
// is seen from the cab at a low angle through its mipmaps. Its patches may move by GROUND_STEPS: every tile tried took
// quality 65, 43% smaller than at the usual rule, with 99 in 100 pixels within 6 steps, and looked the same side by side
// at twice the size. The stations'
// baked light, smooth light and shade drawn over sharper colour pictures, takes this rule as well (optimize-models.mjs
// bakedLight).
const GROUND_QUALITIES = [55, 65, 75];
export const GROUND_STEPS = 2;
/** Written beside each street tile's and station's copy in optimized.json, as PICTURES is. */
export const GROUND_PICTURES = `ground photos: avif at ${GROUND_QUALITIES.join('/')}, patches within ${GROUND_STEPS} steps`;

const pixels = (bytes) => sharp(bytes).toColourspace('srgb').removeAlpha().raw().toBuffer({ resolveWithObject: true });

/** How far the colour of one patch moved: the largest change of its mean red, green or blue. */
function patchShift(a, b, width, left, top) {
  const sums = [0, 0, 0];
  for (let y = top; y < top + PATCH; y++) {
    for (let x = left; x < left + PATCH; x++) {
      const at = (y * width + x) * 3;
      for (let c = 0; c < 3; c++) sums[c] += a[at + c] - b[at + c];
    }
  }
  return Math.max(...sums.map(Math.abs)) / PATCH ** 2;
}

/** The shift that PATCH_SHARE of the patches stay within, in steps of 255. Pixels are red, green, blue in rows. */
export function patchSteps(a, b, width) {
  const height = a.length / 3 / width;
  const shifts = [];
  for (let top = 0; top + PATCH <= height; top += PATCH) {
    for (let left = 0; left + PATCH <= width; left += PATCH) shifts.push(patchShift(a, b, width, left, top));
  }
  shifts.sort((x, y) => x - y);
  return shifts[Math.floor(shifts.length * PATCH_SHARE)] ?? Infinity; // a picture smaller than a patch is left alone
}

/**
 * How far the pixels moved, as the steps of 255 that each share of them (HALF_SHARES) stays within: the largest
 * change of a pixel's channels. a and b hold `channels` values a pixel, in rows.
 */
export function pixelSteps(a, b, channels) {
  const counts = new Uint32Array(256);
  for (let i = 0; i < a.length; i += channels) {
    let most = 0;
    for (let c = 0; c < channels; c++) most = Math.max(most, Math.abs(a[i + c] - b[i + c]));
    counts[most] += 1;
  }
  const total = a.length / channels;
  return HALF_SHARES.map((share) => {
    let seen = 0;
    return counts.findIndex((n) => (seen += n) >= share * total);
  });
}

/** Each 2 by 2 block of pixels as one, their mean: how the GPU makes a picture's next smaller copy (its mipmap). */
export function halve(data, width, height, channels) {
  const w = width / 2;
  const out = Buffer.alloc((data.length / 4) | 0);
  for (let y = 0; y < height / 2; y++) {
    for (let x = 0; x < w; x++) {
      for (let c = 0; c < channels; c++) {
        const at = (2 * y * width + 2 * x) * channels + c;
        const sum = data[at] + data[at + channels] + data[at + width * channels] + data[at + (width + 1) * channels];
        out[(y * w + x) * channels + c] = Math.round(sum / 4);
      }
    }
  }
  return out;
}

/** A half-size picture stretched back to full size as the GPU's linear filter reads it, pixel centre to pixel centre. */
export function stretch(small, width, height, channels) {
  const [w, h] = [width / 2, height / 2];
  const out = Buffer.alloc(width * height * channels);
  // a full pixel x lies at x / 2 - 0.25 in the half picture: 3/4 of its nearer pixel and 1/4 of the next one out
  const taps = (x, n) => (x % 2 ? [(x - 1) / 2, Math.min((x + 1) / 2, n - 1)] : [x / 2, Math.max(x / 2 - 1, 0)]);
  for (let y = 0; y < height; y++) {
    const [y0, y1] = taps(y, h);
    for (let x = 0; x < width; x++) {
      const [x0, x1] = taps(x, w);
      for (let c = 0; c < channels; c++) {
        const at = (yy, xx) => small[(yy * w + xx) * channels + c]; // Known limit: clamped at the edges, where a tiling texture repeats; only the outermost row and column differ
        const row0 = 0.75 * at(y0, x0) + 0.25 * at(y0, x1);
        const row1 = 0.75 * at(y1, x0) + 0.25 * at(y1, x1);
        out[(y * width + x) * channels + c] = Math.round(0.75 * row0 + 0.25 * row1);
      }
    }
  }
  return out;
}

/** The picture at half its size as raw pixels with its size, or null where that would show or saves too little. */
export async function halfSize(image) {
  const { data, info } = await sharp(image).toColourspace('srgb').raw().toBuffer({ resolveWithObject: true });
  const { width, height, channels } = info;
  if (Math.max(width, height) < HALF_FROM_PX || width % 2 || height % 2) return null;
  // a cut-out (leaves, a fence) keeps its size: averaging bleeds the clear parts' colour into the edge, and the cut moves
  if (channels === 4 && data.some((v, i) => i % 4 === 3 && v < 255)) return null;
  const small = halve(data, width, height, channels);
  const steps = pixelSteps(data, stretch(small, width, height, channels), channels);
  return steps.every((s, i) => s <= HALF_STEPS[i]) ? { data: small, raw: { width: width / 2, height: height / 2, channels } } : null;
}

async function packPng(image) {
  const packed = await sharp(image).webp({ lossless: true, exact: true, effort: 6 }).toBuffer();
  return packed.length < image.length ? { bytes: new Uint8Array(packed), mimeType: 'image/webp' } : null;
}

async function packJpeg(image, ground) {
  const { data: before, info } = await pixels(image);
  for (const quality of ground ? GROUND_QUALITIES : QUALITIES) {
    const packed = await sharp(image).avif({ quality, chromaSubsampling: '4:4:4', effort: 4 }).toBuffer();
    if (packed.length >= image.length) return null;
    if (patchSteps(before, (await pixels(packed)).data, info.width) <= (ground ? GROUND_STEPS : PATCH_STEPS)) return { bytes: new Uint8Array(packed), mimeType: 'image/avif' };
  }
  return null;
}

/**
 * The picture packed smaller, or null where it is better left as it is.
 * @param {{mayHalve?: boolean, ground?: boolean}} [options] mayHalve: the sim does not draw into this picture, so it may
 *   be stored at half size; ground: a street tile's aerial photo of the ground, which takes GROUND_STEPS
 * @returns {Promise<{bytes: Uint8Array, mimeType: string} | null>}
 */
export async function webPicture(image, mimeType, { mayHalve = false, ground = false } = {}) {
  if (!image) return null;
  const half = mayHalve && ['image/png', 'image/jpeg'].includes(mimeType) ? await halfSize(image) : null;
  if (half) {
    const lossless = await sharp(half.data, { raw: half.raw }).png().toBuffer();
    if (mimeType === 'image/jpeg') {
      const packed = await packJpeg(lossless, ground);
      if (packed) return packed;
    }
    const webp = await sharp(lossless).webp({ lossless: true, exact: true, effort: 6 }).toBuffer();
    return { bytes: new Uint8Array(webp), mimeType: 'image/webp' };
  }
  if (mimeType === 'image/png') return packPng(image);
  if (mimeType === 'image/jpeg') return packJpeg(image, ground);
  return null;
}
