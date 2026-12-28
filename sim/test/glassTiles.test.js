// The glass tile pictures of South San Francisco change with where one looks from.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib, Texture } from 'three';
import { changeWithAngle } from '../src/glassTiles.js';

const picture = (name) => Object.assign(new MeshStandardMaterial(), { name, map: new Texture() });
const compile = (material) => {
  const shader = { uniforms: {}, vertexShader: ShaderLib.physical.vertexShader, fragmentShader: ShaderLib.physical.fragmentShader };
  material.onBeforeCompile(shader, null);
  return shader;
};

test('each picture holds a second one, of the same station, and shows one or the other by the angle', () => {
  const grove = picture('stn_ss_picture_grove.s-8074_s-8031');
  const wharf = picture('stn_ss_picture_wharf.s-8159_s-8116');
  changeWithAngle([grove, wharf]);
  const { uniforms, fragmentShader } = compile(grove);
  assert.equal(uniforms.secondPicture.value, wharf.map);
  wharf.map = new Texture(); // textures.js may put a smaller copy in its place
  assert.equal(uniforms.secondPicture.value, wharf.map);
  assert.ok(!fragmentShader.includes('#include <map_fragment>') && fragmentShader.includes('texture2D( secondPicture'));
  assert.equal(grove.customProgramCacheKey(), wharf.customProgramCacheKey());
});

test('the plain boards, a picture without its second and every other wall stay as they are', () => {
  const others = [picture('stn_ss_picture_boards.s-8031_s-7988'), picture('stn_ss_picture_house'), picture('stn_ss_wall')];
  const before = others.map((m) => m.onBeforeCompile);
  changeWithAngle(others);
  assert.deepEqual(others.map((m) => m.onBeforeCompile), before);
});

test('a picture turns as a whole, and the pale scenes are deepened but not the night', () => {
  const house = picture('stn_ss_picture_house.s-8074_s-8031');
  const night = picture('stn_ss_picture_night.s-8074_s-8031');
  changeWithAngle([house, night]);
  const { uniforms, fragmentShader } = compile(house);
  assert.match(fragmentShader, /tileAt \+= \( 0\.5 - vMapUv\.x \) \* tileWide/);
  const [power, , nightPower, nightGain] = uniforms.tileDeeper.value;
  assert.ok(power > 1.3);
  assert.deepEqual([nightPower, nightGain], [1, 1]);
  assert.deepEqual(compile(night).uniforms.tileDeeper.value.slice(0, 2), [1, 1]);
});
