// The wall on the right from Colma to Daly City has a fluted band over a groove, and the shader that draws both knows them by
// where their picture lies (blender/wall_fittings.py, src/builtWear.js). Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL(`../../${path}`, import.meta.url));

/** The first texture coordinate of every vertex drawn in a material of an unpacked .glb. */
function across(file, material) {
  const bytes = read(file), json = bytes.readUInt32LE(12), doc = JSON.parse(bytes.subarray(20, 20 + json).toString('utf8')), out = [];
  for (const p of doc.meshes.flatMap((m) => m.primitives)) {
    if (doc.materials[p.material].name !== material) continue;
    const a = doc.accessors[p.attributes.TEXCOORD_0], v = doc.bufferViews[a.bufferView];
    for (let i = 0; i < a.count; i++) out.push(bytes.readFloatLE(28 + json + (v.byteOffset ?? 0) + (a.byteOffset ?? 0) + i * (v.byteStride ?? 8)));
  }
  return out;
}

test('the band and its groove are marked in the wall model as the shader reads them', () => {
  const u = across('assets/sf/open_air/walls_red_south.glb', 'oa_wall_concrete_pale'); // these walls are pale, those beside Colma station grey
  const flutes = u.filter((x) => x < -1 && x > -100), groove = u.filter((x) => x < -100), plain = u.filter((x) => x > -1);
  assert.ok(flutes.length > 400 && groove.length > 400 && plain.length > 4000, `${flutes.length} ${groove.length} ${plain.length}`);
  const source = read('sim/src/builtWear.js').toString();
  assert.match(source, /fluted = step\( vMapUv\.x, -1\.0 \), groove = step\( vMapUv\.x, -100\.0 \)/);
  const [, f, g] = read('blender/wall_fittings.py').toString().match(/FLUTED_U, GROOVE_U = (-\d+)\.0, (-\d+)\.0/).map(Number);
  assert.ok(f === -64 && g === -128);
});

test('the pale and the grey walls share one picture, and the grey ones darken it', () => {
  const bytes = read('assets/sf/open_air/walls_red_south.glb'), doc = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)).toString('utf8'));
  const look = (name) => doc.materials.find((m) => m.name === name).pbrMetallicRoughness;
  const picture = (name) => doc.textures[look(name).baseColorTexture.index].source;
  assert.equal(picture('oa_wall_concrete'), picture('oa_wall_concrete_pale'));
  assert.ok(look('oa_wall_concrete').baseColorFactor[1] < 0.5 && !look('oa_wall_concrete_pale').baseColorFactor);
  assert.ok(across('assets/sf/open_air/walls_red_south.glb', 'oa_wall_concrete').length > 400, 'the walls beside Colma station stay grey');
});
