// Tests for the ambient occlusion and the shadow under the train (src/ambientOcclusion.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PerspectiveCamera, Scene } from 'three';
import { CONTACT, OCCLUSION, OCCLUSION_GLSL, OcclusionPass, occlusionUniforms } from '../src/ambientOcclusion.js';
import { EFFECT_LEVELS } from '../src/renderQuality.js';

test('the tone-map pass gets both the occlusion and the shadow under the train', () => {
  assert.match(OCCLUSION_GLSL, /vec3 occlusionAt\(vec2 uv, float mark\)/);
  assert.match(OCCLUSION_GLSL, /float contactAt\(vec2 uv\)/);
  const uniforms = occlusionUniforms();
  assert.equal(uniforms.contactFromView.value.length, CONTACT.maxCars);
  assert.equal(uniforms.contactLength.value.length, CONTACT.maxCars);
});

test('every effects level has occlusion settings, and Performance has none', () => {
  for (const level of EFFECT_LEVELS) assert.ok(level in OCCLUSION.levels, level);
  assert.equal(OCCLUSION.levels.performance, null);
  assert.ok(OCCLUSION.levels.high.directions * OCCLUSION.levels.high.steps > OCCLUSION.levels.balanced.directions * OCCLUSION.levels.balanced.steps);
});

test('the shadow under a car starts below its floor, so the cab floor stays clear', () => {
  assert.ok(CONTACT.fromBelowM > 0);
  assert.ok(CONTACT.halfWidthM < 1.6, 'inside the 3.2 m body');
});

test('only the cab view keeps its light close to the camera, and switching compiles nothing', () => {
  const pass = new OcclusionPass(new Scene(), new PerspectiveCamera(), occlusionUniforms());
  const materials = [OCCLUSION.levels.high, OCCLUSION.levels.balanced].map((level) => pass.occlusionMaterial(level));
  const read = () => materials.map((m) => m.uniforms.inCab.value);
  const versions = materials.map((m) => m.version);
  assert.deepEqual(read(), [1, 1], 'a trip starts in the cab');
  pass.inCab = false;
  assert.deepEqual(read(), [0, 0]);
  pass.inCab = true;
  assert.deepEqual(read(), [1, 1]);
  assert.deepEqual(materials.map((m) => m.version), versions, 'the same shaders');
  for (const m of materials) assert.match(m.fragmentShader, /max\(1\.0 - inCab, smoothstep\(2\.5, 4\.0, distance\)\)/);
});

test("a car's pixel loses just the sun's own light in shade, and everything else an open-air surface's share", () => {
  assert.match(OCCLUSION_GLSL, /float open = mix\(1\.0, sum \/ weights, occlusionStrength\);/, 'the corners keep their occlusion');
  assert.match(OCCLUSION_GLSL, /float share = clamp\(mark < -0\.5 \? -1\.0 - mark : \(1\.0 - sun \/ weights\) \/ lost, 0\.0, 0\.95\);/, 'both take the shade of one colour');
  assert.match(OCCLUSION_GLSL, /return open \* \(1\.0 - sunToSky \/ \(sunToSky \+ 1\.0\) \* lost\);/, 'shade keeps more of the blue than of the red');
  assert.match(OCCLUSION_GLSL, /if \(mark < -0\.5\) open = max\(open, 0\.45\);/, 'but none in a car goes darker than in a tunnel');
});

test('turning the occlusion off gives its buffers back, and turning it on sizes them again', () => {
  const pass = new OcclusionPass(new Scene(), new PerspectiveCamera(), occlusionUniforms());
  pass.setSize(3024, 1964); // a full-screen retina frame
  pass.setLevel('high', 2);
  const on = [pass.raw, pass.blurred, pass.distances].map((t) => [t.width, t.height]);
  assert.deepEqual(on[0], [1512, 982]);
  pass.setLevel('performance', 2);
  for (const t of [pass.raw, pass.blurred, pass.distances]) assert.deepEqual([t.width, t.height], [1, 1]);
  pass.setLevel('balanced', 2);
  assert.deepEqual([pass.raw.width, pass.raw.height], [756, 491]);
});

test('a horizon keeps the square of its sine of the light, so a trim leaves no black smudge and a corner is not black', () => {
  const { fragmentShader } = new OcclusionPass(new Scene(), new PerspectiveCamera(), occlusionUniforms()).occlusionMaterial(OCCLUSION.levels.high);
  assert.match(fragmentShader, /covered \+= horizon \* horizon;/);
  // The light kept beside a straight wall whose top stands this many times as high over the surface as the point is far from it
  const kept = (rise) => {
    const sines = Array.from({ length: 360 }, (_, k) => Math.max(0, Math.cos((k * Math.PI) / 180)) * rise).map((slope) => slope / Math.hypot(slope, 1));
    return 1 - (OCCLUSION.intensity * sines.reduce((sum, sine) => sum + Math.max(0, sine - OCCLUSION.sineBias) ** 2, 0)) / 360;
  };
  assert.ok(kept(1) > 0.8, 'as far from a trim as the trim is deep, most of the light stays');
  assert.ok(kept(1e6) > 0.35 && kept(1e6) < 0.5, 'a square corner loses over half');
});
