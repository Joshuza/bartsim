import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib } from 'three';
import { addGroundDetail } from '../src/groundDetail.js';

const named = (name) => Object.assign(new MeshStandardMaterial(), { name });

test('the ground and the aerial trackbed get detail, and nothing else does', () => {
  const ground = named('red_ground_near_s500');
  const bed = named('concrete_open');
  const wall = named('oa_facade');
  addGroundDetail([ground, bed, wall]);
  assert.ok(ground.defines.GROUND_STRENGTH && bed.defines.GROUND_PALE);
  assert.equal(wall.defines?.GROUND_STRENGTH, undefined);
});

test('a stained concrete trackbed is paving whatever its colour: its brown was taken for straw', () => {
  const ground = named('red_ground_near_s500');
  const bed = named('concrete_open');
  addGroundDetail([ground, bed]);
  assert.equal(bed.defines.GROUND_PAVED, '1.0');
  assert.equal(ground.defines.GROUND_PAVED, '0.0');
});

test('the detail goes into both of three.js’s shaders', () => {
  const ground = named('far_ground');
  addGroundDetail([ground]);
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  ground.onBeforeCompile(shader);
  assert.match(shader.vertexShader, /vGroundM = \(/);
  assert.match(shader.fragmentShader, /diffuseColor\.rgb = groundDetail/);
});

test('far ground darkens only where one looks at it at a flat angle, so from high up there is no bright disc under the camera', () => {
  const ground = named('far_ground');
  addGroundDetail([ground]);
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  ground.onBeforeCompile(shader);
  // The shader's own line, read as JavaScript.
  const [, body] = shader.fragmentShader.match(/float farShare\(float along, float above\) \{([^}]*)\}/);
  const smoothstep = (a, b, x) => ((t) => t * t * (3 - 2 * t))(Math.min(1, Math.max(0, (x - a) / (b - a))));
  const share = new Function('along', 'above', 'smoothstep', 'sqrt', 'max', body);
  const farShare = (along, above) => share(along, above, smoothstep, Math.sqrt, Math.max);

  assert.equal(farShare(2000, 3), 1); // from the cab
  assert.equal(farShare(2000, -300), 1); // a hill higher than the eye
  assert.equal(farShare(100, 3), 0); // near the train
  assert.ok(farShare(1000, 2) > 0.4 && farShare(1000, 2) < 0.6);
  for (const along of [0, 300, 1000, 2000, 4000]) assert.equal(farShare(along, 2400), 0); // from 2,400 m up, 31 degrees or steeper
});
