import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib, Texture } from 'three';
import { lightWindows } from '../src/litWindows.js';

const compiled = (name) => {
  const material = Object.assign(new MeshStandardMaterial(), { name, map: new Texture() });
  lightWindows([material]);
  const shader = { uniforms: {}, vertexShader: ShaderLib.physical.vertexShader, fragmentShader: ShaderLib.physical.fragmentShader };
  material.onBeforeCompile(shader, null);
  return shader;
};

test('the panes of the houses mirror the sky and glow at night', () => {
  const { fragmentShader, vertexShader } = compiled('oa_facade_house');
  for (const part of ['float paneMirror', 'roughnessFactor = mix', 'normal = normalize( normal + paneMirror', 'material.specularColorBlended = mix', 'totalEmissiveRadiance += hour.y', 'pane += paint.r']) assert.equal(fragmentShader.split(part).length, 2, part);
  assert.ok(vertexShader.includes('vWindowUpM = '));
  const order = ['float paneMirror', 'normal = normalize( normal + paneMirror', 'totalEmissiveRadiance += hour.y', 'material.specularColorBlended = mix'].map((part) => fragmentShader.indexOf(part));
  assert.deepEqual(order, [...order].sort((a, b) => a - b), 'each is worked out before it is used');
});

test('a lit curtain is looked for above the foot of a storey, where the dirt is as warm', () => {
  const { fragmentShader } = compiled('oa_facade_house');
  assert.match(fragmentShader, /step\( abs\( vMapUv\.y - 0\.5 \) > 0\.41 \? 0\.4 : 0\.27, 1\.0 - fract\( vMapUv\.y \* 24\.0 \) \)/, "the picture's v runs down");
});

test('the far city only glows: its windows are too small to mirror anything', () => {
  const { fragmentShader } = compiled('far_city');
  assert.ok(fragmentShader.includes('totalEmissiveRadiance += hour.y') && !fragmentShader.includes('paneMirror') && !fragmentShader.includes('pane +='));
});
