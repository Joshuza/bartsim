// Lightning in a storm: a brief lift of the light at each strike, its thunder after it, and safe for people
// sensitive to flashes.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createLightning, LIGHTNING } from '../src/lightning.js';

/** Drives a lightning at 60 frames a second for this long; returns the lift each frame and the strikes. */
function drive(lightning, seconds, storm = true, fromS = 0) {
  const lifts = [];
  const strikes = [];
  for (let frame = 0; frame < seconds * 60; frame++) {
    const clockS = fromS + frame / 60;
    lifts.push(lightning.update(clockS, storm));
    if (lightning.thunder) strikes.push({ clockS, ...lightning.thunder });
  }
  return { lifts, strikes };
}

test('a storm has a strike now and then, each with its thunder after it; other weather has none', () => {
  const { strikes, lifts } = drive(createLightning(() => 0.1), 300);
  assert.ok(strikes.length >= 5, `a few strikes in five minutes, got ${strikes.length}`);
  for (const strike of strikes) assert.ok(strike.delayS > 0, 'the thunder comes after the flash, at the speed of sound');
  assert.ok(Math.max(...lifts) > 0);
  const calm = drive(createLightning(() => 0.1), 300, false);
  assert.equal(calm.strikes.length, 0);
  assert.equal(Math.max(...calm.lifts), 0);
});

test('a near strike lifts the light much more than a far one, whose glow is faint', () => {
  const near = drive(createLightning(() => 0.1), 80); // under the near share: every strike is near
  const far = drive(createLightning(() => 0.9), 80);
  assert.ok(near.strikes.length && near.strikes.every((s) => s.near));
  assert.ok(far.strikes.length && far.strikes.every((s) => !s.near));
  assert.ok(Math.max(...far.lifts) <= LIGHTNING.lift.far + 1e-9);
  assert.ok(Math.max(...near.lifts) > 5 * Math.max(...far.lifts));
  const nearDelay = Math.max(...near.strikes.map((s) => s.delayS));
  const farDelay = Math.min(...far.strikes.map((s) => s.delayS));
  assert.ok(nearDelay < farDelay, 'a near clap follows its flash sooner');
});

test('each strike is one brief lift, so the light never flashes more than three times a second (WCAG 2.3.1)', () => {
  const { lifts } = drive(createLightning(Math.random), 600);
  // A flash is a rise and fall of the light; count the rises that start from the dark.
  const rises = [];
  for (let i = 1; i < lifts.length; i++) if (lifts[i - 1] < 0.01 && lifts[i] >= 0.01) rises.push(i / 60);
  assert.ok(rises.length > 3);
  for (let i = 1; i < rises.length; i++) assert.ok(rises[i] - rises[i - 1] >= LIGHTNING.gapS[0] - 0.1, 'strikes far apart');
  let lit = 0;
  for (const lift of lifts) if (lift >= 0.01) lit++;
  assert.ok(lit / rises.length / 60 < 1.5, 'each lift is over within about a second');
});

test('a jump of the clock (a new trip, a skip) makes no strike', () => {
  const lightning = createLightning(() => 0.1);
  drive(lightning, 2);
  assert.equal(lightning.update(5000, true), 0);
  assert.equal(lightning.thunder, null);
});
