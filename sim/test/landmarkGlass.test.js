import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { addLandmarkGlass } from '../src/landmarkGlass.js';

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
