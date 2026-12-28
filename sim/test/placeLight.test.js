// Daylight by place: where the tunnel mouths are, how deep a point lies behind one, and how the eye follows.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { DAYLIGHT } from '../src/config.js';
import { adapt, adaptStep, isPane, keepMarks, mouthsNear, PLACE, placeMouths, tunnelMouths } from '../src/placeLight.js';

const open = [[0, 500], [2000, 2300]]; // the line starts in the open, then runs through a tunnel
const mouths = tunnelMouths(open, 0, 9000);
const along = (s) => [0, 0, -s]; // a straight track north
/** Metres into the tunnel behind a mouth, as the shader works it out. */
const depth = (mouth, [x, y, z]) => mouth[0] * x + mouth[1] * y + mouth[2] * z + mouth[3];

test('only a mouth close by on either side counts, and the end of the line is none', () => {
  assert.deepEqual(mouthsNear(mouths, 450, false).mouths, [null, { s: 500, into: 1 }]);
  assert.deepEqual(mouthsNear(mouths, 560, true).mouths, [{ s: 500, into: 1 }, null]);
  assert.deepEqual(mouthsNear(mouths, 1200, true).mouths, [null, null]);
  assert.deepEqual(mouthsNear(mouths, 2100, false).mouths, [{ s: 2000, into: -1 }, { s: 2300, into: 1 }]);
});

test('depth behind a mouth grows into the tunnel, from either end of it', () => {
  placeMouths(mouthsNear(mouths, 560, true), along);
  assert.ok(Math.abs(depth(PLACE.mouthA, along(540)) - 40) < 1e-3);
  assert.ok(Math.abs(depth(PLACE.mouthA, along(480)) + 20) < 1e-3, 'outside it is less than nothing');
  assert.ok(depth(PLACE.mouthB, along(560)) > DAYLIGHT.rampM, 'no mouth ahead in a tunnel: dark that way');
  placeMouths(mouthsNear(mouths, 2100, false), along);
  assert.ok(Math.abs(depth(PLACE.mouthA, along(1990)) - 10) < 1e-3);
  assert.ok(Math.abs(depth(PLACE.mouthB, along(2320)) - 20) < 1e-3);
});

test('past a short tunnel it is day again, and past the one after', () => {
  const short = tunnelMouths([[0, 500], [600, 660], [760, 900], [2000, 2300]], 0, 9000);
  /** Metres into a tunnel, as the shader works it out. */
  const deepest = (s) => Math.max(...[PLACE.mouthA, PLACE.mouthB].map((mouth, i) => {
    const d = depth(mouth, along(s));
    const [end, next, nextEnd] = [PLACE.beyondA, PLACE.beyondB][i];
    return Math.max(Math.min(d, end - d), Math.min(d - next, nextEnd - d));
  }));
  for (const [from, sign] of [[450, 1], [630, -1]]) { // from either side of it
    placeMouths(mouthsNear(short, from, false), along);
    assert.ok(Math.abs(deepest(550) - 50) < 1e-3, 'the middle of the tunnel');
    assert.ok(deepest(sign > 0 ? 630 : 400) < 0, 'the open past it');
  }
  for (let from = 90; from < 500; from += 10) { // however far off, once its near mouth counts
    placeMouths(mouthsNear(short, from, false), along);
    assert.ok(deepest(630) < 0, `the open past it, seen from ${from}`);
  }
  placeMouths(mouthsNear(short, 450, false), along);
  assert.ok(Math.abs(deepest(710) - 50) < 1e-3, 'the next tunnel is dark');
  assert.ok(deepest(800) < 0, 'and the open past that');
  placeMouths(mouthsNear(short, 2100, false), along);
  assert.ok(deepest(800) > DAYLIGHT.rampM, 'the far end of a long tunnel does not count');
});

test('a camera held right at a mouth is still in the open', () => { // the outside view stops there as the train goes in
  const short = tunnelMouths([[0, 500], [588, 900]], 0, 9000);
  for (const mouth of short) {
    placeMouths(mouthsNear(short, mouth.s, false), along);
    const depths = [PLACE.mouthA, PLACE.mouthB].map((m) => depth(m, along(mouth.s - 20 * mouth.into)));
    assert.ok(Math.max(...depths) < 0, `the open before the mouth at ${mouth.s} is in daylight`);
  }
});

test('the eye reaches the day faster than the dark, and settles where things look as they are', () => {
  assert.ok(adaptStep(0, 1, 0.5) > 1 - adaptStep(1, 0, 0.5));
  assert.equal(adaptStep(0, 1, Infinity), 1);
  assert.deepEqual(adapt(1).day, 1);
  assert.equal(adapt(0).tunnel, 1);
  assert.ok(adapt(0).day > 1 && adapt(1).tunnel < 1);
});

test('panes are the clear smooth ones: not fiberglass, not frosted, not opaque', () => {
  const pane = (name, more) => isPane(new THREE.MeshStandardMaterial({ name, transparent: true, roughness: 0.08, ...more }));
  assert.ok(pane('stn_dc_glass') && pane('fotf_glass_side') && pane('stn_glass.s10170_s10200'));
  assert.ok(!pane('fiberglass_open') && !pane('stn_fiberglass') && !pane('fotf_glass_frit', { transparent: false }) && !pane('fotf_cab_visor'));
});

test("an opaque pixel of a car or a passenger in it tells the sun's shadow how much of its light came straight from the sun", async () => {
  const { ShaderChunk } = await import('three');
  assert.match(ShaderChunk.lights_fragment_begin, /sunLight = reflectedLight\.directDiffuse \+ reflectedLight\.directSpecular - beforeSun/);
  assert.match(ShaderChunk.opaque_fragment, /defined\( CAR_LIT \) \|\| defined\( RIDER \) \) && defined\( OPAQUE \)[\s\S]*gl_FragColor\.a = -1\.0 - saturate\( dot\( sunLight/);
});

test("a car's bare steel takes a station's light greyer, at the same brightness", async () => {
  const { ShaderChunk } = await import('three');
  assert.match(ShaderChunk.lights_fragment_begin, /#ifdef STEEL\s+steelGrey = 0\.75 \* dayLevels\.z;/);
  const greyed = /vec4 envMapColor = textureLod[^;]+;\s+#ifdef STEEL\s+envMapColor\.rgb = mix\( envMapColor\.rgb, vec3\( dot\( envMapColor\.rgb, vec3\( 0\.2126, 0\.7152, 0\.0722 \) \) \), steelGrey \);/g;
  assert.ok(ShaderChunk.envmap_physical_pars_fragment.match(greyed).length >= 2, 'the light on the side and what it mirrors');
});

test("a train's window in a station mirrors the hall where the ray ends, not a picture endlessly far away", () => {
  const chunk = THREE.ShaderChunk.envmap_physical_pars_fragment;
  const hall = chunk.slice(chunk.indexOf('if ( hall.w > 0.0 )'));
  assert.ok(chunk.indexOf('if ( hall.w > 0.0 )') > chunk.indexOf('reflectVec = transformDirectionByInverseViewMatrix'), 'after the ray is turned into the world');
  assert.match(chunk, /#if \( defined\( GLASS \) && defined\( CAR_LIT \) \) \|\| defined\( POLISH \)[^\n]*\s+if \( hall\.w > 0\.0 \)/, 'the trains\' panes and the polished station floors only');
  assert.match(hall, /reflectVec = end\.x \* across/);
  assert.deepEqual([...PLACE.hall], [0, 0, 0, 0], 'none until the camera is in a station');
});

test("from outside in daylight a train's window shows little of the saloon, which is dim against the day; under the lamps it shows more", () => {
  const glass = THREE.ShaderChunk.opaque_fragment.slice(THREE.ShaderChunk.opaque_fragment.indexOf('#if defined( GLASS ) && defined( STANDARD )'));
  assert.match(glass, /#ifdef CAR_LIT[^\n]*\s+float through;\s+if \( saloonLook\.x > 0\.5 \) \{[^\n]*\s+float inTheOpen = \( mix\( 1\.0, 0\.3\d*, hour\.x \) \+ 2\.8\d* \* hour\.y \) \/ \( 1\.0 \+ hour\.w \);/, 'the trains\' panes only: dark by day, and after dark brighter by what the saloon is not');
  assert.match(glass, /\sthrough = min\( \( 1\.0 - diffuseColor\.a \) \* mix\( 2\.6\d*, inTheOpen, sunHere \), 0\.95 \);/, 'underground by the lamps alone, and never over clear glass');
  assert.match(glass, /totalSpecular \/= 1\.0 \+ 2\.0 \* sunHere \* hour\.x \* dot\( totalSpecular,[^\n]+\/ oneFace;/, 'by day the mirrored sky levels off');
  assert.match(glass, /float pane = 1\.0 - through \* \( 1\.0 - mirrored \);/);
});

test('a pane leaves the mark of the floor behind it, and what is solid stays as it is', () => {
  const pane = new THREE.MeshStandardMaterial({ transparent: true, opacity: 0.35 });
  const floor = new THREE.MeshStandardMaterial();
  const added = new THREE.MeshBasicMaterial({ transparent: true, blending: THREE.AdditiveBlending });
  keepMarks([pane, floor, added]);
  assert.deepEqual([pane.blending, pane.blendSrc, pane.blendDst], [THREE.CustomBlending, THREE.SrcAlphaFactor, THREE.OneMinusSrcAlphaFactor], 'the colours mix as before');
  assert.deepEqual([pane.blendSrcAlpha, pane.blendDstAlpha], [THREE.ZeroFactor, THREE.OneFactor]);
  assert.equal(floor.blending, THREE.NormalBlending);
  assert.equal(added.blending, THREE.AdditiveBlending);
});

test('the closed halls under aerial stations take no sun and none of its shine', async () => {
  const { readFile } = await import('node:fs/promises');
  const source = await readFile(new URL('../src/placeLight.js', import.meta.url), 'utf8');
  const hall = source.slice(source.indexOf('#ifdef IN_HALL'));
  assert.match(hall.slice(0, hall.indexOf('#endif')), /sunHere = 0\.0;/);
  assert.match(source, /defined\( IN_HALL \)[^]*?gl_FragColor\.a = -1\.0;/);
  assert.match(source, /defined\( IN_HALL \) && defined\( RE_IndirectSpecular \)\n\tradiance \*=/, 'nor the sky in its tiles');
  const models = await readFile(new URL('../src/models.js', import.meta.url), 'utf8');
  assert.match(models, /lightAs\([^\n]*IN_HALL\.test[^\n]*'IN_HALL'\)/);
});
