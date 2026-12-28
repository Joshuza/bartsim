// The people have builds of their own: they are Microsoft Rocketbox avatars of many shapes.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const ARMPIT_M = [1.22, 1.3]; // heights at which a standing person is widest across the upper arms
const WALL_M = 0.35; // from the middle of a window seat to the far side of the wall's lining (fotf_e_car.glb)

function open(name) {
  const bytes = readFileSync(new URL(`../../assets/people/${name}.glb`, import.meta.url));
  const length = bytes.readUInt32LE(12);
  return { gltf: JSON.parse(bytes.subarray(20, 20 + length)), data: bytes.subarray(28 + length) };
}

/** How far a thinned person reaches to each side, in metres, between two heights. */
function sides({ gltf, data }, node, [low, high]) {
  const accessor = gltf.accessors[gltf.meshes[node.mesh].primitives[0].attributes.POSITION];
  const view = gltf.bufferViews[accessor.bufferView];
  const start = (view.byteOffset ?? 0) + (accessor.byteOffset ?? 0);
  const across = [];
  for (let i = 0; i < accessor.count; i++) {
    const at = start + i * (view.byteStride ?? 12);
    const y = data.readFloatLE(at + 4);
    if (y > low && y < high) across.push(data.readFloatLE(at));
  }
  return [Math.min(...across), Math.max(...across)];
}

test('some passengers are much broader than others', () => {
  const riders = open('riders');
  const widths = riders.gltf.nodes.filter((n) => /^stander\d\d$/.test(n.name)).map((n) => sides(riders, n, ARMPIT_M)).map(([right, left]) => left - right).sort((a, b) => a - b);
  assert.equal(widths.length, 16);
  assert.ok(widths[15] - widths[0] > 0.2, `${widths[0]} to ${widths[15]} m`);
});

test('nobody sitting reaches a hand or a foot past a car wall or into the next seat', () => {
  const { people } = JSON.parse(readFileSync(new URL('../../assets/people/people.json', import.meta.url)));
  let sitters = 0;
  for (const { name, clips } of people) {
    for (const clip of ['sit', 'sitphone'].filter((c) => clips[c])) {
      // reach_m: how far the posed body reaches to either side of the seat's middle, measured by blender/build_people_rocketbox.py
      assert.ok(clips[clip].reach_m < WALL_M, `${name} ${clip} reaches ${clips[clip].reach_m} m to the side`);
      sitters += 1;
    }
  }
  assert.ok(sitters >= 20, `${sitters} sitting clips`);
});

test('nobody on a window seat puts an elbow through the wall', () => {
  const riders = open('riders');
  for (const node of riders.gltf.nodes.filter((n) => /^rider\d\d$/.test(n.name))) {
    const [right, left] = sides(riders, node, [0, 2]);
    assert.ok(-right < WALL_M && left < WALL_M, `${node.name}: ${right} to ${left} m`);
  }
});
