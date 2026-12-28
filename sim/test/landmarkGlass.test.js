import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { addFloodlight, addLandmarkGlass, floorsOf } from '../src/landmarkGlass.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name });
const compiled = (material) => {
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  material.onBeforeCompile(shader);
  return shader;
};

test('the landmarks glass goes darker and greyer, pane by pane, and mirrors more sky up high, once', () => {
  const glass = named('lm_glass');
  addLandmarkGlass([glass]);
  addLandmarkGlass([glass]);
  const { vertexShader, fragmentShader } = compiled(glass);
  assert.match(vertexShader, /vGlassFoot = vGlassAt\.y - modelMatrix\[ 3 \]\.y/);
  assert.equal(fragmentShader.match(/glassPane = seen/g).length, 1, 'each pane its own tone, once');
  assert.equal(fragmentShader.match(/radiance \*= mix\(/g).length, 1, 'more sky the higher it stands, once');
  assert.ok(fragmentShader.indexOf('glassPane = seen') < fragmentShader.indexOf('radiance *= mix('), 'the pane is known before its mirror');
  assert.match(glass.customProgramCacheKey(), /landmark glass/);
});

test('nothing but the landmarks glass changes: walls, lamps and the trains panes keep their shaders', () => {
  for (const name of ['lm_matte', 'lm_lit', 'oa_glass', 'windshield_glass_front', 'lm_glass_crown', undefined]) {
    const other = named(name);
    addLandmarkGlass([other]);
    assert.equal(other.onBeforeCompile, MeshStandardMaterial.prototype.onBeforeCompile, String(name));
  }
});

test('a shader it wraps keeps its own changes', () => {
  const glass = named('lm_glass');
  glass.onBeforeCompile = (shader) => (shader.fragmentShader += '\n// earlier');
  glass.customProgramCacheKey = () => 'earlier ';
  addLandmarkGlass([glass]);
  assert.match(compiled(glass).fragmentShader, /\/\/ earlier/);
  assert.equal(glass.customProgramCacheKey(), 'earlier landmark glass');
});

test('after dark a building is lit by whole floors of its own height, and the airport is lit on all of them', () => {
  const tower = { id: 'clorox', at: [0, 0, 10], floors: [3.91, 1.5] };
  const glass = named('lm_glass');
  addLandmarkGlass([glass], tower);
  const { fragmentShader, uniforms } = compiled(glass);
  assert.deepEqual(uniforms.glassFloors.value, floorsOf(tower));
  assert.match(fragmentShader, /totalEmissiveRadiance \+= hour\.y \* on/);
  const [height, from, share] = floorsOf(tower);
  assert.deepEqual([height, from], [3.91, 11.5], 'over its own foot, however its model is packed');
  assert.ok(share > 0 && share < 1, 'some of its floors');
  assert.notEqual(floorsOf(tower)[3], floorsOf({ id: 'ordway' })[3], 'and not the same ones as the next building');
  for (const id of ['sfo_terminals', 'sfo_international', 'sfo_airtrain_terminals']) assert.equal(floorsOf({ id })[2], 1, id);
  assert.equal(floorsOf().length, 4, 'a building nobody measured has floors too');
});

test('a floodlit wall is lit after dark, and no other wall is', () => {
  const [lit, plain] = [named('lm_floodlit'), named('lm_matte')];
  addFloodlight([lit, plain]);
  assert.match(compiled(lit).fragmentShader, /totalEmissiveRadiance \+= hour\.y \* diffuseColor/);
  assert.doesNotMatch(compiled(plain).fragmentShader, /hour\.y/);
});
