import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { Color, MeshStandardMaterial, ShaderLib } from 'three';
import { addLawns } from '../src/lawns.js';
import { setDetail } from '../src/qualityLevels.js';
import { addWallWear } from '../src/wallWear.js';

const named = (name, vertexColors = true) => Object.assign(new MeshStandardMaterial({ vertexColors }), { name });

test('the lawns behind the houses take the ground’s grass, beside the walls’ own wear', () => {
  setDetail('high');
  const wall = named('oa_facade_house');
  addWallWear([wall]);
  addLawns([wall]);
  addLawns([wall]);
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  wall.onBeforeCompile(shader);
  assert.equal(shader.fragmentShader.match(/diffuseColor\.rgb = yard\(/g).length, 1);
  assert.match(shader.fragmentShader, /diffuseColor\.rgb = .*wallWear\(/);
  assert.match(shader.fragmentShader, /if \( onYard \) normal = /);
  assert.match(shader.vertexShader, /vLawnUp = /);
  assert.ok(shader.uniforms.groundCloseUp && shader.uniforms.wallGrain);
  assert.match(wall.customProgramCacheKey(), /wall wear.*lawns/);
});

test('only house walls with painted faces can hold a lawn', () => {
  const [roof, plain] = [named('oa_coloured'), named('oa_facade_house', false)];
  addLawns([roof, plain]);
  assert.equal(roof.defines?.LAWNS, undefined);
  assert.equal(plain.defines?.LAWNS, undefined);
});

test('every tan of the bare yards falls in the earth window and no lawn does', () => {
  const wall = named('oa_facade_house');
  addLawns([wall]);
  const { vertexShader, fragmentShader } = ShaderLib.standard;
  const shader = { vertexShader, fragmentShader, uniforms: {} };
  wall.onBeforeCompile(shader);
  const limit = (what, sign) => Number(shader.fragmentShader.match(new RegExp(`${what.replace('.', '\\.')} ${sign} ([0-9.]+)`))[1]);
  const isEarth = ([r, g, b]) => [['paint.r', r], ['tint.x', g / r], ['tint.y', b / g]].every(([what, v]) => v > limit(what, '>') && v < limit(what, '<'));
  const yards = readFileSync(new URL('../../blender/house_yards.py', import.meta.url), 'utf8');
  const { LAWNS, EARTHS } = yards.match(/^LAWNS, EARTHS = (?<LAWNS>\(\(.*?\)\)), (?<EARTHS>\(\(.*?\)\))$/m).groups;
  const paints = (list) => [...list.matchAll(/(\d+), (\d+), (\d+)/g)].map((m) => new Color(`rgb(${m.slice(1)})`).toArray());
  assert.ok(paints(EARTHS).length >= 3 && paints(EARTHS).every(isEarth));
  assert.ok(paints(LAWNS).length && !paints(LAWNS).some(isEarth));
});
