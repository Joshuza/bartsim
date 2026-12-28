// Polished station floors: the floors listed in config.js POLISHED_FLOORS show the lamps of the
// station probe, read through the hall box (stationProbe.js, placeLight.js), and nothing else. Run with: npm test
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { ShaderChunk } from 'three';
import { POLISHED_FLOORS, POLISH_PROBE_GAIN } from '../src/config.js';
import '../src/placeLight.js';
import { leftOutOfProbe, mirrorsNow, polishOf, stationKey } from '../src/wetReflection.js';

const STATIONS = new URL('../../assets/sf/stations/', import.meta.url);

/** The material names of a .glb, before the stretch each was cut to (.s29838_s29880), and the stations its pieces name. */
function namesIn(file) {
  const bytes = readFileSync(file);
  const length = bytes.readUInt32LE(12);
  const doc = JSON.parse(bytes.subarray(20, 20 + length).toString('utf8'));
  const stations = (doc.nodes ?? []).map((n) => n.name ?? '').filter((n) => n.startsWith('station_'));
  return {
    materials: (doc.materials ?? []).map((m) => (m.name ?? '').split('.')[0]),
    stations: stations.map((n) => stationKey({ traverse: (f) => f({ name: n }) })),
  };
}

test('every polished floor names a station material, with a polish from 0 to 1', () => {
  const materials = new Set();
  const stations = new Set();
  for (const f of readdirSync(STATIONS)) {
    if (!f.endsWith('.glb') || f.endsWith('.web.glb')) continue;
    const found = namesIn(new URL(f, STATIONS));
    found.materials.forEach((n) => materials.add(n));
    found.stations.forEach((n) => stations.add(n));
  }
  for (const [key, polish] of Object.entries(POLISHED_FLOORS)) {
    const [station, name] = key.includes('/') ? key.split('/') : [null, key];
    assert.ok(materials.has(name), `${name} is in no station model: a typo would leave the floor matte`);
    if (station) assert.ok(stations.has(station), `${station} is no station's name`);
    assert.ok(polish >= 0 && polish <= 1, `${key}: ${polish}`);
  }
});

test("a station's own entry comes before its material's, and an unlisted floor stays matte", () => {
  assert.equal(stationKey({ traverse: (f) => ['scene', 'station_balboa_park_s00280_s00310'].forEach((name) => f({ name })) }), 'balboa_park');
  assert.equal(stationKey({ traverse: (f) => f({ name: 'station_sfo_s-15371_s-15342' }) }), 'sfo');
  assert.equal(polishOf('balboa_park', 'stn_stone_floor.s00280_s00310'), POLISHED_FLOORS['balboa_park/stn_stone_floor']);
  assert.equal(polishOf('red_12th', 'stn_stone_floor.s22069_s22115'), POLISHED_FLOORS.stn_stone_floor);
  assert.equal(polishOf('red_millbrae', 'stn_mb_floor.s1_s2'), 0);
});

test('a dry polished floor has no screen mirror, and its lamps stay faint', () => {
  assert.equal(mirrorsNow('best', 0, 0), false, 'dry and underground');
  assert.equal(mirrorsNow('best', 0, 1), false, 'dry in the open');
  assert.doesNotMatch(ShaderChunk.lights_physical_fragment, /POLISH/, 'the floor does not mark itself as water');
  assert.ok(POLISH_PROBE_GAIN <= 3, 'at 6 the floors looked lit from below');
});

test('a polished floor reads the probe through the hall box', () => {
  assert.match(ShaderChunk.envmap_physical_pars_fragment, /#if \( defined\( GLASS \) && defined\( CAR_LIT \) \) \|\| defined\( POLISH \)\nuniform vec4 hall;/);
  assert.match(ShaderChunk.envmap_physical_pars_fragment, /#if \( defined\( GLASS \) && defined\( CAR_LIT \) \) \|\| defined\( POLISH \)[^\n]*\n\t+if \( hall\.w > 0\.0 \)/);
});

test('the hanging signs are left out of the probe, and no floor, ledge or lamp is', () => {
  const signs = ['stn_exit_green', 'stn_way_symbols.s09542_s09570', 'stn_name_sign', 'stn_sb_led', 'stn_sign_amber_0', 'stn_beam_letters'];
  for (const name of signs) assert.ok(leftOutOfProbe(name), `${name} is a sign`);
  const kept = ['stn_as_ledge', 'stn_lt_chainlink', 'stn_db_edge_plate', 'stn_lamp', 'stn_system_map', 'stn_adverts'];
  for (const name of [...kept, ...Object.keys(POLISHED_FLOORS).map((key) => key.split('/').pop())]) {
    assert.ok(!leftOutOfProbe(name), `${name} stays in the probe`);
  }
});
