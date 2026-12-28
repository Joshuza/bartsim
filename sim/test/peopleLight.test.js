import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PEOPLE_LIGHT, RIDER_LIGHT, STATION_LIGHT } from '../src/peopleLight.js';

test('a rider in a car takes less of the station light than a person on a platform', () => {
  assert.ok(RIDER_LIGHT.fill < STATION_LIGHT.fill && RIDER_LIGHT.overhead < STATION_LIGHT.overhead);
  assert.ok(RIDER_LIGHT.fill + RIDER_LIGHT.overhead > 0, 'with none their hands went black');
  const [rider, platform] = PEOPLE_LIGHT.split('#else');
  assert.match(rider, /#ifdef RIDER/);
  assert.ok(rider.includes(`${RIDER_LIGHT.fill.toFixed(3)} + ${RIDER_LIGHT.overhead.toFixed(3)} *`));
  assert.ok(platform.includes(`${STATION_LIGHT.fill.toFixed(3)} + ${STATION_LIGHT.overhead.toFixed(3)} *`));
});

test("the sun's shadow takes light off someone on a platform by the smooth facing they are lit with, and leaves a rider's share alone", async () => {
  const { readFile } = await import('node:fs/promises');
  const { PEOPLE_SHADE } = await import('../src/peopleLight.js');
  assert.match(PEOPLE_SHADE, /^#if !defined\( RIDER \) && defined\( OPAQUE \) && NUM_DIR_LIGHTS > 0/);
  assert.match(PEOPLE_SHADE, /onPlatform = boarded < 1\.0;/, 'all the way in, placeLight.js gives the share');
  assert.match(PEOPLE_SHADE, /sunOverSky = 3\.20 \* saturate\( dot\( normal, directionalLights\[ 0 \]\.direction \) \);\s+gl_FragColor\.a = -1\.0 - sunOverSky \/ \( sunOverSky \+ 1\.0 \);/);
  const people = await readFile(new URL('../src/people.js', import.meta.url), 'utf8');
  assert.match(people, /#include <opaque_fragment>\\n\$\{PEOPLE_SHADE\}/, 'after the frame\'s alpha is written');
});
