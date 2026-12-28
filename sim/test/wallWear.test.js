import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { setDetail } from '../src/qualityLevels.js';
import { addWallWear, PALE_ROOF, roofPaint, wallSurface } from '../src/wallWear.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name });

test('walls and roofs of buildings weather, and glass, lamps, paint and concrete that has its own wear do not', () => {
  for (const name of ['lm_matte', 'lm_concrete', 'oa_plaster_deck', 'oa_facade_house', 'oa_coloured']) assert.ok(wallSurface(name), name);
  for (const name of ['lm_glass', 'lm_lit', 'lm_street_paint', 'oa_glass', 'oa_wall_concrete', undefined]) assert.equal(wallSurface(name), undefined, String(name));
});

test('the wear goes into both shaders once, and a house keeps the colour of its panes', () => {
  setDetail('high');
  for (const name of ['lm_matte', 'oa_facade_house']) {
    const wall = named(name);
    addWallWear([wall]);
    addWallWear([wall]);
    const { vertexShader, fragmentShader } = ShaderLib.standard;
    const shader = { vertexShader, fragmentShader, uniforms: {} };
    wall.onBeforeCompile(shader);
    assert.match(shader.vertexShader, /vWallAt = \(/);
    assert.equal(shader.fragmentShader.match(/diffuseColor\.rgb = .*wallWear\(/g).length, 1);
    assert.equal(shader.fragmentShader.includes('sampledDiffuseColor.r > 0.1'), name === 'oa_facade_house');
    assert.ok(shader.uniforms.wallGrain);
  }
});

test('only bare concrete is stained: a painted wall keeps an even colour', () => {
  for (const [name, bare] of [['lm_concrete', true], ['lm_matte', false], ['oa_plaster_deck', false], ['oa_facade_house', false], ['oa_coloured', false]]) {
    const wall = named(name);
    addWallWear([wall]);
    assert.equal('WALL_BARE' in wall.defines, bare, name);
  }
});

// The mall roofs at San Bruno (paint 0.38) and El Cerrito Plaza (0.42) burned to white from above.
test('a pale flat roof is held down, and a dark one keeps its paint', () => {
  for (const dark of [0.05, 0.14, PALE_ROOF.from]) assert.equal(roofPaint(dark), dark);
  assert.ok(roofPaint(0.38) > 0.26 && roofPaint(0.38) < 0.28, `${roofPaint(0.38)}`);
  assert.ok(roofPaint(1) < PALE_ROOF.most);
  assert.ok(roofPaint(0.58) > roofPaint(0.42), 'a paler roof is still the paler one');
});

test('every quality level holds pale roofs down, once', () => {
  for (const level of ['performance', 'high']) {
    setDetail(level);
    for (const name of ['lm_matte', 'oa_facade_house', 'oa_coloured']) {
      const roof = named(name);
      addWallWear([roof]);
      addWallWear([roof]);
      const { vertexShader, fragmentShader } = ShaderLib.standard;
      const shader = { vertexShader, fragmentShader, uniforms: {} };
      roof.onBeforeCompile(shader);
      assert.equal(shader.fragmentShader.match(/roofPaint\( diffuseColor\.rgb/g)?.length, 1, `${level} ${name}`);
      assert.equal(shader.fragmentShader.match(/varying vec3 vWallUp;/g).length, 1);
    }
  }
  setDetail('high');
});

test('Light goes without the weather', () => {
  setDetail('performance');
  const wall = named('lm_matte');
  addWallWear([wall]);
  setDetail('high');
  assert.equal(wall.defines?.WALL_ON, undefined);
});
