// The mirror in wet level ground (src/wetReflection.js). Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { ShaderChunk } from 'three';
import { WET_MARK } from '../src/placeLight.js';
import { MARCH_FRAGMENT, WET, WET_GLSL, mirrorsNow } from '../src/wetReflection.js';

test('the wet mirror is drawn on High and Best only, in rain, where daylight reaches', () => {
  assert.equal(WET.levels.performance, null);
  assert.equal(WET.levels.balanced, null);
  assert.ok(WET.levels.high.steps > 0 && WET.levels.best.steps >= WET.levels.high.steps);
  assert.equal(mirrorsNow('high', 0.7, 1), true);
  assert.equal(mirrorsNow('best', 1, 0.4), true);
  assert.equal(mirrorsNow('balanced', 1, 1), false, 'not below High');
  assert.equal(mirrorsNow('high', 0, 1), false, 'dry');
  assert.equal(mirrorsNow('best', 1, 0), false, 'deep in a tunnel nothing is wet');
});

test('level wet ground marks its water film in the frame\'s alpha, between the cars\' mark and the rest', () => {
  assert.ok(WET_MARK > 0 && WET_MARK < 0.5, 'a film marks above -0.5, which is a car\'s (ambientOcclusion.js)');
  assert.match(ShaderChunk.lights_physical_fragment, /float wetFilm = 0\.0;/);
  assert.match(ShaderChunk.lights_physical_fragment, /float level = pow\( faceUp, 8\.0 \);[\s\S]*wetFilm = wetHere \* level \* paving \* mix\( [0-9.]+, 1\.0, puddle \);/, 'the film on level paving only, and most of it in the puddles');
  assert.match(ShaderChunk.opaque_fragment, /if \( wetFilm > 0\.02 && abs\( gl_FragColor\.a - 1\.0 \) < 0\.01 \) gl_FragColor\.a = - [0-9.]+ \* wetFilm;/, 'never over a light source\'s mark');
});

test('rain leaves one even film on paving, and soft puddles in its low places that lie still', () => {
  const wet = ShaderChunk.lights_physical_fragment, wear = readFileSync(new URL('../src/builtWear.js', import.meta.url), 'utf8');
  assert.match(wet, /ground = \( cameraPosition - vViewPosition \* mat3\( viewMatrix \) \)\.xz/, 'laid on the world, so it stays put as the train goes by');
  assert.match(wet, /if \( wetHere \* level \* paving > 0\.02 \) \{/, 'a dry day works out neither puddles nor rings');
  assert.doesNotMatch(wet, /saloonLook/, 'the same wet at every quality level');
  assert.match(wet, /#ifdef GROUND_PAVED[^#]*paving = GROUND_PAVED;/, 'grass and earth drain');
  const [, from, full] = wet.match(/puddle = smoothstep\( ([0-9.]+), ([0-9.]+), wetLow - /).map(Number);
  assert.ok(full - from >= 0.4, 'a soft shore, no cut edge');
  assert.match(ShaderChunk.common, /wetLow = -1\.0/, 'no puddle where nothing says that the ground lies low');
  assert.equal(wear.match(/wetLow = lieAt\(/g).length, 4, 'streets, freeways, sidewalks and the trackbed say so');
  assert.match(wet, /if \( near > 0\.0 \) \{[^}]*dropRings/, 'the drops\' rings are drawn close to the eye only, so nothing far off shimmers');
});

test('the wet mirror fades out at the screen\'s edges, with distance and where the ray turns back to the camera, so nothing pops', () => {
  assert.match(MARCH_FRAGMENT, /float edge = smoothstep\(0\.0, EDGE, min\(min\(uv\.x, 1\.0 - uv\.x\), min\(uv\.y, 1\.0 - uv\.y\)\)\);/);
  assert.match(MARCH_FRAGMENT, /float back = 1\.0 - smoothstep\(0\.0, 0\.4, r\.z\);/);
  assert.ok(MARCH_FRAGMENT.includes('float far = 1.0 - smoothstep(0.6, 1.0, float(i) / float(STEPS));'));
  assert.match(MARCH_FRAGMENT, /0\.02 \+ 0\.98 \* pow\(1\.0 - /, 'water\'s Fresnel (Schlick, F0 0.02)');
});

test('the tone-map pass mixes the mirror in only on pixels marked wet', () => {
  assert.match(WET_GLSL, /if \(wetOn < 0\.5 \|\| mark > -0\.01 \|\| mark < -0\.5\) return color;/);
  const grade = readFileSync(new URL('../src/grade.js', import.meta.url), 'utf8');
  assert.match(grade, /wetMirrored\(gl_FragColor\.rgb \* occlusionAt\(vUv, gl_FragColor\.a\) \* contactAt\(vUv\), vUv, gl_FragColor\.a\)/);
});

test('the wet mirror is tuned stronger than bare Fresnel, against the 2018 rain ride from platform height', () => {
  assert.ok(WET.gain >= 3, 'at 1 the poles and the train barely showed in the puddles');
  assert.ok(MARCH_FRAGMENT.includes('min(1.0, film * fresnel * gain)'), 'never more than a whole mirror');
});

test('a polished floor outside its hall\'s box keeps only the probe\'s lamps and a haze', () => {
  const env = ShaderChunk.envmap_physical_pars_fragment;
  assert.match(env, /hallShare = 1\.0 - smoothstep\( 0\.0, 1\.5, /, 'the hall\'s picture gives way over 1.5 m outside the box');
  assert.match(env, /paneAt = clamp\( paneAt, hallMin/, 'just outside, the box is read from its nearest side');
  assert.match(env, /if \( hallShare < 1\.0 \) \{[^}]*roughnessToMip\( 1\.0 \)[^}]*mix\( mix\( haze, envMapColor\.rgb, lamp \), envMapColor\.rgb, hallShare \)/, 'outside, the lamps stay and the rest is a haze');
});

test('the floor mirrors clearly at a thing\'s foot and softer the farther it lies (Downtown Berkeley)', () => {
  const env = ShaderChunk.envmap_physical_pars_fragment;
  assert.match(env, /hallRough = max\( roughness, min\( 1\.0, 0\.50 \* length\( end - paneAt \) \/ max\( length\( end \), 1\.0 \) \) \);/);
  assert.match(env, /if \( hallRough > roughness \) envMapColor = textureLod\( envMap, envMapRotation \* reflectVec, roughnessToMip\( hallRough \) \);/, 'the probe is read again at that roughness');
  assert.match(env, /vec4 envMapColor = textureLod\( envMap, envMapRotation \* reflectVec, roughnessToMip\( roughness \) \);/, 'three.js\'s own read stays, for saloonGlass.js');
});

test('in rain the march is jittered and its allowance grows with the step', () => {
  assert.ok(MARCH_FRAGMENT.includes('gap < 0.50 + stepM'));
  assert.ok(MARCH_FRAGMENT.includes('float jitter = '));
});
