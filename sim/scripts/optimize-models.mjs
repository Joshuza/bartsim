// Writes a smaller copy of every model the sim loads, next to the model:
// assets/sf/track.glb gets assets/sf/track.web.glb, and so on. The sim loads
// the copy when it is up to date and the plain file otherwise (see "Optimized
// models" in sim/README.md for why).
//
// Reads:  assets/sf/models.json (the track, tunnels, stations, terrain) and
//         every .glb in assets/train, assets/landmarks and assets/people,
//         and road_vehicles.glb and street_lamp.glb in assets/sf
// Writes: name.web.glb next to each model; assets/textures/, the images that
//         two or more models share, each stored once; and assets/optimized.json,
//         which lists each copy with the size and date of the file it was made
//         from, so the sim can tell when a model has been exported again since.
//
//   cd sim && npm run optimize            only models that changed since their copy
//   npm run optimize -- --force           all of them
//   npm run optimize -- --check           the self-check only
//   BARTSIM_ASSETS=/path/ npm run optimize   on a copy of assets/ instead, to try a change
//
// AT_ONCE models are worked on together, and each different picture is packed once however many models use
// it (2,431 uses of 601 pictures when counted), then kept in data/cache/pictures for the next run. The
// index is written as the work goes on, so a run that is stopped carries on from there.
//
// What changes in the copy: the geometry is compressed with meshoptimizer
// (EXT_meshopt_compression) after its numbers are rounded to a fine grid
// (KHR_mesh_quantization): positions to 1/65535 of each mesh's largest side
// (3.8 mm on a 250 m piece of track, 0.6 mm in a station, 7.8 mm on a 500 m
// terrain tile; a mesh over 1.3 km long and the street tiles and
// freeways are kept finer, see GRID_MOST_M), normals to 8-bit directions, texture
// coordinates in 0..1 to 1/65535. Identical vertices, meshes and materials are
// merged, and texture coordinates no texture reads are dropped. Names, extras
// (s0, s1) and node layout are kept, so the sim finds the same objects.
// Texture coordinates outside 0..1 and the places of instanced copies stay floats
// there; meshoptFloats.mjs then puts them on fine grids too, so they pack smaller.
//
// Texture images are packed again (webPictures.mjs): a PNG as WebP without any loss, a JPEG as AVIF
// only as far as no patch of it changes colour, and a large one at half its size where that changes
// almost no pixel (the train's and the people's keep theirs). The street tiles' own aerial photos of the ground
// and the stations' baked light take a looser rule (webPictures.mjs GROUND_PICTURES). An image found byte for byte in
// two or more models (the tunnel kit's skins are in every tunnel file) is written
// once to assets/textures/<sha1>.avif or .webp and the copies point at it by URI, so the
// browser downloads it once and the sim uploads it to the GPU once (scene.js).
// KTX2 textures were tried and dropped.
//
// Each copy also gets a gzipped twin, name.web.glb.gz, where that saves at least
// GZIP_MIN_SAVING of it. Meshopt's output is built to be squeezed
// further: a track piece goes from 3.1 MB to 0.5 MB, and the Red Line's models
// from 270 MB to 149 MB, with nothing lost. A static host such as GitHub Pages
// sends a .glb as it is, so the browser unzips the twin itself (scene.js).
// Pictures are packed already, so a station, mostly lightmaps, gains a tenth.
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, statSync, unlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, relative, resolve } from 'node:path';
import { promisify } from 'node:util';
import { gzipSync } from 'node:zlib';
import { Document, Logger, Material, Node, NodeIO, PropertyType } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshGPUInstancing, EXTMeshoptCompression, EXTTextureAVIF, EXTTextureWebP, InstancedMesh, KHRMeshQuantization } from '@gltf-transform/extensions';
import { dedup, meshopt, prune, quantize, reorder, weld } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
import sharp from 'sharp';
import { GEOMETRY, packFloatViews } from './meshoptFloats.mjs';
import { NEAR_PICTURES, nearPictures } from './nearPictures.mjs';
import { GROUND_PICTURES, PICTURES, webPicture } from './webPictures.mjs';

const ASSETS = process.env.BARTSIM_ASSETS ? `${resolve(process.env.BARTSIM_ASSETS)}/` : new URL('../../assets/', import.meta.url).pathname;
const PACKED_DIR = new URL('../../data/cache/pictures/', import.meta.url).pathname; // safe to delete: it fills again
const INDEX = `${ASSETS}optimized.json`;
const SHARED_DIR = `${ASSETS}textures/`;
const WEB_SUFFIX = '.web.glb';
// How a copy's geometry is packed, kept in its index entry so that a change to it remakes the copies.
const GEOMETRY_RULE = `${GEOMETRY}; old instance data dropped`;
// Where faces of two materials in one plane are cut too: not in the streets, whose paint lies on the road and is lifted off it by the sim
// (streetPaint.js). The trains are not cut at all (WHOLE).
const BUILT = /^(sf\/(stations|tunnels)\/|sf\/tunnel|landmarks\/)/;
const FAR = /^sf\/(far_|ground_red\/(far_|water))/; // too far off to flicker, and slow to look through
// The cars' signs, trim and panels stand a millimetre or less before one another. The cut took the operator's handset keypad and the
// sign beside it, and opened slits in the older cars to the daylight outside.
const WHOLE = /^train\//;
// The rule of readCut for a model: change the words with pipeline/cut_overlaps.py, and its copy is made again.
const overlapsCut = (url) => (FAR.test(url) || WHOLE.test(url) ? 'none' : BUILT.test(url) ? 'any two materials, 1.5 mm, the front one stays' : 'same material, 1.5 mm, the front one stays');
const REPO = resolve(import.meta.dirname, '../..');

// Grid sizes, in bits. 16 is the most an integer attribute holds.
const QUANTIZE = { quantizePosition: 16, quantizeTexcoord: 16 };
// A mesh as long as the line would land on a coarse grid, in height too: the 15 km of freeway in Oakland stood on
// steps of 24 cm, so its decks and barriers came out wavy and the road sank into the ground in places.
// Where the steps would be larger than this, the positions stay as they are, to the nearest quarter of a millimetre.
const GRID_MOST_M = 0.02;
// The street tiles and the freeways are made of pieces that meet edge to edge. Each piece has a grid of its own, so
// points the pieces share came out up to 14 mm apart, and the road showed a thin bright crack at the joint.
const GRID_JOINED_M = 0.004;
// The letters on the stations' signs are cut-out shapes with strokes a centimetre wide: on steps of 3.6 mm the names
// at 12th St and 19th St came out jagged.
const GRID_LETTERS_M = 0.0015;
// The tunnels are pieces of 250 m that meet edge to edge too. Rounded each on a grid of its own, they left cracks of 1 to 3 mm at the
// joints that let the sky through. They all share one grid that lies still in the world, with steps as wide as before, and
// pipeline/stitch_joints.py gives the two sides of a joint the same corners. The same number stands there.
const GRID_WORLD_M = 1 / 256; // a power of two, so sums of steps are exact; 16 bits reach 256 m
const PARTS_OF_A_METRE = 4096; // a quarter of a millimetre; a power of two, so the rounded numbers end in zeros and pack small
const HASH_CHARS = 16; // of the sha1, as the shared image's file name
const EXTENSION = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/avif': 'avif' };
const GZIP_MIN_SAVING = 0.05; // a copy gets a gzipped twin only when it is at least this much smaller
const GZIP_SUFFIX = '.gz';
const AT_ONCE = 4; // models worked on together; each holds its pictures in memory, so more would fill it
const SAVE_EVERY_MS = 20_000; // how often the index is written while working

/** The web copy's path for a model path: sf/track.glb -> sf/track.web.glb. */
export const webName = (url) => url.replace(/\.glb$/, WEB_SUFFIX);

/** Model paths relative to assets/: the models.json entries, the train cars, the landmarks, then the people. */
function listModels() {
  const index = JSON.parse(readFileSync(`${ASSETS}sf/models.json`, 'utf8'));
  const fromIndex = index.models.map((m) => m.url).filter((url) => url.endsWith('.glb'));
  const inFolder = (folder) => readdirSync(ASSETS + folder)
    .filter((name) => name.endsWith('.glb') && !name.endsWith(WEB_SUFFIX))
    .map((name) => `${folder}/${name}`);
  // people.glb: 7.6 MB, 3.35 MB as a copy (its 96 clips compress with the meshes).
  // road_vehicles.glb: 3.7 MB, 0.8 MB as a copy; 16 vehicles in three grades each.
  return [...new Set([...fromIndex, ...inFolder('train'), ...inFolder('landmarks'), ...inFolder('people'), 'sf/road_vehicles.glb', 'sf/street_lamp.glb'])];
}

/** True when the copy is missing or older than its model. */
export function needsUpdate(sourceStat, webStat) {
  return !webStat || webStat.mtimeMs < sourceStat.mtimeMs;
}

/** When a model was written, in whole seconds, as a server's Last-Modified gives it (src/scene.js compares them). */
const sourceTime = (sourceStat) => Math.floor(sourceStat.mtimeMs / 1000);

const sha1 = (bytes) => createHash('sha1').update(bytes).digest('hex').slice(0, HASH_CHARS);

/** The GLB's JSON and binary chunks (glTF 2.0 spec, "Binary glTF Layout"). */
export function readGlb(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const jsonLength = view.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + jsonLength)));
  const binStart = 20 + jsonLength + 8;
  const bin = binStart <= bytes.byteLength ? bytes.subarray(binStart, binStart + view.getUint32(20 + jsonLength, true)) : new Uint8Array();
  return { json, bin };
}

/** A GLB from a JSON object and the binary chunk of another GLB, unchanged. */
export function writeGlb(json, bin) {
  const text = new TextEncoder().encode(JSON.stringify(json));
  const jsonChunk = new Uint8Array(Math.ceil(text.length / 4) * 4).fill(0x20); // padded with spaces
  jsonChunk.set(text);
  const binChunk = new Uint8Array(Math.ceil(bin.length / 4) * 4);
  binChunk.set(bin);
  const total = 12 + 8 + jsonChunk.length + (bin.length ? 8 + binChunk.length : 0);
  const out = new Uint8Array(total);
  const view = new DataView(out.buffer);
  view.setUint32(0, 0x46546c67, true); // "glTF"
  view.setUint32(4, 2, true);
  view.setUint32(8, total, true);
  view.setUint32(12, jsonChunk.length, true);
  view.setUint32(16, 0x4e4f534a, true); // "JSON"
  out.set(jsonChunk, 20);
  if (bin.length) {
    view.setUint32(20 + jsonChunk.length, binChunk.length, true);
    view.setUint32(24 + jsonChunk.length, 0x004e4942, true); // "BIN"
    out.set(binChunk, 28 + jsonChunk.length);
  }
  return out;
}

/** Write beside the target and rename, so a browser, or a run stopped half way, never leaves half a file. */
function writeWhole(path, bytes) {
  writeFileSync(`${path}.tmp`, bytes);
  renameSync(`${path}.tmp`, path);
}

const packing = new Map(); // hash -> the packed picture, as a promise, so two models wait for the same one

/** webPicture(), once for each different picture: from this run, or from an earlier one's cache. */
function packOnce(hash, image, mimeType, mayHalve, ground) {
  const key = `${hash}${mayHalve ? '' : '_full'}${ground ? '_ground' : ''}`;
  if (!packing.has(key)) packing.set(key, packOrRead(key, image, mimeType, mayHalve, ground));
  return packing.get(key);
}

async function packOrRead(key, image, mimeType, mayHalve, ground) {
  const name = `${PACKED_DIR}${sha1(ground ? `${PICTURES}; ${GROUND_PICTURES}` : PICTURES)}_${key}`;
  const kept = ['image/avif', 'image/webp'].find((type) => existsSync(`${name}.${EXTENSION[type]}`));
  if (kept) return { bytes: new Uint8Array(readFileSync(`${name}.${EXTENSION[kept]}`)), mimeType: kept };
  if (existsSync(`${name}.asis`)) return null; // tried before: better left as it is
  const packed = await webPicture(image, mimeType, { mayHalve, ground });
  writeWhole(packed ? `${name}.${EXTENSION[packed.mimeType]}` : `${name}.asis`, packed?.bytes ?? '');
  return packed;
}

/** The sha1 of every embedded image in a GLB file. */
function imageHashes(path) {
  const { json, bin } = readGlb(readFileSync(path));
  return (json.images ?? [])
    .filter((image) => image.bufferView !== undefined)
    .map((image) => {
      const view = json.bufferViews[image.bufferView];
      return sha1(bin.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength));
    });
}

/** Hashes of the images that appear in two or more of the models. */
export function sharedImages(hashesByModel) {
  const models = new Map();
  for (const hashes of hashesByModel) for (const hash of new Set(hashes)) models.set(hash, (models.get(hash) ?? 0) + 1);
  return new Set([...models].filter(([, count]) => count > 1).map(([hash]) => hash));
}

/**
 * True for a model whose vertex data must all stay: the train's cab screens are drawn on
 * a canvas (src/cabDisplays.js) through texture coordinates no material in the file reads,
 * and the people are skinned and coloured per vertex, which prune was not checked against.
 */
const texturedBySim = (url) => url.startsWith('train/') || url.startsWith('people/');

/** The tiles with the port's worn paving (pipeline/yard_paving.py): the ground photos' rule smeared its tyre marks and turned it green. */
const PORT_PAVING = /\/near_s(17500|18000|18500)\./;

/** A street tile, whose own picture is an aerial photo of the ground (webPictures.mjs GROUND_PICTURES). */
export const groundTile = (url) => url.startsWith('sf/ground_red/near_') && !PORT_PAVING.test(url);

/** A station's baked light: a picture of light and shade alone, named light_*, that a material holds as its glow map and
 * the sim draws as a light map over the colour pictures (src/textures.js bakedLightAsLightMap). It takes the ground photos'
 * rule too: Glen Park's and Montgomery's came to 1.0 and 1.1 MB from 1.9 and 2.8 and looked the same in the game. */
const bakedLight = (texture) => /^light_/.test(texture.getName()) && texture.listParents().some((parent) => parent instanceof Material && parent.getEmissiveTexture() === texture);

/** A model with pictures under the looser rule: its index entry names the rule, so that a change to it remakes the copy.
 * Of all the models, only the stations have baked light. */
const loosePictures = (url) => groundTile(url) || url.startsWith('sf/stations/');

/** The rule by which a model's tiling pictures are moved near zero (nearPictures.mjs): the stations, laid by the distance along the line. */
const nearRule = (url) => (url.startsWith('sf/stations/') ? NEAR_PICTURES : undefined);

/** The largest steps a model's points may be rounded to, in metres. */
export function gridMost(url) {
  if (url.startsWith('sf/stations/')) return GRID_LETTERS_M;
  if (url.startsWith('sf/tunnels/')) return GRID_WORLD_M;
  return /ground_red\/near|open_air\/freeway/.test(url) ? GRID_JOINED_M : GRID_MOST_M;
}

/** Whether a grid of QUANTIZE.quantizePosition bits over a mesh would have steps larger than most. */
export function tooLongToRound(document, most) {
  return document.getRoot().listMeshes().some((mesh) => mesh.listPrimitives().some((prim) => {
    const position = prim.getAttribute('POSITION');
    const [low, high] = [position.getMin([]), position.getMax([])];
    return Math.max(...high.map((v, axis) => v - low[axis])) / (2 ** QUANTIZE.quantizePosition - 1) > most;
  }));
}

/** What meshopt() does, but with the positions kept as full numbers. */
const meshoptKeepingPositions = () => async (document) => {
  const positions = document.getRoot().listMeshes().flatMap((mesh) => mesh.listPrimitives().map((prim) => prim.getAttribute('POSITION')));
  for (const position of new Set(positions)) position.setArray(position.getArray().map((v) => Math.round(v * PARTS_OF_A_METRE) / PARTS_OF_A_METRE));
  await packAllButPositions(document);
};

/** meshopt()'s steps for everything but the positions. */
const packAllButPositions = async (document) => {
  const pattern = /^(TEXCOORD|JOINTS|WEIGHTS|COLOR)(_\d+)?$/;
  await document.transform(reorder({ encoder: MeshoptEncoder, target: 'size' }), quantize({ ...QUANTIZE, pattern, patternTargets: pattern }));
  document.createExtension(EXTMeshoptCompression).setRequired(true).setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.FILTER });
};

/** Round every mesh to whole steps of one grid in the world, its node's place too: a point two pieces share stays one point. A mesh
 * too long for 16 bits takes steps twice as wide, or four times. For models whose nodes only move their mesh. */
export function roundOnWorldGrid(document) {
  const nodes = document.getRoot().listNodes().filter((node) => node.getMesh());
  const used = new Set();
  for (const node of nodes) {
    const plain = node.getRotation().join() === '0,0,0,1' && node.getScale().join() === '1,1,1' && !node.getParentNode() && !node.listExtensions().length;
    if (!plain || used.has(node.getMesh())) throw new Error(`${node.getName()}: only a mesh of its own that is moved and not turned can be rounded in the world`);
    used.add(node.getMesh());
    const place = node.getTranslation();
    const prims = node.getMesh().listPrimitives();
    const [lows, highs] = [prims.map((prim) => prim.getAttribute('POSITION').getMin([])), prims.map((prim) => prim.getAttribute('POSITION').getMax([]))];
    const [low, high] = [place.map((_, axis) => Math.min(...lows.map((v) => v[axis]))), place.map((_, axis) => Math.max(...highs.map((v) => v[axis])))];
    let step = GRID_WORLD_M;
    while (Math.max(...high.map((v, axis) => v - low[axis])) > step * (2 ** 16 - 4)) step *= 2;
    const middle = place.map((v, axis) => Math.round((v + (low[axis] + high[axis]) / 2) / step));
    const rounded = new Map(); // parts of a mesh may share their points
    for (const prim of prims) {
      const position = prim.getAttribute('POSITION');
      if (!rounded.has(position)) {
        const steps = Int16Array.from(position.getArray(), (v, i) => Math.round((v + place[i % 3]) / step) - middle[i % 3]);
        rounded.set(position, position.clone().setArray(steps).setNormalized(false));
      }
      prim.setAttribute('POSITION', rounded.get(position));
    }
    node.setTranslation(middle.map((v) => v * step)).setScale([step, step, step]);
  }
  document.createExtension(KHRMeshQuantization).setRequired(true);
}

/** What meshopt() does, for a model on the world's grid. */
const meshoptOnWorldGrid = () => async (document) => {
  roundOnWorldGrid(document);
  await packAllButPositions(document);
};

/** glTF-Transform's quantize gives an instanced mesh new instance data with the mesh's offset folded in, and leaves the old
 * data on a record no node holds, which the writer still wrote: 5.7 MB, gzipped, in 102 copies. */
const dropOldInstances = () => [
  (document) => {
    for (const accessor of document.getRoot().listAccessors()) {
      for (const holder of accessor.listParents()) {
        if (holder instanceof InstancedMesh && !holder.listParents().some((parent) => parent instanceof Node)) holder.dispose();
      }
    }
  },
  prune({ propertyTypes: [PropertyType.ACCESSOR], keepAttributes: true }),
];

/** The city's blocks far from the line, and the far world's houses and trees: steps of 10 cm do not show there, and full positions
 * would add 4 MB. The far world's ground and roads keep full positions: they meet the trackside tiles with 2 to 12 cm to spare. */
export const seenFromAfar = (url) => /^sf\/far_city\/|^sf\/far_world\/(houses|trees)_/.test(url);

/**
 * Pack a model's pictures, and move those other models use too out to assets/textures/.
 * Returns the path of each picture that left, or null for one that stays in the file.
 * mayHalve(hash) says whether the picture with that hash may be stored at half size (webPictures.mjs); ground, that the
 * model's own pictures are aerial photos of the ground. Baked light takes their rule as well. A shared picture is one file
 * for all its models, so it never does.
 */
async function packPictures(document, webPath, shared, mayHalve, ground) {
  const textures = document.getRoot().listTextures();
  return Promise.all(textures.map(async (texture) => {
    const image = texture.getImage();
    if (!image) return null;
    const hash = sha1(image); // of the picture as the model has it
    const packed = await packOnce(hash, image, texture.getMimeType(), mayHalve(hash), (ground || bakedLight(texture)) && !shared.has(hash));
    if (packed) {
      texture.setImage(packed.bytes).setMimeType(packed.mimeType);
      document.createExtension(packed.mimeType === 'image/avif' ? EXTTextureAVIF : EXTTextureWebP).setRequired(true);
    }
    const extension = EXTENSION[texture.getMimeType()];
    if (!shared.has(hash) || !extension) return null;
    const file = `${SHARED_DIR}${hash}.${extension}`;
    const bytes = texture.getImage();
    if (!existsSync(file) || statSync(file).size !== bytes.length) writeWhole(file, bytes);
    // A one-byte stand-in: glTF-Transform 4.5 misplaces image data when an image has none.
    texture.setImage(new Uint8Array(1));
    return relative(dirname(webPath), file);
  }));
}

/** What prune takes out of a model: data nothing reads. Pictures of one colour stay. glTF-Transform would turn them into a number on
 * the material, and where a station's baked light is even all over it is such a picture: SFO's stairs then glowed white. */
const UNUSED = { keepAttributes: false, keepLeaves: true, keepIndices: true, keepSolidTextures: true };

/** Read a model without the faces that lie in another of the same material, which flicker (pipeline/cut_overlaps.py). */
async function readCut(io, path, url) {
  if (overlapsCut(url) === 'none') return io.read(path);
  const cut = `${tmpdir()}/bartsim_cut_${process.pid}_${sha1(Buffer.from(path))}.glb`;
  try {
    await promisify(execFile)(`${REPO}/tools/lidar/.venv/bin/python`, [`${REPO}/pipeline/cut_overlaps.py`, '--write', ...(BUILT.test(url) ? ['--any'] : []), path, cut]);
    if (gridMost(url) !== GRID_WORLD_M) return await io.read(existsSync(cut) ? cut : path);
    // the cut leaves corners on one side of a tunnel's joint only: give the other side the same ones, so both round alike
    await promisify(execFile)(`${REPO}/tools/lidar/.venv/bin/python`, [`${REPO}/pipeline/stitch_joints.py`, existsSync(cut) ? cut : path, cut]);
    return await io.read(cut);
  } finally {
    if (existsSync(cut)) unlinkSync(cut);
  }
}

async function optimize(io, url, webPath, shared, drawnBySim) {
  const document = await readCut(io, ASSETS + url, url);
  await document.transform(
    // keepUniqueNames: a material or mesh with its own name stays its own,
    // in case code looks it up by name (a cab display, a sign).
    dedup({ keepUniqueNames: true }),
    weld(),
    ...(nearRule(url) ? [nearPictures()] : []),
    // Texture coordinates no texture reads (a second UV set on an untextured
    // surface): 0.27 of 1.21 MB of Montgomery St's compressed geometry.
    // keepLeaves keeps empty named nodes the sim may look up.
    ...(texturedBySim(url) ? [] : [prune(UNUSED)]),
    gridMost(url) === GRID_WORLD_M ? meshoptOnWorldGrid() : tooLongToRound(document, gridMost(url)) && !seenFromAfar(url) ? meshoptKeepingPositions() : meshopt({ encoder: MeshoptEncoder, level: 'high', ...QUANTIZE }),
    ...dropOldInstances(),
  );
  // the train's and the people's pictures keep their size: the sim draws into some of them by the pixel (carNumbers.js,
  // trainSigns.js). So does a picture another model shares with them, as both point at the one file in assets/textures/.
  const uris = await packPictures(document, webPath, shared, (hash) => !texturedBySim(url) && !drawnBySim.has(hash), groundTile(url));
  const written = readGlb(await io.writeBinary(document));
  const { json, bin } = texturedBySim(url) ? written : packFloatViews(written);
  uris.forEach((uri, i) => {
    if (!uri) return;
    delete json.images[i].bufferView; // the stand-in's view stays, unused (allowed by the spec)
    json.images[i].uri = uri;
  });
  const bytes = writeGlb(json, bin);
  writeWhole(webPath, bytes);
  return { webBytes: bytes.length, textures: uris.filter(Boolean).map((uri) => uri.split('/').pop()) };
}

/**
 * Write or refresh the gzipped twin of a copy, or remove it where gzip saves too little.
 * Returns the twin's size, or null when there is none.
 */
function gzipTwin(webPath) {
  const twin = webPath + GZIP_SUFFIX;
  const web = statSync(webPath);
  if (existsSync(twin) && statSync(twin).mtimeMs >= web.mtimeMs) return statSync(twin).size;
  const packed = gzipSync(readFileSync(webPath), { level: 9 });
  if (packed.length > web.size * (1 - GZIP_MIN_SAVING)) {
    if (existsSync(twin)) unlinkSync(twin);
    return null;
  }
  writeWhole(twin, packed);
  return packed.length;
}

/** Whether a model's copy was made from the file as it is now, with the packing as it is now. */
function upToDate(entry, source, web, url) {
  return !needsUpdate(source, web) && (entry?.gridM ?? GRID_MOST_M) === gridMost(url) && entry?.sourceBytes === source.size && entry.sourceTime === sourceTime(source) && entry.pictures === PICTURES && entry.geometry === GEOMETRY_RULE && entry.overlaps === overlapsCut(url) && entry.near === nearRule(url) && entry.ground === (loosePictures(url) ? GROUND_PICTURES : undefined);
}

/** Make one model's copy and its gzipped twin, and return its line in the index. */
async function makeCopy(io, url, shared, drawnBySim) {
  const started = performance.now();
  const source = statSync(ASSETS + url);
  const webPath = ASSETS + webName(url);
  const { webBytes, textures } = await optimize(io, url, webPath, shared, drawnBySim);
  const gzBytes = gzipTwin(webPath);
  const seconds = ((performance.now() - started) / 1000).toFixed(1);
  console.log(`${url}: ${(source.size / 1e6).toFixed(1)} MB -> ${(webBytes / 1e6).toFixed(1)} MB and ${textures.length} shared images in ${seconds} s`);
  return { url: webName(url), sourceBytes: source.size, sourceTime: sourceTime(source), pictures: PICTURES, ...(loosePictures(url) && { ground: GROUND_PICTURES }), geometry: GEOMETRY_RULE, overlaps: overlapsCut(url), ...(nearRule(url) && { near: nearRule(url) }), gridM: gridMost(url), webBytes, textures, ...(gzBytes && { gzBytes }) };
}

/** Run work on every item, AT_ONCE at a time. */
async function inTurns(items, work) {
  const queue = [...items];
  await Promise.all(Array.from({ length: AT_ONCE }, async () => {
    while (queue.length) await work(queue.shift());
  }));
}

/** Write the index for the copies made so far. Returns the shared images they use, and their size together. */
function saveIndex(urls, files) {
  const listed = Object.fromEntries(urls.filter((url) => files[url]).map((url) => [url, files[url]]));
  const used = new Set(Object.values(listed).flatMap((f) => f.textures ?? []).filter((name) => existsSync(SHARED_DIR + name)));
  // Each shared image's size, so the loading bar knows the whole download before it starts (ui/loading.js).
  const imageBytes = Object.fromEntries([...used].sort().map((name) => [name, statSync(SHARED_DIR + name).size]));
  writeWhole(INDEX, `${JSON.stringify({ about: 'Written by sim/scripts/optimize-models.mjs. See "Optimized models" in sim/README.md.', files: listed, imageBytes }, null, 1)}\n`);
  return { used, sharedBytes: Object.values(imageBytes).reduce((sum, size) => sum + size, 0) };
}

const readIndex = () => (existsSync(INDEX) ? JSON.parse(readFileSync(INDEX, 'utf8')).files : {});

/** The index as it is now with this run's own lines put in (null: no copy). Several runs work side by side, each on its own models,
 * so a run must not write back the lines it read when it began. */
function withOwnLines(now, own) {
  return Object.fromEntries(Object.entries({ ...now, ...own }).filter(([, line]) => line));
}

async function main(force) {
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  const io = new NodeIO()
    .setLogger(new Logger(Logger.Verbosity.ERROR))
    .registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
  mkdirSync(SHARED_DIR, { recursive: true });
  mkdirSync(PACKED_DIR, { recursive: true });

  const urls = listModels().filter((url) => existsSync(ASSETS + url));
  const hashesOf = (url) => {
    try {
      return imageHashes(ASSETS + url);
    } catch {
      return []; // half written: making its copy fails too, and that is where it is told
    }
  };
  const shared = sharedImages(urls.map(hashesOf));
  const drawnBySim = new Set(urls.filter(texturedBySim).flatMap(hashesOf)); // pictures that keep their size wherever they are
  const previous = readIndex();
  const own = {}; // the lines of the models this run has made; a model not reached yet keeps its line
  const only = process.env.ONLY; // ONLY=train/legacy_c_car: copies of the models with that in their path alone
  const todo = urls.filter((url) => {
    if (only && !url.includes(only)) return false;
    const webPath = ASSETS + webName(url);
    return force || !upToDate(previous[url], statSync(ASSETS + url), existsSync(webPath) ? statSync(webPath) : null, url);
  });
  let savedAt = Date.now();
  const failed = [];
  const make = async (url) => {
    try {
      own[url] = await makeCopy(io, url, shared, drawnBySim);
    } catch (error) {
      // Most often a model another script is still writing, so it gets a second try at the end. Until it has
      // a copy the sim loads the plain file, and build-site.mjs will not build the site.
      own[url] = null;
      failed.push(url);
      console.error(`${url}: not optimized (${error.message})`);
    }
    if (Date.now() - savedAt < SAVE_EVERY_MS) return;
    saveIndex(urls, withOwnLines(readIndex(), own));
    savedAt = Date.now();
  };
  await inTurns(todo, make);
  await inTurns(failed.splice(0), make);
  const files = withOwnLines(readIndex(), own);
  const { used, sharedBytes } = saveIndex(urls, files);
  if (!only) for (const name of readdirSync(SHARED_DIR)) if (!used.has(name)) unlinkSync(SHARED_DIR + name); // no copy points at it any more; a run beside this one may have just written it, so only a full run clears
  if (failed.length) process.exitCode = 1;
  console.log(`made ${todo.length - failed.length} copies, ${failed.length} failed; wrote ${INDEX} with ${Object.keys(files).length} copies and ${used.size} shared images (${(sharedBytes / 1e6).toFixed(1)} MB)`);
}

async function check() {
  const assert = (ok, what) => {
    if (!ok) throw new Error(`self-check failed: ${what}`);
  };
  assert(webName('sf/stations/montgomery.glb') === 'sf/stations/montgomery.web.glb', 'web name');
  const lines = withOwnLines({ a: 'theirs, new', b: 'old', c: 'old' }, { b: 'mine', c: null });
  assert(lines.a === 'theirs, new' && lines.b === 'mine' && !('c' in lines), 'a run keeps the lines another run wrote meanwhile');
  assert(needsUpdate({ mtimeMs: 2 }, null), 'missing copy is rebuilt');
  assert(needsUpdate({ mtimeMs: 2 }, { mtimeMs: 1 }), 'older copy is rebuilt');
  assert(!needsUpdate({ mtimeMs: 1 }, { mtimeMs: 2 }), 'newer copy is kept');
  assert(gridMost('sf/ground_red/near_s23000.glb') === GRID_JOINED_M && gridMost('sf/open_air/freeway_red_north.glb') === GRID_JOINED_M, 'pieces of road that meet share a fine grid');
  assert(gridMost('sf/stations/red_19th_street_oakland.glb') === GRID_LETTERS_M, 'letters on signs keep their shape');
  assert(gridMost('sf/open_air/red_north_s25000.glb') === GRID_MOST_M, 'houses may be rounded more');
  assert(!groundTile('sf/ground_red/near_s18000.glb') && groundTile('sf/ground_red/near_s19000.glb'), 'the port\'s paving takes the stricter rule');
  assert(groundTile('sf/ground_red/near_s23000.glb') && !groundTile('sf/ground_red/far_north.glb'), 'only the street tiles take the ground photos rule');
  assert(loosePictures('sf/stations/glen_park.glb') && !loosePictures('sf/open_air/red_north_s25000.glb'), 'the stations and the street tiles name the looser rule');
  assert(['sf/far_city/city_s21000.glb', 'sf/far_world/houses_inner_21000.glb', 'sf/far_world/trees_far_outer_24000.glb'].every(seenFromAfar), 'the far city and the far houses and trees take 10 cm steps');
  assert(!['sf/far_world/ground_21000.glb', 'sf/far_world/roads_inner_21000.glb', 'sf/far_world/far_strip_17000.glb', 'sf/ground_red/near_s23000.glb', 'sf/open_air/red_north_s25000.glb'].some(seenFromAfar), 'ground and roads that meet the trackside tiles keep full precision');
  const both = sharedImages([['a', 'b', 'b'], ['b', 'c'], ['d']]);
  assert(both.has('b') && !both.has('a') && both.size === 1, 'an image is shared only when two models have it');
  const glb = writeGlb({ asset: { version: '2.0' }, images: [{ uri: 'x.jpg' }] }, new Uint8Array([1, 2, 3, 4, 5]));
  const back = readGlb(glb);
  assert(glb.length % 4 === 0 && back.json.images[0].uri === 'x.jpg' && back.bin.length === 8 && back.bin[4] === 5, 'a GLB reads back as written');
  const tiny = new Document().setLogger(new Logger(Logger.Verbosity.WARN)); // one triangle placed twice
  const translation = tiny.createAccessor().setType('VEC3').setArray(new Float32Array([0, 0, 0, 5, 0, 0]));
  const batch = tiny.createExtension(EXTMeshGPUInstancing).createInstancedMesh().setAttribute('TRANSLATION', translation);
  const position = tiny.createAccessor().setType('VEC3').setArray(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0]));
  const mesh = tiny.createMesh().addPrimitive(tiny.createPrimitive().setAttribute('POSITION', position));
  tiny.createScene().addChild(tiny.createNode().setMesh(mesh).setExtension('EXT_mesh_gpu_instancing', batch));
  await tiny.transform(quantize(QUANTIZE), ...dropOldInstances());
  assert(translation.isDisposed() && tiny.getRoot().listAccessors().length === 3, 'instance data that quantize replaced is dropped');
  const lit = new Document();
  const [light, colour, sign] = ['light_s02150_s02180', 'light_s1', 'window'].map((name) => lit.createTexture(name));
  lit.createMaterial().setEmissiveTexture(light).setBaseColorTexture(colour);
  lit.createMaterial().setEmissiveTexture(sign);
  assert(bakedLight(light) && !bakedLight(colour) && !bakedLight(sign), 'only glow maps named light_ are baked light');
  const even = new Document();
  const white = await sharp({ create: { width: 8, height: 8, channels: 3, background: 'white' } }).png().toBuffer();
  const evenLight = even.createTexture('light_even').setImage(white).setMimeType('image/png');
  const stairs = even.createMaterial().setEmissiveTexture(evenLight).setEmissiveFactor([1, 1, 1]);
  const corners = even.createPrimitive().setMaterial(stairs)
    .setAttribute('POSITION', even.createAccessor().setType('VEC3').setArray(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0])))
    .setAttribute('TEXCOORD_0', even.createAccessor().setType('VEC2').setArray(new Float32Array([0, 0, 1, 0, 0, 1])));
  even.createScene().addChild(even.createNode().setMesh(even.createMesh().addPrimitive(corners)));
  await even.transform(prune(UNUSED));
  assert(stairs.getEmissiveTexture() === evenLight, 'baked light of one colour stays a picture');
  console.log('self-check passed');
}

const unknown = process.argv.slice(2).find((option) => !['--check', '--force'].includes(option));
if (unknown) { // --help once set it to work on every model
  console.error(`${unknown} is no option. Usage: npm run optimize [-- --force | --check]. Nothing was changed.`);
  process.exit(1);
}
if (process.argv.includes('--check')) await check();
else await main(process.argv.includes('--force'));
