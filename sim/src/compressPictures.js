// Off unless the address has ?pack=1 (packPicturesFor says why).
// Packs the big baked-light pictures of the stations and tunnels into GPU blocks once they have loaded, so each
// takes a quarter of the graphics memory it took. A station's eight 2048 x 2048 lightmaps held 171 MB as
// plain RGBA with their mipmaps; three stations are loaded at once downtown. The download does not change: the
// pictures still come as AVIF and WebP, and workers (packPictures.worker.js) pack them as the model loads.
//
// Only where it looks the same: a picture is packed when 99 in 100 of its pixels keep within 4 steps of 255 and
// 999 in 1000 within 8 (blockFit.js LOOKS_SAME), else it stays as it is. The blocks are ASTC 4x4 where the GPU
// reads it (Apple's chips, most phones; astc.js), else BC7 (Windows PCs; bc7.js), else the pictures stay plain.
//
// A picture several models share (one file the tunnels all read, textures.js shareTextures) is packed by the first
// model that brings it; the others take the same blocks and so the same GPU texture. The tunnels share 75 such
// pictures of 1024 or more: 348 MB plain with mipmaps when all are loaded, 127 MB packed, as 69 pass (ASTC, node
// trial of 12-18). Their blocks stay in memory too while any model draws them, a quarter of the plain size each.
//
// scene.js calls packPicturesFor once with the renderer, and compressPictures for each model it loads.
import * as THREE from 'three';
import { wayRead } from './textures.js';

const PACKED_FOLDERS = /^\/sf\/(stations|tunnels)\//; // their baked light is most of the memory; other folders hold busier pictures
const MIN_SIDE = 1024; // the smaller pictures are a small share of the memory and not worth the work
// Colour and light. Not normal maps: they hold directions, which a line of colours does not fit.
const PACKED_SLOTS = new Set(['map', 'emissiveMap', 'lightMap', 'aoMap', 'roughnessMap', 'metalnessMap']);
const MAX_WORKERS = 4;

let format = null; // 'astc', 'bc7', or null for none
const workers = [];
const waiting = new Map(); // job number -> its promise's resolve
let jobs = 0;

// The texture format three.js uploads each kind of block as (sRGB pictures as the sRGB variant).
const TEXTURE_FORMAT = { astc: THREE.RGBA_ASTC_4x4_Format, bc7: THREE.RGBA_BPTC_Format };

/** Which blocks this renderer's GPU reads; call once before compressPictures. @param {THREE.WebGLRenderer} renderer */
export function packPicturesFor(renderer) {
  const has = (name) => renderer.extensions.has(name);
  format = has('WEBGL_compressed_texture_astc') ? 'astc' : has('EXT_texture_compression_bptc') ? 'bc7' : null;
  const asked = new URLSearchParams(globalThis.location?.search).get('pack');
  if (asked === 'bc7' && has('EXT_texture_compression_bptc')) format = 'bc7'; // to see BC7 on a GPU that reads both
  else if (asked !== '1') format = null; // off: the graphics memory it saves goes to the page's own instead, and the ride is less even; ?pack=1 to try
}

// Workers with nothing to do are closed after this long. An idle worker keeps the pixels of its last pictures
// (16 MB each) until its own garbage collector runs, which in an idle worker may be never: with four kept
// open the page's process grew by up to 390 MB.
const IDLE_MS = 2000;
let idleTimer = 0;

function closeWorkers() {
  if (waiting.size) return;
  for (const worker of workers) worker.terminate();
  workers.length = 0;
}

// A picture that takes longer than this ends the packing for the session: the machine is too slow or too short of
// memory for it to pay, and a worker the browser has killed would otherwise hold the model's load for good.
// One 2048 x 2048 picture takes 0.4 to 1.1 s on an M5 and 3.6 s in node at background priority.
const JOB_LIMIT_MS = 30000;

/** Stop packing: every waiting picture stays plain and the workers are closed. */
function giveUp(why) {
  console.warn(`compressPictures: ${why}, so pictures stay plain`);
  format = null;
  for (const resolve of waiting.values()) resolve({ levels: null });
  waiting.clear();
  for (const worker of workers) worker.terminate();
  workers.length = 0;
}

/** Pack one bitmap in a worker. The bitmap is copied to the worker, so it is still whole if the packing fails. */
function pack(bitmap) {
  clearTimeout(idleTimer);
  if (workers.length < Math.min(MAX_WORKERS, Math.max(1, (navigator.hardwareConcurrency ?? 4) >> 1))) {
    const worker = new Worker(new URL('./packPictures.worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }) => {
      waiting.get(data.job)?.(data);
      waiting.delete(data.job);
      if (!waiting.size) idleTimer = setTimeout(closeWorkers, IDLE_MS);
    };
    worker.onerror = (event) => giveUp(`the packing worker failed (${event.message})`);
    worker.onmessageerror = () => giveUp('a packed picture could not be read');
    workers.push(worker);
  }
  const job = (jobs += 1);
  // A worker packs its pictures one by one, so the limit counts the pictures queued ahead of this one.
  const limitMs = JOB_LIMIT_MS * (1 + Math.floor(waiting.size / workers.length));
  return new Promise((resolve) => {
    const timer = setTimeout(() => waiting.has(job) && giveUp(`a picture took over ${JOB_LIMIT_MS / 1000} s`), limitMs);
    waiting.set(job, (data) => {
      clearTimeout(timer);
      resolve(data);
    });
    workers[job % workers.length].postMessage({ job, bitmap, format });
  });
}

// Shared pictures packed so far, by URI. The entry lives while any texture made from it does (held), so its blocks
// are there for a model that loads later and must send them again; once no model draws it, it may go.
const sharedPacks = new Map(); // uri -> WeakRef to { levels, source }
const packing = new Map(); // uri -> the packing under way, for a second model that asks meanwhile
const refused = new Set(); // uris whose picture would change too much packed
const held = new WeakMap(); // packed texture -> its shared entry

/** The packed levels and the Source to send them as for one of this model's pictures, or null to keep it plain. */
function packedFor(source, uri) {
  const packOwn = () =>
    pack(source.data).then(({ levels, error }) => {
      if (error) console.warn(`compressPictures: ${uri ?? 'a picture'} stays plain`, error);
      return levels ? { levels, source: new THREE.Source({ width: levels[0].width, height: levels[0].height }) } : null;
    });
  if (!uri) return packOwn();
  if (refused.has(uri)) return Promise.resolve(null);
  const known = sharedPacks.get(uri)?.deref();
  if (known) return Promise.resolve(known);
  if (!packing.has(uri)) {
    const done = packOwn().then((entry) => {
      packing.delete(uri);
      if (entry) sharedPacks.set(uri, new WeakRef(entry));
      else if (format) refused.add(uri);
      return entry;
    });
    packing.set(uri, done);
  }
  return packing.get(uri);
}

/**
 * A texture like `texture` (wrapping, filters, UV set, colour space) that reads the packed levels of `kind` from
 * `entry.source`. `copies` lists every copy of an own picture in this model: those that share the GPU texture it
 * sends need the blocks no more. A shared picture's copies keep them, as a model that loads later may send them.
 */
function packedCopy(texture, entry, copies, kind) {
  const { levels, source } = entry;
  const packed = new THREE.CompressedTexture(levels, levels[0].width, levels[0].height, TEXTURE_FORMAT[kind]);
  packed.source = source;
  for (const key of ['name', 'wrapS', 'wrapT', 'magFilter', 'minFilter', 'anisotropy', 'colorSpace', 'channel', 'rotation', 'matrixAutoUpdate'])
    packed[key] = texture[key];
  for (const key of ['offset', 'repeat', 'center', 'matrix']) packed[key].copy(texture[key]);
  packed.userData = { ...texture.userData };
  packed.needsUpdate = true;
  if (!copies) {
    held.set(packed, entry);
    return packed;
  }
  copies.push(packed);
  // three.js sends a Source once for all textures that share its GPU texture (those read the same way, textures.js
  // wayRead, compared when it is sent: models.js sets a light map's colour space after packing), and calls onUpdate
  // on the one it sent. A lost WebGL context is met by fetching the models again (game.js), which packs them again.
  packed.onUpdate = () => {
    for (const copy of copies) if (wayRead(copy) === wayRead(packed)) copy.mipmaps = [];
  };
  return packed;
}

/**
 * Pack the big pictures of one model of a station or tunnel. Call it before the model is drawn or prepared, and
 * before textures.js shareTextures.
 * @param {THREE.Object3D} root
 * @param {string} url the model's path from the site root ('/sf/stations/powell.glb')
 * @param {(texture: THREE.Texture) => string | undefined} uriOf the shared file a texture's picture came from, if any
 */
export async function compressPictures(root, url, uriOf) {
  const kind = format; // as asked of the workers, should packing stop meanwhile
  if (!kind || !PACKED_FOLDERS.test(url)) return;
  const uses = new Map(); // Source -> where it is read: { material, slot, texture }
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const material of [o.material].flat())
      for (const [slot, texture] of Object.entries(material)) {
        if (!texture?.isTexture) continue;
        if (!uses.has(texture.source)) uses.set(texture.source, []);
        uses.get(texture.source).push({ material, slot, texture });
      }
  });
  const wanted = [...uses].filter(([source, list]) => {
    const image = source.data;
    return (
      typeof ImageBitmap !== 'undefined' && image instanceof ImageBitmap && Math.max(image.width, image.height) >= MIN_SIDE &&
      // WebGL takes BC7 only with both sides a multiple of 4, else the picture draws black (EXT_texture_compression_bptc)
      (kind !== 'bc7' || (image.width % 4 === 0 && image.height % 4 === 0)) &&
      list.every(({ slot, texture }) => PACKED_SLOTS.has(slot) && !texture.isCompressedTexture)
    );
  });
  await Promise.all(
    wanted.map(async ([source, list]) => {
      const uri = uriOf(list[0].texture);
      const entry = await packedFor(source, uri);
      if (!entry) return;
      const copyOf = new Map(); // a texture read in several materials gets one packed copy
      const copies = uri ? null : [];
      for (const { material, slot, texture } of list) {
        if (!copyOf.has(texture)) copyOf.set(texture, packedCopy(texture, entry, copies, kind));
        material[slot] = copyOf.get(texture);
      }
      source.data.close(); // this model's own decoded copy: every use of it now reads the blocks
    }),
  );
}
