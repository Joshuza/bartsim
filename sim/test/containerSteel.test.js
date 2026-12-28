import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { addContainerSteel } from '../src/containerSteel.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name });
const compiled = (material) => {
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  material.onBeforeCompile(shader);
  return shader;
};

test('only the containers get the steel', () => {
  const box = named('lm_container');
  const crane = named('lm_metal');
  addContainerSteel([box, crane]);
  assert.equal(box.customProgramCacheKey(), 'container steel');
  assert.notEqual(crane.customProgramCacheKey(), 'container steel');
});

test('every anchor is found, so the paint, ribs and weather all reach the shader', () => {
  const box = named('lm_container');
  addContainerSteel([box]);
  const { vertexShader, fragmentShader } = compiled(box);
  assert.match(vertexShader, /#include <project_vertex>\s+vSteelAt =/);
  assert.match(fragmentShader, /void readSteel\(\)/);
  assert.match(fragmentShader, /readSteel\(\);\s+diffuseColor\.rgb = weathered\( diffuseColor\.rgb \);/);
  assert.match(fragmentShader, /#include <normal_fragment_maps>\s+normal = normalize\( normal \+ 0\.55 \* steelRibs/);
});

test('the ribs keep the ISO pitch of 278 mm and fade before they are thinner than a pixel', () => {
  const box = named('lm_container');
  addContainerSteel([box]);
  const { fragmentShader } = compiled(box);
  assert.match(fragmentShader, /steelU = dot\( vSteelAt, steelAlong \) \/ 0\.278;/);
  assert.match(fragmentShader, /smoothstep\( 0\.25, 0\.60, fwidth\( steelU \) \)/);
});
