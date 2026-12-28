// The blue light stations in the tunnels: a driver sees each lamp from far down the line.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Mesh, MeshStandardMaterial, ShaderChunk } from 'three';

globalThis.window ??= { location: { search: '' } };
const { liftDecals } = await import('../src/models.js');

const FOLDER = new URL('../../assets/sf/blue_lights/', import.meta.url);

/** How many times each material of a file is drawn, copies counted, and the halo's cards. */
function drawn(name) {
  const raw = readFileSync(new URL(`blue_lights_${name}.glb`, FOLDER)), doc = JSON.parse(raw.subarray(20, 20 + raw.readUInt32LE(12)));
  const times = {}, cards = [];
  for (const node of doc.nodes.filter((n) => n.mesh !== undefined)) {
    const copies = node.extensions?.EXT_mesh_gpu_instancing?.attributes.TRANSLATION;
    for (const p of doc.meshes[node.mesh].primitives) {
      const material = doc.materials[p.material];
      times[material.name] = (times[material.name] ?? 0) + (copies === undefined ? 1 : doc.accessors[copies].count);
      if (material.name.endsWith('_halo')) cards.push({ material, corners: doc.accessors[p.indices].count });
    }
  }
  return { times, cards };
}

for (const [name, least] of [['west', 80], ['east', 30], ['peninsula', 190], ['millbrae', 12]]) {
  test(`every blue lamp in blue_lights_${name} has a halo that faces the train from both ways`, () => {
    const { times, cards } = drawn(name);
    assert.ok(times.tunnel_lamp_glow_blue >= least, `${times.tunnel_lamp_glow_blue} lamps`);
    assert.equal(times.tunnel_lamp_glow_blue_halo, times.tunnel_lamp_glow_blue);
    for (const { material, corners } of cards) assert.ok(!material.doubleSided && corners > 0 && material.alphaMode === 'BLEND', 'a card for each way');
  });
}

test('close up the glow draws in and thins out, and nothing else does', () => {
  const [halo, glow, box] = ['tunnel_lamp_glow_blue_halo', 'tunnel_lamp_glow_blue', 'blue_light_station'].map((name) => {
    const mesh = new Mesh(undefined, new MeshStandardMaterial({ name }));
    liftDecals(mesh);
    return mesh.material.defines;
  });
  assert.ok('LAMP_HALO' in halo && halo.HALO_WHOLE_M <= 60 && halo.HALO_NEAR < 0.6 && halo.HALO_SHRINK >= 0.5, 'whole from 60 m on, weaker and smaller nearer');
  assert.ok(!('LAMP_HALO' in glow) && !('LAMP_HALO' in box));
  assert.match(ShaderChunk.emissivemap_fragment, /defined\( LAMP_HALO \)/);
});

test('the light on the wall goes out edge on, and the glow close by', () => {
  const definesOf = (name) => {
    const mesh = new Mesh(undefined, new MeshStandardMaterial({ name }));
    liftDecals(mesh);
    return mesh.material.defines;
  };
  for (const name of ['tunnel_lamp_glow_blue', 'tunnel_lamp_glow_amber']) assert.ok('WALL_GLOW' in definesOf(name), `${name} was a thin line along the wall`);
  assert.ok(!('WALL_GLOW' in definesOf('tunnel_lamp_glow_blue_halo')), 'the glow a driver sees from far off faces them');
  assert.match(ShaderChunk.emissivemap_fragment, /ifdef WALL_GLOW\s+diffuseColor\.a \*= smoothstep/);
  assert.match(ShaderChunk.emissivemap_fragment, /haloAway \) \* smoothstep\( 2\.0, 6\.0, length\( vViewPosition \) \)/, 'nearer than 2 m it was a speck beside the glass');
});

test('a lamp and its telephone box past a platform are not dimmed with the tunnel', () => {
  assert.match(ShaderChunk.opaque_fragment, /#ifdef BY_PLATFORM\s+gl_FragColor\.rgb \*= saloonLook\.y;\s+#else\s+gl_FragColor\.rgb \*= dayLevels\.w;/);
  assert.match(readFileSync(new URL('../src/models.js', import.meta.url), 'utf8'), /BY_PLATFORM\.test\(m\.name\)\), 'BY_PLATFORM'\)/);
});
