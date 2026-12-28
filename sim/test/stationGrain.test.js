import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib, Texture } from 'three';
import { addStationGrain, wears } from '../src/stationGrain.js';

const named = (name, extra = {}) => Object.assign(new MeshStandardMaterial(), { name }, extra);

test('station surfaces wear, textured walls too; glass, lamps, signs, rails and pictures do not', () => {
  const plain = named('stn_plain_0.station_ashby_s27872_s27912');
  const ceiling = named('stn_ceiling_white.s09690_s09720');
  const panel = named('stn_wall_panel.s08825_s08855', { map: new Texture() }); // Powell's near blank white panel picture
  const formed = named('stn_board_formed', { map: new Texture() });
  const poster = named('stn_db_posters', { map: new Texture() });
  const map = named('stn_system_map', { map: new Texture() });
  const glass = named('stn_glass', { transparent: true, opacity: 0.3 });
  const lamp = named('stn_hall_lamp');
  lamp.emissive.setRGB(1, 1, 0.9);
  const sign = named('stn_ecp_sign');
  const rail = named('stn_rail_steel');
  addStationGrain([plain, ceiling, panel, formed, poster, map, glass, lamp, sign, rail]);
  for (const m of [plain, ceiling, panel, formed]) assert.ok(m.defines?.STATION_GRAIN, m.name);
  for (const m of [poster, map, glass, lamp, sign, rail]) assert.equal(wears(m), false, m.name);
  for (const m of [poster, map, glass, lamp, sign, rail]) assert.equal(m.defines?.STATION_GRAIN, undefined, m.name);
});

test('bare steel does not wear like concrete, dull painted metal does', () => {
  assert.equal(wears(named('stn_plain_1.station_el_cerrito_del_norte_s38078_s38121', { metalness: 0.8 })), false);
  assert.equal(wears(named('stn_ecdn_ceiling', { metalness: 0.4 })), true);
  for (const name of ['stn_escalator_steel.s02224_s02242', 'stn_escalator_ends.s02224_s02242', 'stn_escalator_side.s02224_s02242', 'stn_steel']) {
    assert.equal(wears(named(name, { metalness: 0.15 })), false, `${name} is steel by its name`);
  }
  assert.equal(wears(named('stn_steel_rust', { metalness: 0.4 })), true, 'rust is patchy');
});

test('the wear goes into both shaders, after a hook the material already had', () => {
  const plain = named('stn_plain_1.station_powell_s08885_s08915');
  let ranBefore = false;
  plain.onBeforeCompile = () => { ranBefore = true; };
  addStationGrain([plain]);
  addStationGrain([plain]); // a second pass changes nothing
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  plain.onBeforeCompile(shader);
  assert.ok(ranBefore);
  assert.match(shader.vertexShader, /vGrainAt = \(/);
  assert.equal(shader.fragmentShader.match(/diffuseColor\.rgb = stationWear/g).length, 1);
  assert.ok(shader.uniforms.stationGrain);
  assert.match(plain.customProgramCacheKey(), /station grain/);
});

test('the painted track walls at 12th and 19th Street wear far less than bare walls', () => {
  const [painted, bare] = [named('stn_wall_white.s22743_s22789', { map: new Texture() }), named('stn_concrete.s22650_s22696', { map: new Texture() })];
  addStationGrain([painted, bare]);
  assert.ok(Number(painted.defines.STATION_GRAIN) <= Number(bare.defines.STATION_GRAIN) / 4);
});
