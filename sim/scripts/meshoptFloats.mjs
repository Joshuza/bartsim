// Packs the 32-bit float vertex data that meshopt leaves as it is, for the optimizer (optimize-models.mjs calls it on
// each copy). Two kinds stay floats there: texture coordinates outside 0..1, which every tiling texture has, because
// gltf-transform's quantize skips such a set (functions, getQuantizationSettings: "Skipping TEXCOORD; out of [0,1]
// range"); and the trees', poles' and other copies' places, turns and sizes (EXT_mesh_gpu_instancing), which it never
// quantizes. Unpacked they were 41 MB of the 242 MB the site's models sent.
//
// Each such bufferView goes through meshopt's EXPONENTIAL filter with one exponent for each component over the whole
// view, so every number lands on a fixed grid (STEPS below) and the view packs about a quarter smaller. The browser's
// meshopt decoder turns the numbers back into 32-bit floats before three.js sees them, so the loader and the sim read
// the same kind of data as before (EXT_meshopt_compression, "Filters":
// https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_meshopt_compression#filters).
// A float32 has 24 bits of precision, so where a view's numbers are large the grid is as fine as 24 bits allow.
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';

const FLOAT = 5126; // glTF componentType of a 32-bit float
const MOST_BITS = 24; // the filter keeps at most a float32's precision
/**
 * The grid each kind of number is rounded to, as the power of two of its step. Texture coordinates: 1/8192 of the
 * picture's width, a quarter of a pixel on a 2048 px picture, an eighth on 1024 px. Places: about a millimetre. Turns
 * (quaternion parts, -1 to 1): 1/32768, under a ten-thousandth of a radian. Sizes, around 1: 1/16384.
 */
export const STEPS = { texcoord: -13, translation: -10, rotation: -15, scale: -14 };
/** Written beside each copy in optimized.json, like webPictures.mjs PICTURES: change it when the packing changes. */
export const GEOMETRY = `float texture coordinates and instances on exponential grids ${Object.values(STEPS).join('/')}`;

/** What each accessor holds, for the kinds STEPS lists; any other use of an accessor makes it 'other'. */
function accessorKinds(json) {
  const kinds = new Map();
  const say = (accessor, kind) => accessor !== undefined && kinds.set(accessor, kinds.has(accessor) && kinds.get(accessor) !== kind ? 'other' : kind);
  for (const prim of (json.meshes ?? []).flatMap((mesh) => mesh.primitives)) {
    for (const [semantic, accessor] of Object.entries(prim.attributes)) say(accessor, semantic.startsWith('TEXCOORD_') ? 'texcoord' : 'other');
    say(prim.indices, 'other');
    for (const target of prim.targets ?? []) for (const accessor of Object.values(target)) say(accessor, 'other');
  }
  for (const node of json.nodes ?? []) {
    const attributes = node.extensions?.EXT_mesh_gpu_instancing?.attributes ?? {};
    for (const [name, accessor] of Object.entries(attributes)) say(accessor, { TRANSLATION: 'translation', ROTATION: 'rotation', SCALE: 'scale' }[name] ?? 'other');
  }
  for (const skin of json.skins ?? []) say(skin.inverseBindMatrices, 'other');
  for (const sampler of (json.animations ?? []).flatMap((animation) => animation.samplers)) [sampler.input, sampler.output].forEach((a) => say(a, 'other'));
  return kinds;
}

/** The finest grid (as a power of two) each meshopt view of float numbers may take, or none where a view holds anything else. */
function viewSteps(json) {
  const kinds = accessorKinds(json);
  const byView = new Map();
  (json.accessors ?? []).forEach((accessor, i) => {
    if (accessor.bufferView === undefined) return;
    const step = accessor.componentType === FLOAT && !accessor.sparse ? STEPS[kinds.get(i) ?? 'other'] : undefined;
    const before = byView.has(accessor.bufferView) ? byView.get(accessor.bufferView) : step;
    byView.set(accessor.bufferView, step === undefined || before === undefined ? undefined : Math.min(before, step));
  });
  return byView;
}

/**
 * The power of two just above the largest number, as meshopt counts it (optlog2), but never below 0: for a view of
 * numbers all under a half, meshopt then takes a finer grid than asked, never a coarser one. null for a number that
 * is not finite.
 */
export function topExponent(floats) {
  const words = new Uint32Array(floats.buffer, floats.byteOffset, floats.length);
  let top = 0;
  for (const word of words) {
    const exponent = (word >>> 23) & 0xff;
    if (exponent === 0xff) return null;
    if (word & 0x7fffffff) top = Math.max(top, exponent - 126);
  }
  return top;
}

/** One view's numbers on the grid 2^step: its new meshopt bytes, or null where that does not pack smaller. */
function filterView(packed, source, step) {
  const raw = new Uint8Array(packed.count * packed.byteStride);
  MeshoptDecoder.decodeGltfBuffer(raw, packed.count, packed.byteStride, source, 'ATTRIBUTES', 'NONE');
  const floats = new Float32Array(raw.buffer);
  const top = topExponent(floats);
  if (top === null) return null;
  const bits = Math.min(MOST_BITS, Math.max(1, top - step + 1));
  const filtered = MeshoptEncoder.encodeFilterExp(floats, packed.count, packed.byteStride, bits, 'SharedComponent');
  const encoded = MeshoptEncoder.encodeGltfBuffer(filtered, packed.count, packed.byteStride, 'ATTRIBUTES');
  if (encoded.length >= source.length) return null;
  const back = new Uint8Array(raw.length);
  MeshoptDecoder.decodeGltfBuffer(back, packed.count, packed.byteStride, encoded, 'ATTRIBUTES', 'EXPONENTIAL');
  const largestError = new Float32Array(back.buffer).reduce((most, v, i) => Math.max(most, Math.abs(v - floats[i])), 0);
  if (largestError > 2 ** (top - bits + 1)) throw new Error(`a filtered view came back ${largestError} off, more than its grid allows`);
  return encoded;
}

/** The binary chunk again with some views' bytes replaced, every view moved to its new place (4-byte aligned). */
function rebuildBin(json, bin, replaced) {
  const parts = [];
  json.bufferViews.forEach((view, index) => {
    const holder = view.extensions?.EXT_meshopt_compression ?? view; // what says where this view's bytes lie in the chunk
    if (holder.buffer === 0) parts.push({ holder, index, start: holder.byteOffset ?? 0 });
  });
  parts.sort((a, b) => a.start - b.start);
  const bytesOf = ({ holder, index, start }) => replaced.get(index) ?? bin.subarray(start, start + holder.byteLength);
  const align = (n) => Math.ceil(n / 4) * 4;
  const out = new Uint8Array(parts.reduce((end, part) => align(end) + bytesOf(part).length, 0));
  let at = 0;
  for (const part of parts) {
    const bytes = bytesOf(part);
    at = align(at);
    out.set(bytes, at);
    part.holder.byteOffset = at;
    part.holder.byteLength = bytes.length;
    at += bytes.length;
  }
  json.buffers[0].byteLength = out.length;
  return out;
}

/**
 * A meshopt-packed copy with its float texture coordinates and instance transforms on fixed grids (STEPS).
 * MeshoptEncoder.ready and MeshoptDecoder.ready must have resolved.
 * @param {{json: object, bin: Uint8Array}} glb the copy's JSON and binary chunk (optimize-models.mjs readGlb)
 * @returns {{json: object, bin: Uint8Array, views: number}} a new JSON and chunk, and how many views were packed
 */
export function packFloatViews({ json, bin }) {
  const out = structuredClone(json);
  const replaced = new Map();
  for (const [index, step] of viewSteps(out)) {
    const packed = out.bufferViews[index].extensions?.EXT_meshopt_compression;
    if (step === undefined || !packed || packed.buffer !== 0 || packed.mode !== 'ATTRIBUTES' || (packed.filter ?? 'NONE') !== 'NONE') continue;
    const encoded = filterView(packed, bin.subarray(packed.byteOffset ?? 0, (packed.byteOffset ?? 0) + packed.byteLength), step);
    if (!encoded) continue;
    replaced.set(index, encoded);
    packed.filter = 'EXPONENTIAL';
  }
  return replaced.size ? { json: out, bin: rebuildBin(out, bin, replaced), views: replaced.size } : { json, bin, views: 0 };
}
