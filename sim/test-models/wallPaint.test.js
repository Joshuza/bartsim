import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { MeshStandardMaterial, ShaderLib, Texture } from 'three';
import { addBuiltWear } from '../src/builtWear.js';
import { setDetail } from '../src/qualityLevels.js';
import { PAINTED, WALL_PAINT_URL } from '../src/wallPaint.js';

const FROM_LINE_M = 0.5, FROM_RAIL_M = 0.3;

test('every painted stretch starts and ends on our track, at its height', () => {
  const { points } = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url)));
  for (const [x0, z0, y0, x1, z1, y1, much] of PAINTED) {
    assert.ok(much > 0 && much <= 1);
    for (const [x, z, y] of [[x0, z0, y0], [x1, z1, y1]]) {
      const near = points.filter((p) => Math.hypot(p[1] - x, -p[2] - z) < FROM_LINE_M + 1);
      assert.ok(near.some((p) => Math.abs(p[3] - y) < FROM_RAIL_M), `${x}, ${z} at ${y}`);
    }
  }
});

test('walls and tunnel mouths get the paint in both shaders, a freeway deck does not', () => {
  setDetail('high');
  for (const [name, painted] of [['oa_wall_concrete', true], ['tunnel_headwall', true], ['oa_freeway_concrete', false]]) {
    const wall = Object.assign(new MeshStandardMaterial(), { name, map: new Texture() });
    addBuiltWear([wall]);
    const shader = { vertexShader: ShaderLib.standard.vertexShader, fragmentShader: ShaderLib.standard.fragmentShader, uniforms: {} };
    wall.onBeforeCompile(shader);
    assert.equal(shader.vertexShader.includes('vPaint'), painted, name);
    assert.equal('WEAR_WALL' in wall.defines || 'WEAR_HEADWALL' in wall.defines, painted, name);
  }
});

test('the picture of the paint is there, small, and goes online with the site', async () => {
  const picture = readFileSync(new URL(`../../assets${WALL_PAINT_URL}`, import.meta.url));
  assert.equal(picture.subarray(8, 12).toString(), 'WEBP');
  assert.ok(picture.length < 200_000);
  assert.ok(readFileSync(new URL('../scripts/site-files.mjs', import.meta.url), 'utf8').includes(WALL_PAINT_URL.slice(1)));
});
