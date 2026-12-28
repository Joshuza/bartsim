// SFO's lift and stair enclosures by the platforms, in the model file (pipeline/sfo_enclosures.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const glb = readFileSync(new URL('../../assets/sf/stations/red_san_francisco_international_airport.glb', import.meta.url));
const { materials } = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)));
const named = (name) => materials.filter((m) => m.name === name || m.name.startsWith(`${name}.`));

test('the glass of the enclosures has no light of its own, and nothing blank hangs by the lift doors', () => {
  assert.ok(named('stn_sfo_pane').length);
  for (const { emissiveFactor = [0, 0, 0] } of named('stn_sfo_pane')) assert.deepEqual(emissiveFactor, [0, 0, 0]);
  for (const name of ['stn_sfo_sign', 'stn_sfo_call_sign']) {
    assert.ok(named(name).length);
    for (const m of named(name)) assert.ok(m.pbrMetallicRoughness.baseColorTexture && Math.max(...m.emissiveFactor) < 0.6, `${name} is blank, or as bright as a lamp`);
  }
});
