// Packs one picture into GPU blocks away from the page's own thread (compressPictures.js asks; blockFit.js packs, in
// ASTC 4x4 (astc.js) or BC7 (bc7.js), whichever the GPU reads). Gets { job, bitmap, format }, reads the bitmap's
// pixels through an offscreen canvas, and answers { job, levels, within4, within8 } with the blocks of every mipmap
// level, or levels null when the picture has see-through pixels or would change too much (blockFit.js LOOKS_SAME).
// A failure answers { job, error }.
import { ASTC } from './astc.js';
import { BC7 } from './bc7.js';
import { packPicture } from './blockFit.js';

const FORMATS = { astc: ASTC, bc7: BC7 };

self.onmessage = ({ data: { job, bitmap, format } }) => {
  try {
    const { width, height } = bitmap;
    const canvas = new OffscreenCanvas(width, height);
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(bitmap, 0, 0);
    bitmap.close();
    const rgba = context.getImageData(0, 0, width, height).data;
    for (let i = 3; i < rgba.length; i += 4) if (rgba[i] !== 255) return self.postMessage({ job, levels: null }); // both formats are packed opaque only
    const result = packPicture(rgba, width, height, FORMATS[format]);
    self.postMessage({ job, ...result }, result.levels ? result.levels.map((level) => level.data.buffer) : []);
  } catch (error) {
    self.postMessage({ job, error: String(error) });
  }
};
