// South San Francisco's platform floor is not burnt white. Its bake burns it, a step after the bake mends it, and a new bake
// once went live without that step. Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

const MODEL = fileURLToPath(new URL(process.env.SSF_MODEL ?? '../../assets/sf/stations/red_south_san_francisco.glb', import.meta.url));
const BURNT = 250; // of 255
const MOST_BURNT = 0.01; // of the floor's area: 0.12 without the step
const MIDDLE = [[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]]; // places in a triangle, as weights of its corners

function open(path) {
  const raw = readFileSync(path);
  const length = raw.readUInt32LE(12);
  const doc = JSON.parse(raw.subarray(20, 20 + length).toString('utf8'));
  const bytes = (view) => { const v = doc.bufferViews[view]; const at = 28 + length + (v.byteOffset ?? 0); return raw.subarray(at, at + v.byteLength); };
  const numbers = (index) => {
    const a = doc.accessors[index];
    const wide = { SCALAR: 1, VEC2: 2, VEC3: 3 }[a.type];
    const [size, get] = { 5123: [2, 'readUInt16LE'], 5125: [4, 'readUInt32LE'], 5126: [4, 'readFloatLE'] }[a.componentType];
    const from = bytes(a.bufferView).subarray(a.byteOffset ?? 0);
    return Array.from({ length: a.count }, (_, i) => Array.from({ length: wide }, (__, k) => from[get]((i * wide + k) * size)));
  };
  return { doc, bytes, numbers };
}

/** The share of the platform floor's area whose baked light is pure white. */
async function burntShare(path) {
  const { doc, bytes, numbers } = open(path);
  const pictures = new Map();
  let [all, burnt] = [0, 0];
  for (const prim of doc.meshes.flatMap((m) => m.primitives)) {
    const material = doc.materials[prim.material];
    if (!material.name.startsWith('stn_ss_floor') || !material.emissiveTexture) continue;
    const { source } = doc.textures[material.emissiveTexture.index];
    if (!pictures.has(source)) pictures.set(source, await sharp(bytes(doc.images[source].bufferView)).removeAlpha().raw().toBuffer({ resolveWithObject: true }));
    const { data, info } = pictures.get(source);
    const [corners, places, order] = [prim.attributes.POSITION, prim.attributes.TEXCOORD_1, prim.indices].map(numbers);
    for (let i = 0; i < order.length; i += 3) {
      const three = [order[i][0], order[i + 1][0], order[i + 2][0]];
      const [a, b, c] = three.map((k) => corners[k]);
      const [u, v] = [b, c].map((p) => p.map((x, k) => x - a[k]));
      const across = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const size = Math.hypot(...across) / 2;
      if (across[1] < 1.8 * size) continue; // only faces one can stand on
      for (const w of MIDDLE) {
        const total = w[0] + w[1] + w[2];
        const [x, y] = [info.width, info.height].map((n, k) => Math.min(n - 1, Math.floor(three.reduce((sum, p, j) => sum + places[p][k] * w[j], 0) / total * n)));
        const at = (y * info.width + x) * info.channels;
        all += size;
        if (Math.max(data[at], data[at + 1], data[at + 2]) >= BURNT) burnt += size;
      }
    }
  }
  assert.ok(all > 0, 'no baked platform floor found: has stn_ss_floor been renamed?');
  return burnt / all;
}

test("South San Francisco's platform floor is not burnt white", async () => {
  const share = await burntShare(MODEL);
  assert.ok(share < MOST_BURNT, `${(share * 100).toFixed(1)} percent of the platform floor is burnt white, so the light step after the bake is missing. From the project folder: `
    + 'tools/lidar/.venv/bin/python pipeline/ssf_platform_light.py assets/sf/stations/red_south_san_francisco.glb /tmp/ssf.glb, copy /tmp/ssf.glb over the model, '
    + 'then python3 pipeline/people_floors.py "South San Francisco" and in sim ONLY=stations/red_south_san_francisco npm run optimize');
});
