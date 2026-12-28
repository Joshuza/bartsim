// The legacy cars' standing places (pipeline/legacy_rider_standing.py) against the seats of the built cars.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';

const root = new URL('../../', import.meta.url);
const BAND_HEIGHT_M = 0.9946; // over the rail: the floor and 4 mm (blender/legacy_saloon.py)
const { cars } = JSON.parse(readFileSync(new URL('assets/people/standing.json', root)));

function saloonOf(glb) {
  const nodes = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString()).nodes;
  return nodes.find((n) => n.name === 'saloon').extras;
}

for (const [name, seats] of [['legacy_a_car', 60], ['legacy_b_car', 60], ['legacy_c_car', 56]]) {
  const file = new URL(`assets/train/${name}.glb`, root);

  test(`${name}: every stander has a hold and room of their own`, () => {
    const { places, holds } = cars[name];
    assert.equal(places.length, holds.length * 4);
    assert.ok(holds.length >= 20);
    for (let i = 0; i < places.length; i += 4) {
      for (let j = 0; j < i; j += 4) assert.ok(Math.hypot(places[i] - places[j], places[i + 2] - places[j + 2]) >= 0.5, `${i / 4} and ${j / 4}`);
    }
  });

  test(`${name}: ${seats} seats, all clear of the standers`, { skip: !existsSync(file) && 'the car is not installed yet' }, () => {
    const saloon = saloonOf(readFileSync(file));
    assert.equal(saloon.car, name);
    assert.equal(saloon.riders.length, seats * 4);
    const { places } = cars[name];
    for (let i = 0; i < places.length; i += 4) {
      for (let s = 0; s < saloon.riders.length; s += 4) {
        const [x, , z, turn] = saloon.riders.slice(s, s + 4);
        const [dx, dz] = [places[i] - x, places[i + 2] - z];
        const ahead = dx * Math.sin(turn) + dz * Math.cos(turn);
        const across = Math.abs(dx * Math.cos(turn) - dz * Math.sin(turn));
        assert.ok(ahead < 0 || ahead > 0.6 || across > 0.3, `stander ${i / 4} is on seat ${s / 4}`);
      }
    }
  });

  test(`${name}: the cream band across the aisle runs on under the seats`, { skip: !existsSync(file) && 'the car is not installed yet' }, () => {
    const glb = readFileSync(file);
    const jsonLength = glb.readUInt32LE(12);
    const gltf = JSON.parse(glb.subarray(20, 20 + jsonLength).toString());
    const halfWidths = [];
    for (const { primitives } of gltf.meshes.filter((m) => m.name.startsWith('saloon_body'))) {
      for (const { attributes } of primitives) {
        const { bufferView, byteOffset = 0, count } = gltf.accessors[attributes.POSITION];
        const start = 28 + jsonLength + (gltf.bufferViews[bufferView].byteOffset ?? 0) + byteOffset;
        for (let at = start; at < start + count * 12; at += 12) {
          if (Math.abs(glb.readFloatLE(at + 4) - BAND_HEIGHT_M) < 1e-4) halfWidths.push(Math.abs(glb.readFloatLE(at)));
        }
      }
    }
    assert.equal(halfWidths.length, 4);
    for (const half of halfWidths) assert.ok(half > 0.5, `ends ${half} m from the middle, short of the seats' side panels`);
  });
}
