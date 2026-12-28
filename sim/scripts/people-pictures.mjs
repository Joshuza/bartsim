// Puts the people's picture into their model as AVIF, made from the lossless one. Blender writes it as WebP at quality 88,
// which keeps colour at half size: AVIF at this quality is nearer to the lossless picture and a quarter smaller.
// Run after blender/build_people_rocketbox.py or build_staff_rocketbox.py, before npm run optimize:
//   node scripts/people-pictures.mjs <model.glb> <people_atlas.png of the same build> <out.glb>
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';
import { readGlb } from './clearance.mjs';

const PICTURE = 'people_atlas';
const QUALITY = 75;
const FAR_OFF = 6; // the mean difference per channel, in steps of 255, past which the PNG is of another build (WebP is within 3)

const raw = (picture) => sharp(picture).ensureAlpha().raw().toBuffer({ resolveWithObject: true });

/** The mean difference of two pictures where the first is not see-through, in steps of 255; Infinity for another size. */
export function meanDifference(a, b) {
  if (a.info.width !== b.info.width || a.info.height !== b.info.height) return Infinity;
  let sum = 0;
  let count = 0;
  for (let i = 0; i < a.data.length; i += 4) {
    if (a.data[i + 3] < 8) continue;
    for (let c = 0; c < 3; c++) sum += Math.abs(a.data[i + c] - b.data[i + c]);
    count += 3;
  }
  return sum / Math.max(count, 1);
}

/** @param {{json: object, bin: Buffer}} glb @param {Uint8Array} avif @returns {{json: object, bin: Buffer}} the model with that picture, all else as it was */
export function withPicture({ json, bin }, avif) {
  const out = structuredClone(json);
  const image = out.images.findIndex(({ name }) => name === PICTURE);
  const view = out.images[image].bufferView;
  const parts = [];
  let at = 0;
  out.bufferViews = out.bufferViews.map((v, i) => {
    const bytes = i === view ? Buffer.from(avif) : bin.subarray(v.byteOffset ?? 0, (v.byteOffset ?? 0) + v.byteLength);
    const padded = Buffer.concat([bytes, Buffer.alloc((4 - (bytes.length % 4)) % 4)]);
    const moved = { ...v, byteOffset: at, byteLength: bytes.length };
    parts.push(padded);
    at += padded.length;
    return moved;
  });
  out.images[image].mimeType = 'image/avif';
  out.buffers = [{ ...out.buffers[0], byteLength: at }];
  out.textures = out.textures.map((t) => (t.extensions?.EXT_texture_webp?.source === image ? { ...t, extensions: { EXT_texture_avif: { source: image } } } : t));
  const swap = (list) => list?.map((name) => (name === 'EXT_texture_webp' ? 'EXT_texture_avif' : name));
  return { json: { ...out, extensionsUsed: swap(out.extensionsUsed), extensionsRequired: swap(out.extensionsRequired) }, bin: Buffer.concat(parts) };
}

/** The bytes of a GLB (glTF 2.0 spec, "Binary glTF Layout"). Not taken from optimize-models.mjs, which packs every model when it is imported. */
export function writeGlb(json, bin) {
  const text = Buffer.from(JSON.stringify(json));
  const chunk = (bytes, type, fill) => {
    const padded = Buffer.concat([bytes, Buffer.alloc((4 - (bytes.length % 4)) % 4, fill)]);
    const head = Buffer.alloc(8);
    head.writeUInt32LE(padded.length, 0);
    head.write(type, 4, 'latin1');
    return Buffer.concat([head, padded]);
  };
  const chunks = Buffer.concat([chunk(text, 'JSON', ' '), chunk(bin, 'BIN\0', 0)]);
  const head = Buffer.alloc(12);
  head.write('glTF', 0, 'latin1');
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(12 + chunks.length, 8);
  return Buffer.concat([head, chunks]);
}

async function main([model, png, to]) {
  if (!to) throw new Error('node scripts/people-pictures.mjs <model.glb> <people_atlas.png> <out.glb>');
  const glb = readGlb(model);
  const { bufferView, mimeType } = glb.json.images.find(({ name }) => name === PICTURE);
  const { byteOffset = 0, byteLength } = glb.json.bufferViews[bufferView];
  const off = meanDifference(await raw(png), await raw(glb.bin.subarray(byteOffset, byteOffset + byteLength)));
  if (off > FAR_OFF) throw new Error(`${png} is not the picture in ${model}: ${off.toFixed(1)} steps apart`);
  const avif = await sharp(png).avif({ quality: QUALITY, chromaSubsampling: '4:4:4', effort: 6 }).toBuffer();
  const { json, bin } = withPicture(glb, avif);
  writeFileSync(to, writeGlb(json, bin));
  console.log(`${to}: ${mimeType} ${byteLength} to image/avif ${avif.length} bytes, the PNG ${off.toFixed(2)} steps from the old one`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) await main(process.argv.slice(2));
