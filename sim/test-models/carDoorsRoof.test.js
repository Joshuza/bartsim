// The car files themselves: open legacy doors clear their doorway, and no roof is painted dark.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import sharp from 'sharp';
import { readGlb } from '../scripts/clearance.mjs';

const car = (name) => readGlb(new URL(`../../assets/train/${name}_car.glb`, import.meta.url));
const CLEAR_HALF_M = 1.3716 / 2; // half of the 4 ft 6 in clear doorway, BART's Book 86

for (const name of ['legacy_a', 'legacy_b', 'legacy_c']) {
  test(`${name}: an open door leaf slides clear of the opening`, () => {
    const { json, bin } = car(name);
    const slides = json.animations.flatMap((clip) => clip.channels
      .filter((c) => c.target.path === 'translation' && json.nodes[c.target.node].name.startsWith('door_'))
      .map((c) => {
        const accessor = json.accessors[clip.samplers[c.sampler].output];
        const start = (json.bufferViews[accessor.bufferView].byteOffset ?? 0) + (accessor.byteOffset ?? 0);
        const at = (row) => bin.readFloatLE(start + row * 12 + 8);
        return Math.abs(at(accessor.count - 1) - at(0));
      }));
    assert.ok(slides.length >= 16);
    for (const slide of slides) assert.ok(slide > CLEAR_HALF_M - 0.002, `slides ${slide} m`);
  });
}

// Seen from above, the current cars' roofs are nearly white and the legacy ones a dusty white as light as the car's side
// (commons_186689883, commons_85416008).
for (const [name, least] of [['fotf_d', 200], ['fotf_e', 200], ['legacy_a', 140], ['legacy_b', 140], ['legacy_c', 140]]) {
  test(`${name}: the roof is painted pale`, async () => {
    const { json, bin } = car(name);
    const paint = json.materials.find((m) => m.name.endsWith('_roof_white')).pbrMetallicRoughness.baseColorTexture;
    const view = json.bufferViews[json.images[json.textures[paint.index].source].bufferView];
    const { channels } = await sharp(bin.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength)).stats();
    assert.ok(channels[1].mean > least, `mean green ${channels[1].mean.toFixed(0)} of 255`);
  });
}

// The roof picture runs down to the window tops. A brown band there made the doors look as high as the roof: on the
// line scan of car 1272 the skin over the doors is as pale as the side. The picture is 3.2 m wide, the car's middle in its middle.
for (const name of ['legacy_a', 'legacy_b', 'legacy_c']) {
  test(`${name}: the strip over the doors is pale`, async () => {
    const { json, bin } = car(name);
    const paint = json.materials.find((m) => m.name.endsWith('_roof_white')).pbrMetallicRoughness.baseColorTexture;
    const view = json.bufferViews[json.images[json.textures[paint.index].source].bufferView];
    const picture = sharp(bin.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength));
    const { width, height } = await picture.metadata();
    const left = Math.round(((1.6 - 1.37) / 3.2) * width);
    const { channels } = await sharp(await picture.extract({ left, top: 0, width: 6, height }).toBuffer()).stats();
    assert.ok(channels[1].mean > 140, `mean green ${channels[1].mean.toFixed(0)} of 255`);
  });
}

// An open leaf slides behind the skin. Over the side the skin bends in to the roof; leaves built straight up came out through
// it as orange streaks beside each doorway. Height and half width of the skin there: ROOF_LINE in blender/legacy_layout.py.
const SKIN_BEND = [[2.98, 1.385], [3.02, 1.36], [3.063, 1.305]];
const skinHalf = (z) => {
  const k = SKIN_BEND.findIndex(([height], i) => i > 0 && z <= height);
  const [[z0, x0], [z1, x1]] = SKIN_BEND.slice(k - 1, k + 1);
  return x0 + ((x1 - x0) * (z - z0)) / (z1 - z0);
};
for (const name of ['legacy_a', 'legacy_b', 'legacy_c']) {
  test(`${name}: the door leaves stay behind the skin up to their tops`, () => {
    const { json, bin } = car(name);
    let tops = 0;
    for (const node of json.nodes.filter((n) => /^door_(left|right)_\d[ab]$/.test(n.name))) {
      for (const part of json.meshes[node.mesh].primitives) {
        const accessor = json.accessors[part.attributes.POSITION];
        const view = json.bufferViews[accessor.bufferView];
        for (let i = 0; i < accessor.count; i++) {
          const at = (view.byteOffset ?? 0) + (accessor.byteOffset ?? 0) + i * (view.byteStride ?? 12);
          const [x, z] = [Math.abs(bin.readFloatLE(at)), bin.readFloatLE(at + 4)];
          if (z <= 2.98) continue;
          tops += 1;
          assert.ok(x < skinHalf(z) - 0.005, `${node.name}: ${x.toFixed(3)} at height ${z.toFixed(3)}`);
        }
      }
    }
    assert.ok(tops > 0);
  });
}

// The door seal's rubber laps behind each leaf's edge. With 4 mm of lap daylight showed beside it near the top.
const SEAL_EDGE_M = 0.026; // from the middle of the doorway to the leaf's edge
for (const name of ['legacy_a', 'legacy_b', 'legacy_c']) {
  test(`${name}: the door seal laps well behind each leaf`, () => {
    const { json, bin } = car(name);
    for (const doorway of ['left_1', 'left_2', 'right_1', 'right_2']) {
      const [a, b] = ['a', 'b'].map((half) => {
        const node = json.nodes.find((n) => n.name === `door_${doorway}${half}`);
        const part = json.meshes[node.mesh].primitives.find((p) => json.materials[p.material].name.endsWith('rubber'));
        const accessor = json.accessors[part.attributes.POSITION];
        const view = json.bufferViews[accessor.bufferView];
        const start = (view.byteOffset ?? 0) + (accessor.byteOffset ?? 0);
        return Array.from({ length: accessor.count }, (_, i) => bin.readFloatLE(start + i * (view.byteStride ?? 12) + 8));
      });
      const middle = (Math.min(...a) + Math.max(...b)) / 2;
      for (const leaf of [a, b]) { // the window's rubber starts 85 mm out
        const reach = Math.max(...leaf.map((z) => Math.abs(z - middle)).filter((off) => off < 0.08));
        assert.ok(reach > SEAL_EDGE_M + 0.025, `${doorway}: the seal reaches ${reach.toFixed(3)} m`);
      }
    }
  });

  // The line scan of car 1272 (commons_197009881) shows thin dark brown lines round the doors. They were a wide orange fade.
  test(`${name}: no orange fade round the doors`, async () => {
    const { json, bin } = car(name);
    const view = json.bufferViews[json.images.find((i) => i.name?.startsWith('livery_')).bufferView];
    const picture = sharp(bin.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength));
    const { width, height } = await picture.metadata();
    const top = { left: 0, top: 0, width, height: Math.round(height * 0.15) }; // one side, above the flag's red stripes
    const { data } = await picture.extract(top).removeAlpha().raw().toBuffer({ resolveWithObject: true });
    let orange = 0;
    for (let i = 0; i < data.length; i += 3) orange += data[i] - data[i + 2] > 60;
    assert.ok(orange / (data.length / 3) < 0.001, `${orange} orange pixels`);
  });
}

// By day the operator and the pale console show through the windshield: cars 1223 and 1275, commons_65691481 and commons_67073193.
for (const name of ['legacy_a', 'legacy_c']) {
  test(`${name}: one can see through the windshield`, () => {
    const glass = car(name).json.materials.find((m) => m.name === 'legacy_glass_clear');
    assert.ok(glass.pbrMetallicRoughness.baseColorFactor[3] < 0.35);
  });
}

// The cab shows through the current train's windscreen by day, as in photos. At 0.88 it read as a black panel.
test('fotf_d: one can see through the windscreen', () => {
  const glass = car('fotf_d').json.materials.find((m) => m.name === 'fotf_glass_clear');
  assert.ok(glass.pbrMetallicRoughness.baseColorFactor[3] < 0.35);
});

// The cab door's inner face is a steel sheet with louvres at its foot, as in BART's film of car 1164.
test('legacy_a: the cab door has its louvres on the cab side', () => {
  const { json, bin } = car('legacy_a');
  const body = json.meshes[json.nodes.find((n) => n.name === 'cab_body').mesh];
  let louvres = 0;
  for (const part of body.primitives) {
    const accessor = json.accessors[part.attributes.POSITION];
    const view = json.bufferViews[accessor.bufferView];
    for (let i = 0; i < accessor.count; i++) {
      const at = (view.byteOffset ?? 0) + (accessor.byteOffset ?? 0) + i * (view.byteStride ?? 12);
      const [x, y, z] = [0, 4, 8].map((step) => bin.readFloatLE(at + step));
      louvres += Math.abs(x) < 0.24 && y > 1.1 && y < 1.6 && z > -2.15 && z < -2.125;
    }
  }
  assert.ok(louvres > 100, `${louvres} points`);
});

// Bikes board at the end doors and wheelchairs at the middle one, and the small square signs outside say so, as on car 4502 in service.
// The bicycle is green and the wheelchair blue. Each sign is a film of its
// own on its door leaf, drawn from side_detail.jpg: the leaf's side_detail faces, and the part of that picture they show, tell which.
for (const name of ['fotf_d', 'fotf_e']) {
  test(`${name}: a bicycle outside both end doors, a wheelchair outside the middle one`, async () => {
    const { json, bin } = car(name);
    const image = json.images.find((i) => i.name === 'side_detail');
    const view = json.bufferViews[image.bufferView];
    const { data, info } = await sharp(bin.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength)).removeAlpha().raw().toBuffer({ resolveWithObject: true });
    const sign = (node) => {
      const film = json.meshes[node.mesh].primitives.filter((p) => json.materials[p.material].name.endsWith('side_detail'));
      if (!film.length) return null;
      // The film's corner UVs, read from its points: the exporter writes no min and max for them
      const uv = json.accessors[film[0].attributes.TEXCOORD_0];
      const uvView = json.bufferViews[uv.bufferView];
      let [u0, v0, u1, v1] = [1, 1, 0, 0];
      for (let i = 0; i < uv.count; i++) {
        const at = (uvView.byteOffset ?? 0) + (uv.byteOffset ?? 0) + i * (uvView.byteStride ?? 8);
        const [u, v] = [bin.readFloatLE(at), bin.readFloatLE(at + 4)];
        [u0, v0, u1, v1] = [Math.min(u0, u), Math.min(v0, v), Math.max(u1, u), Math.max(v1, v)];
      }
      let [green, blue] = [0, 0];
      for (let y = Math.round(v0 * info.height); y < v1 * info.height; y++) {
        for (let x = Math.round(u0 * info.width); x < u1 * info.width; x++) {
          const [r, g, b] = data.subarray((y * info.width + x) * 3);
          green += g - r > 25 && g - b > 25;
          blue += b - r > 60 && b - g > 40;
        }
      }
      return green > 200 && blue < 50 ? 'bicycle' : blue > 200 && green < 50 ? 'wheelchair' : `green ${green}, blue ${blue}`;
    };
    for (const side of ['left', 'right']) {
      const signs = [1, 2, 3].map((door) => {
        const found = ['a', 'b'].map((leaf) => sign(json.nodes.find((n) => n.name === `door_${side}_${door}${leaf}`))).filter(Boolean);
        return found.length === 1 ? found[0] : `${found.length} signs`;
      });
      assert.deepEqual(signs, ['bicycle', 'wheelchair', 'bicycle'], `${side} side`);
    }
  });
}
