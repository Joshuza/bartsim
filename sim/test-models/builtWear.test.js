import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib, Texture } from 'three';
import { addBuiltWear, builtSurface } from '../src/builtWear.js';
import { addGroundDetail } from '../src/groundDetail.js';
import { setDetail } from '../src/qualityLevels.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name, map: new Texture() });

test('concrete and asphalt are known by name, and paint, houses and far ground are not', () => {
  const kinds = { wo_column_concrete: 'COLUMN', wo_board_formed_concrete: 'GIRDER', oa_freeway_concrete: 'DECK', oa_wall_concrete: 'WALL', oa_port_column: 'COLUMN', ag_wall: 'DECK', stn_cast_concrete_street: 'DECK', ag_wall_grime: 'WALL', oa_wall_screen: 'SCREEN', red_ground_near_street_asphalt: 'STREET', red_ground_near_street_concrete: 'WALK', oa_freeway_road_street_2_one_85_0: 'STREET', oa_freeway_road_4: 'FREEWAY', ballast: 'BALLAST', ties: 'TIES', oa_mouth_ties: 'TIES', concrete_open: 'SLAB', fiberglass_skirt_open: 'BOARD', oa_rail_ballast: 'BALLAST', red_ground_near_s500: 'TRACKSIDE', red_ground_far_39000: 'TRACKSIDE' };
  for (const [name, kind] of Object.entries(kinds)) assert.equal(builtSurface(name)?.kind, kind, name);
  for (const name of ['oa_facade_house', 'street_paint_white', 'red_ground_far_s500', undefined]) assert.equal(builtSurface(name), undefined, name);
  assert.ok(Math.abs(builtSurface('oa_freeway_road_4').uvM[0] - 19.2) < 0.01);
  assert.ok(builtSurface('oa_port_column').bare && !builtSurface('oa_port_concrete').bare, 'the port columns are left unpainted');
});

test('the wear goes into both shaders once, after the ground detail a street already has', () => {
  setDetail('high');
  const street = named('red_ground_near_street_asphalt');
  addGroundDetail([street]);
  addBuiltWear([street]);
  addBuiltWear([street]);
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  street.onBeforeCompile(shader);
  assert.match(shader.vertexShader, /vWearAt = \(/);
  assert.match(shader.fragmentShader, /vec3 builtWear\(/);
  assert.equal(shader.fragmentShader.match(/diffuseColor\.rgb = builtWear/g).length, 1);
  assert.match(shader.fragmentShader, /diffuseColor\.rgb = groundDetail/);
  assert.ok(shader.uniforms.wearGrain && shader.uniforms.groundCloseUp);
});

test('Light goes without', () => {
  setDetail('performance');
  const wall = named('oa_wall_concrete');
  addBuiltWear([wall]);
  setDetail('high');
  assert.equal(wall.defines?.WEAR_UV_M, undefined);
});

test("the dust on an aerial's deck shows on every level, Light too", () => {
  for (const level of ['high', 'performance']) {
    setDetail(level);
    const deck = named('wo_board_formed_concrete');
    addBuiltWear([deck]);
    setDetail('high');
    const shader = { vertexShader: ShaderLib.standard.vertexShader, fragmentShader: ShaderLib.standard.fragmentShader, uniforms: {} };
    deck.onBeforeCompile(shader);
    assert.ok('WEAR_GIRDER' in deck.defines, level);
    assert.match(shader.fragmentShader, /#ifdef WEAR_GIRDER \/\/ rust and brake dust/, level);
  }
});

test('the map of the streets has the size and corner the shader reads it by', async () => {
  const { readFileSync } = await import('node:fs');
  const source = readFileSync(new URL('../src/builtWear.js', import.meta.url), 'utf8');
  const [, west, south, cellM, wide, high] = source.match(/GRID = \{ west: (-?\d+), south: (-?\d+), cellM: (\d+), wide: (\d+), high: (\d+)/).map(Number);
  const python = readFileSync(new URL('../../pipeline/street_grid.py', import.meta.url), 'utf8');
  assert.match(python, new RegExp(`WEST, SOUTH, WIDE, HIGH = ${west}\\.0, ${south}\\.0, ${wide}, ${high}`));
  assert.match(python, new RegExp(`CELL_M, STEP = ${cellM}\\.0`));
  for (const name of ['street_grid', 'trackside']) { // both maps lie over the same ground
    const png = readFileSync(new URL(`../../assets/sf/${name}.png`, import.meta.url));
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [wide, high], name);
  }
});

test('ties and the ballast between the rails take rust, from the map of the track', () => {
  setDetail('high');
  for (const name of ['ties', 'ballast']) {
    const material = named(name);
    addBuiltWear([material]);
    const { vertexShader, fragmentShader } = ShaderLib.standard;
    const shader = { vertexShader, fragmentShader, uniforms: {} };
    material.onBeforeCompile(shader);
    assert.match(shader.fragmentShader, /trackRust\( vWearAt\.xz/, name);
    assert.equal(shader.fragmentShader.match(/uniform sampler2D trackMap/g).length, 1, name);
    assert.ok(shader.uniforms.trackMap, name);
  }
});

test("the mouths' brown mesh evens out to its own mean colour, made linear as its picture is", () => {
  setDetail('high');
  const screen = named('oa_wall_screen');
  addBuiltWear([screen]);
  const shader = { vertexShader: ShaderLib.standard.vertexShader, fragmentShader: ShaderLib.standard.fragmentShader, uniforms: {} };
  screen.onBeforeCompile(shader);
  assert.ok('WEAR_SCREEN' in screen.defines);
  assert.match(shader.fragmentShader, /reflectedLight\.indirectDiffuse \*= 3/, 'light comes through from behind');
  assert.match(shader.fragmentShader, /vec4 whole = textureLod[^;]+;\s+#ifdef DECODE_VIDEO_TEXTURE[^\n]*\s+whole = sRGBTransferEOTF/);
});
