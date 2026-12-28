import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { addWaterSurface } from '../src/waterSurface.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name });
const compiled = (material) => {
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  material.onBeforeCompile(shader);
  return shader.fragmentShader;
};

test('only the Bay gets the water surface', () => {
  const water = named('bay_water');
  const ground = named('red_ground_near_s500');
  addWaterSurface([water, ground]);
  assert.equal(water.customProgramCacheKey(), 'bay water');
  assert.notEqual(ground.customProgramCacheKey(), 'bay water');
});

test('the waves are read at two sizes and fade with distance, and the mirror is capped', () => {
  const water = named('bay_water');
  addWaterSurface([water]);
  const shader = compiled(water);
  assert.match(shader, /vNormalMapUv \* 0\.37/);
  assert.match(shader, /smoothstep\( 120\.0, 1500\.0, length\( vViewPosition \) \)/);
  assert.match(shader, /pow\( 1\.0 - saturate\( dot\( normal, geometryViewDir \) \), 5\.0 \), 0\.30 \)/);
  assert.ok(shader.indexOf('outgoingLight = reflectedLight') < shader.indexOf('#include <opaque_fragment>'));
});

test('the sky is read from at least 17.5 degrees up, as a wave face turned to the eye shows it', () => {
  const water = named('bay_water');
  addWaterSurface([water]);
  const [, lowest] = compiled(water).match(/max\( 0\.0, ([0-9.]+) - dot\( seen, waterUp \) \)/);
  assert.ok(Math.abs(Math.asin(Number(lowest)) * (180 / Math.PI) - 17.5) < 0.2);
});
