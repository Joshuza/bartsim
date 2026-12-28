// The Phone level, the test version for phones: below Light, never offered to a computer.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LEVELS } from '../src/qualityLevels.js';
import { recommendQuality } from '../src/recommendQuality.js';
import { createRenderQuality } from '../src/renderQuality.js';
import { levelsAsked } from '../src/ui/qualityScreen.js';
import { SETTINGS, defaultSettings, deviceDefaults, withSetting } from '../src/ui/settings.js';
import { DEFAULT_TRIP, PHONE_TRIP } from '../src/ui/trip.js';

const iphone = { coarsePointer: true, width: 393, height: 852 };

test('the Phone level is the lightest, with no shadows, a shorter view and pictures at half size from 512 px', () => {
  assert.equal(Object.keys(LEVELS)[0], 'phone');
  const { phone, performance: light } = LEVELS;
  assert.ok(phone.settings.drawDistanceM < light.settings.drawDistanceM);
  assert.ok(phone.halfFromPx <= 512);
  assert.equal(phone.mirrorScale, 0);
  assert.ok(phone.peopleMost < light.peopleMost && phone.traffic < light.traffic);
  assert.ok(phone.nearTown < 1 && Object.values(LEVELS).every((level) => level === phone || level.nearTown === 1), 'only Phone fetches a shorter stretch of the near town');
});

test('no computer is recommended the Phone level, however weak', () => {
  for (const machine of [{ chip: 'SwiftShader' }, { chip: 'Intel HD Graphics 520', memoryGB: 2, cores: 2 }, {}]) {
    assert.notEqual(recommendQuality(machine), 'phone');
  }
  assert.equal(recommendQuality({ memoryGB: 4 }), 'performance');
});

test('a phone playing the test version starts at the Phone level; other phones and computers start as before', () => {
  const start = deviceDefaults({ ...iphone, phoneTest: true });
  assert.equal(start.renderQuality, 'phone');
  assert.equal(start.drawDistanceM, LEVELS.phone.settings.drawDistanceM);
  assert.equal(start.renderScale, LEVELS.phone.settings.renderScale);
  assert.equal(deviceDefaults(iphone).renderQuality, undefined);
  assert.deepEqual(deviceDefaults({ coarsePointer: false, width: 1512, height: 982 }), {});
  assert.deepEqual(deviceDefaults({ coarsePointer: false, width: 1512, height: 982, phoneTest: true }), {}, 'the flag alone does not make a computer a phone');
});

test('the first ride on a phone asks with Phone first, and on a computer as before', () => {
  assert.deepEqual(levelsAsked({ renderQuality: 'phone' }, 'phone'), { ids: ['phone', 'performance', 'balanced'], picked: 'phone' });
  assert.deepEqual(levelsAsked(defaultSettings(), 'balanced').ids, ['performance', 'balanced', 'high']);
});

test('a Phone level saved on a computer, or asked for in its address, reads as Auto there', () => {
  assert.ok(!SETTINGS.renderQuality.options.includes('phone'));
  assert.equal(withSetting(defaultSettings(), 'renderQuality', 'phone').renderQuality, 'auto');
  assert.equal(withSetting(defaultSettings(), 'renderQuality', 'performance').renderQuality, 'performance');
});

test('the Phone level draws at most one pixel a CSS pixel, on a phone screen of three', () => {
  assert.equal(createRenderQuality().configure('phone', 3, LEVELS.phone.settings.renderScale), LEVELS.phone.settings.renderScale);
});

test('the test version starts in the subway from Embarcadero toward Millbrae, computers where they did', () => {
  assert.deepEqual(PHONE_TRIP, { line: 'red', direction: 'south', from: 'Embarcadero' });
  assert.equal(DEFAULT_TRIP.from, 'Downtown Berkeley');
});
