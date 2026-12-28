// The built wipers on the car models themselves: every part outside the car's surface at every angle of the sweep,
// the blade on the glass all the way, the cleared band the blade's own, and few triangles.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { bladeAt, fitWipers, layoutOf, surfacesOf, sweptBy } from '../src/wiperModel.js';
import { TRAINS } from '../src/trains.js';

globalThis.self ??= globalThis; // which the loader looks for
/** A car model without its pictures, which node cannot read. */
function load(name) {
  const bytes = readFileSync(new URL(`../../assets/train/${name}_car.glb`, import.meta.url));
  const length = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + length));
  for (const key of ['images', 'textures', 'samplers']) delete gltf[key];
  for (const material of gltf.materials ?? []) {
    for (const key of Object.keys(material)) if (/Texture$/.test(key)) delete material[key];
    for (const key of Object.keys(material.pbrMetallicRoughness ?? {})) if (/Texture$/.test(key)) delete material.pbrMetallicRoughness[key];
    delete material.extensions;
  }
  for (const list of ['extensionsUsed', 'extensionsRequired']) delete gltf[list];
  const text = JSON.stringify(gltf);
  const json = Buffer.from(text.padEnd(Math.ceil((text.length + 8) / 4) * 4));
  const rest = bytes.subarray(20 + length);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(20 + json.length + rest.length, 8);
  head.writeUInt32LE(json.length, 12);
  head.write('JSON', 16);
  const whole = Buffer.concat([head, json, rest]);
  return new GLTFLoader().parseAsync(whole.buffer.slice(whole.byteOffset, whole.byteOffset + whole.length), '');
}

const MODELS = { fotf: 'fotf_d', legacy: 'legacy_a', legacy_c: 'legacy_c' };
const MOUNT_M = 0.03; // the pivots' housings sit on the car's body, sunk a few millimetres into it
const deg = (a) => ((a * 180) / Math.PI).toFixed(1);

for (const [kind, file] of Object.entries(MODELS)) {
  test(`${kind}: the wiper stays outside the glass, its frame and the body over the whole sweep, its blade on the glass`, async () => {
    const { scene } = await load(file);
    const { wiper } = TRAINS[kind].car;
    const { glass, body } = surfacesOf(scene, wiper);
    fitWipers(scene, wiper);
    const built = scene.getObjectByName('cab_wiper').userData.wiper;
    assert.ok(built, 'the cab has the built wiper');
    const triangles = built.geometry.index.count / 3;
    assert.ok(triangles > 150 && triangles < 700, `${triangles} triangles`);
    const layout = layoutOf(wiper);
    const lie = [0, 0, 0];
    let nearest = Infinity;
    for (let i = 0; i <= 49; i++) {
      for (const lean of [1, -1]) {
        const angle = (layout.sweepRad * i) / 49; // between the poses worked out ahead (wiperModel.js POSE_STEPS), so the blend is checked too
        built.pose(angle, lean);
        const corners = built.corners();
        for (let k = 0; k < corners.count; k++) {
          const [x, y, z] = [corners.getX(k), corners.getY(k), corners.getZ(k)];
          if ([layout.pivot, layout.second].some(([px, py]) => Math.hypot(x - px, y - py) < MOUNT_M)) continue;
          if (!body.lie(x, y, lie)) continue; // beyond the car's front, nothing to go through
          nearest = Math.min(nearest, z - lie[0]);
          assert.ok(z - lie[0] > -0.0003, `corner ${k} at ${deg(angle)} degrees is ${((lie[0] - z) * 1000).toFixed(1)} mm inside the car`);
        }
        for (let s = 0; s <= layout.bladeM; s += 0.01) {
          const [x, y] = bladeAt(layout, angle, s);
          const where = `the blade at ${deg(angle)} degrees, ${s.toFixed(2)} m up it`;
          assert.ok(glass.lie(x, y, lie), `${where} is on the glass`);
          const pane = lie[0];
          assert.ok(body.lie(x, y, lie) && lie[0] - pane < 0.003, `${where} is on glass that shows, not under the frame`);
        }
      }
    }
    assert.ok(nearest < 0.002, `the rubber touches the glass: ${(nearest * 1000).toFixed(2)} mm off it at its nearest`);
    // The outside's wiper is the same, parked, in the mesh of the old bars.
    const outside = scene.getObjectByName(kind === 'fotf' ? 'wiper_and_camera' : 'wiper');
    if (kind === 'fotf') assert.equal(outside.geometry.userData.oldTriangles, 180, 'the old bars are gone from the camera dome mesh, the dome stays');
    assert.deepEqual(Object.keys(outside.geometry.attributes).sort(), ['normal', 'position'], 'the attributes of the mesh it replaces, so it joins the same batch');
  });
}

test('the band the drops are cleared in is the one the blade passes over', () => {
  for (const kind of Object.keys(MODELS)) {
    const layout = layoutOf(TRAINS[kind].car.wiper);
    for (let a = 0.02; a < layout.sweepRad; a += 0.05) {
      for (let s = 0.01; s < layout.bladeM; s += 0.05) {
        const found = sweptBy(layout, ...bladeAt(layout, a, s));
        assert.ok(found && Math.abs(found.angle - a) < 1e-6 && Math.abs(found.s - s) < 1e-6, `${kind} ${a} ${s}`);
      }
    }
    assert.equal(sweptBy(layout, ...bladeAt(layout, layout.sweepRad + 0.1, layout.bladeM / 2)), null, `${kind}: not beyond the sweep`);
    assert.equal(sweptBy(layout, ...bladeAt(layout, layout.sweepRad / 2, layout.bladeM + 0.05)), null, `${kind}: nor above the blade`);
  }
});
