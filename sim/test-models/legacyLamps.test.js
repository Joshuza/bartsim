// The frames round the legacy cars' ceiling lamps have one even look: the lens's back once lit them in the bake, in wedges.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import sharp from 'sharp';

const folder = process.env.LEGACY_CARS ?? new URL('../../assets/train', import.meta.url).pathname;
const MOST = 24; // of 255, between any two places on the frames: 16 at most now (the JPEG's noise), 58 to 70 with the wedges
const SIZES = { 5126: ['readFloatLE', 4], 5125: ['readUInt32LE', 4], 5123: ['readUInt16LE', 2] };

function open(file) {
  const glb = readFileSync(file), json = glb.readUInt32LE(12), g = JSON.parse(glb.subarray(20, 20 + json)), body = glb.subarray(28 + json);
  const view = (i) => body.subarray(g.bufferViews[i].byteOffset ?? 0, (g.bufferViews[i].byteOffset ?? 0) + g.bufferViews[i].byteLength);
  const read = (i, n) => {
    const a = g.accessors[i], [get, size] = SIZES[a.componentType], step = g.bufferViews[a.bufferView].byteStride ?? size * n, bytes = view(a.bufferView);
    return Array.from({ length: a.count }, (_, k) => Array.from({ length: n }, (_, c) => bytes[get]((a.byteOffset ?? 0) + k * step + c * size)));
  };
  const part = (ending) => g.meshes.flatMap((m) => m.primitives).find((p) => g.materials[p.material].name.endsWith(ending));
  const triangles = (p, name, n) => { const v = read(p.attributes[name], n), i = read(p.indices, 1).flat(); return Array.from({ length: i.length / 3 }, (_, k) => [0, 1, 2].map((c) => v[i[3 * k + c]])); };
  return { g, view, part, triangles };
}

/** Where (x, z) lies in a triangle seen from below, as three weights, or null outside it. */
function weights([a, b, c], x, z) {
  const d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2]);
  if (Math.abs(d) < 1e-9) return null;
  const u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d, v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d;
  return u >= 0 && v >= 0 && u + v <= 1 ? [u, v, 1 - u - v] : null;
}

for (const car of ['a', 'b', 'c']) {
  test(`legacy ${car} car: the ceiling lamps' frames are even`, async () => {
    const { g, view, part, triangles } = open(`${folder}/legacy_${car}_car.glb`);
    const lit = part('saloon_lit_saloon_body'), places = triangles(lit, 'POSITION', 3), maps = triangles(lit, 'TEXCOORD_1', 2);
    const image = g.images[g.textures[g.materials[lit.material].emissiveTexture.index].source];
    const { data, info } = await sharp(view(image.bufferView)).raw().toBuffer({ resolveWithObject: true });
    const lenses = triangles(part('saloon_glow_led'), 'POSITION', 3), looks = [];
    for (const lens of lenses) {
      const x = lens.map((p) => p[0]), z = lens.map((p) => p[2]), mid = (Math.min(...x) + Math.max(...x)) / 2, y = Math.min(...lens.map((p) => p[1]));
      for (const at of [Math.min(...z) - 0.016, Math.max(...z) + 0.016]) { // on the frame beside the lens's long or short edge
        const under = places.map((t, k) => ({ k, w: Math.min(...t.map((p) => p[1])) > y - 0.02 ? weights(t, mid, at) : null })).filter((h) => h.w);
        const low = under.sort((p, q) => places[p.k][0][1] - places[q.k][0][1])[0];
        assert.ok(low, 'a frame beside every lens');
        const [u, v] = [0, 1].map((c) => low.w.reduce((sum, w, i) => sum + w * maps[low.k][i][c], 0));
        looks.push(data[(Math.floor(v * info.height) * info.width + Math.floor(u * info.width)) * info.channels + 1]);
      }
    }
    assert.ok(looks.length > 80);
    assert.ok(Math.max(...looks) - Math.min(...looks) <= MOST, `from ${Math.min(...looks)} to ${Math.max(...looks)}`);
  });
}
