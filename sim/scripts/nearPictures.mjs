// Moves a tiling picture's coordinates near zero, for the optimizer (optimize-models.mjs). The station builders lay a floor's
// or a wall's picture by the distance along the line, so 12th St's floor tiles lay 73,730 pictures from zero. A graphics card
// reckons in 32-bit floats, whose steps are 1/128 there: 5 pixels of that picture, so its 2-pixel joints broke into dashes.
// A picture that repeats looks the same moved by whole widths, so every connected piece of a surface moves by its own whole number.
import { TextureInfo } from '@gltf-transform/core';

/** Written beside each copy in optimized.json: change it when the rule changes. */
export const NEAR_PICTURES = 'tiling pictures within 256 of zero where their pieces allow';
const FAR = 256; // under this a float's steps are finer than a thirtieth of a pixel on a 1024 px picture
const { REPEAT, MIRRORED_REPEAT } = TextureInfo.WrapMode;

/** By what whole number the coordinates of set `set` may move: 1, 2 where a picture is mirrored, or 0 for not at all. */
function stepOf(material, set) {
  const slots = [
    [material.getBaseColorTexture(), material.getBaseColorTextureInfo()],
    [material.getEmissiveTexture(), material.getEmissiveTextureInfo()],
    [material.getNormalTexture(), material.getNormalTextureInfo()],
    [material.getOcclusionTexture(), material.getOcclusionTextureInfo()],
    [material.getMetallicRoughnessTexture(), material.getMetallicRoughnessTextureInfo()],
  ];
  const infos = slots.filter(([texture, info]) => texture && info.getTexCoord() === set).map(([, info]) => info);
  if (!infos.length || material.listExtensions().some((e) => e.extensionName.includes('texture'))) return 0;
  let step = 1;
  for (const info of infos) {
    if (info.listExtensions().length) return 0; // a picture turned or scaled on its own
    for (const wrap of [info.getWrapS(), info.getWrapT()]) {
      if (wrap === MIRRORED_REPEAT) step = 2;
      else if (wrap !== REPEAT) return 0;
    }
  }
  return step;
}

/** For each corner, the first corner of the connected piece it belongs to. */
function piecesOf(indices, count) {
  const parent = Uint32Array.from({ length: count }, (_, i) => i);
  const top = (i) => {
    while (parent[i] !== i) i = parent[i] = parent[parent[i]];
    return i;
  };
  for (let t = 0; t + 2 < indices.length; t += 3) {
    const a = top(indices[t]);
    parent[top(indices[t + 1])] = a;
    parent[top(indices[t + 2])] = a;
  }
  return parent.map((_, i) => top(i));
}

/** The coordinates with every piece moved by whole pictures to begin near zero. */
function moved(uv, pieces, step) {
  const low = new Map();
  pieces.forEach((piece, i) => {
    const at = low.get(piece) ?? low.set(piece, [Infinity, Infinity]).get(piece);
    at[0] = Math.min(at[0], uv[2 * i]);
    at[1] = Math.min(at[1], uv[2 * i + 1]);
  });
  return uv.map((v, k) => v - Math.floor(low.get(pieces[k >> 1])[k & 1] / step) * step);
}

/** A glTF-Transform step; run it after weld(), so that a surface's corners are shared and its pieces are whole. */
export const nearPictures = () => (document) => {
  for (const prim of document.getRoot().listMeshes().flatMap((mesh) => mesh.listPrimitives())) {
    const material = prim.getMaterial();
    const indices = prim.getIndices()?.getArray();
    if (!material || !indices || prim.getMode() !== 4) continue; // 4: triangles
    for (const semantic of prim.listSemantics().filter((s) => s.startsWith('TEXCOORD_'))) {
      const accessor = prim.getAttribute(semantic);
      const uv = accessor.getArray();
      if (!(uv instanceof Float32Array) || !uv.some((v) => Math.abs(v) > FAR)) continue;
      const step = stepOf(material, Number(semantic.split('_')[1]));
      if (step) prim.setAttribute(semantic, accessor.clone().setArray(moved(uv, piecesOf(indices, uv.length / 2), step))); // another surface may use the old numbers
    }
  }
};
