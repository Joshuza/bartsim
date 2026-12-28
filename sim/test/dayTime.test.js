// The light outside follows the clock, and at 15:00 it is the light the sim always had.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { DAYLIGHT } from '../src/config.js';
import { clockS, dayAt, HELD_UP, LOOKS, sunPlace } from '../src/dayTime.js';
import { skiesBetween } from '../src/environment.js';
import { farPoints } from '../src/farLights.js';

const at = (text) => dayAt(clockS(text));

test('at 15:00 the sun, its colour and the haze are those of config.js', () => {
  const { direction, sun, sky, view, lamps, warm, haze } = at('15:00');
  const length = Math.hypot(...DAYLIGHT.sunDirection);
  direction.forEach((v, i) => assert.ok(Math.abs(v - DAYLIGHT.sunDirection[i] / length) < 1e-9));
  assert.deepEqual([sun, sky, view, lamps], [1, 1, 1, 0]);
  new THREE.Color(DAYLIGHT.sunColour).toArray().forEach((v, i) => assert.ok(Math.abs(v - warm[i]) < 1e-3, `sun ${i}: ${v}`));
  new THREE.Color(DAYLIGHT.hazeColour).toArray().forEach((v, i) => assert.ok(Math.abs(v - haze[i]) < 1e-3, `haze ${i}: ${v}`));
});

test('the sun rises and sets when NOAA says it does on 6 March: 6:35 and 18:09', () => {
  const height = (text) => sunPlace(clockS(text)).up;
  assert.ok(height('6:33') < -0.83 && height('6:37') > -0.83);
  assert.ok(height('18:07') > -0.83 && height('18:11') < -0.83);
  assert.ok(Math.abs(height('12:10') - 46.6) < 1);
});

test('it is night at 23:00 and at 05:30, and the lamps are on', () => {
  for (const { sun, sky, lamps } of [at('23:00'), at('05:30')]) {
    assert.equal(sun, 0);
    assert.ok(sky < 0.1);
    assert.equal(lamps, 1);
  }
});

test('the light changes without a jump through the whole day', () => {
  let last = dayAt(0);
  for (let s = 60; s <= 86400; s += 60) {
    const now = dayAt(s);
    for (const key of ['sun', 'sky', 'view', 'lamps']) assert.ok(Math.abs(now[key] - last[key]) < 0.08, `${key} at ${s}`);
    assert.ok(now.direction.every((v, i) => Math.abs(v - last.direction[i]) < 0.012), `sun at ${s}`);
    last = now;
  }
});

test('the light is worked out once a step, so a frame that asks again makes nothing new', () => {
  const at1730 = clockS('17:30');
  assert.equal(dayAt(at1730 + 4), dayAt(at1730));
  assert.notEqual(dayAt(at1730 + 20), dayAt(at1730));
});

test('the rows run from high to low', () => LOOKS.forEach((row, i) => assert.ok(i === 0 || row.up < LOOKS[i - 1].up)));

test('the extra skies are fetched only for a trip that comes near their time of day', () => {
  const skies = [{ url: 'afternoon', sunAt: HELD_UP }, ...DAYLIGHT.lowSkies];
  const asked = (from, ahead = 900) => skiesBetween(skies, clockS(from), clockS(from) + ahead).map(({ url }) => url);
  assert.deepEqual(asked('15:00'), ['afternoon']);
  assert.deepEqual(asked('12:00'), ['afternoon']);
  assert.deepEqual(asked('23:00'), [DAYLIGHT.lowSkies.at(-1).url]);
  for (const time of ['06:30', '17:30', '19:00']) assert.ok(asked(time, 0).length <= 2, `${time}: the start waits for two at most`);
});

test('the far lights stand where their file says', () => {
  const bytes = new ArrayBuffer(24 + 16);
  new Float32Array(bytes, 0, 6).set([-100, 5, 200, 2, 0.5, 3]);
  new Uint16Array(bytes, 24).set([0, 0, 0, 0, 10, 4, 1, 2]);
  const points = farPoints(bytes, new THREE.Material());
  points.updateMatrixWorld();
  const { position, kind } = points.geometry.attributes;
  const second = new THREE.Vector3().fromBufferAttribute(position, 1).applyMatrix4(points.matrixWorld);
  assert.deepEqual(second.toArray(), [-80, 7, 203]);
  assert.equal(kind.getX(1), 2);
});
