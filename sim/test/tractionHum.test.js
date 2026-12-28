// The motor hum follows the brake handle without switching on and off (src/audio/traction.js): its level glides
// as the brake leaves 0 and returns to it, and the first notch is quieter than a station stop on automatic, which is
// how the measured recordings were braked.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createTractionPlayer, soundMix } from '../src/audio/traction.js';
import { FOTF, LEGACY } from '../src/trains.js';

const FRAME_S = 1 / 60;
const FIRST_NOTCH = 0.2; // of five
const braking = (effort, speedMph = 20) => ({ speedMph, power: 0, electricBrake: effort, frictionBrake: 0 });

/** The hum's level at each frame of `seconds`, with the brake that `effortAt` gives. */
function levels(player, context, effortAt, seconds) {
  const out = [];
  for (let t = 0; t < seconds; t += FRAME_S) {
    context.currentTime += FRAME_S;
    player.update(braking(effortAt(t)), () => -30);
    out.push(player.level);
  }
  return out;
}
function player() {
  const param = () => ({ value: 0, setTargetAtTime() {} });
  const node = () => ({ gain: param(), frequency: param(), connect: (to) => to, start() {} });
  const context = { currentTime: 0, createOscillator: node, createGain: node };
  const map = { band_mph: 0.5, ride_reference_mph: 25, states: { brake: { tracks: [], motor_lines: [] } } };
  return [createTractionPlayer(context, map, 0, node()), context];
}

test('the hum takes about 0.3 s to come in and to go, not one or two frames', () => {
  const [hum, context] = player();
  levels(hum, context, () => 0, 1);
  const on = levels(hum, context, () => FIRST_NOTCH, 2);
  const off = levels(hum, context, () => 0, 2);
  const full = on.at(-1);
  const until = (list, is) => list.findIndex(is) * FRAME_S;
  const rise = until(on, (x) => x > 0.9 * full);
  const fall = until(off, (x) => x < 0.1 * full);
  assert.ok(rise > 0.2 && rise < 0.45, `in over ${rise.toFixed(2)} s`);
  assert.ok(fall > 0.2 && fall < 0.45, `out over ${fall.toFixed(2)} s`);
});

test('the first notch hums at half the level of a stop on automatic, and more brake never hums less', () => {
  const at = (effort, speed) => soundMix(braking(effort, speed)).brake;
  assert.ok(Math.abs(at(FIRST_NOTCH) - 0.5) < 0.01, `${at(FIRST_NOTCH)}`);
  for (const { performance: p } of [FOTF, LEGACY]) assert.equal(at(p.atoBrakeMph / p.serviceBrakeMph), 1, 'as recorded');
  for (let effort = 0; effort < 1; effort += 0.05) assert.ok(at(effort + 0.05) >= at(effort));
});

test('a stop keeps its hum as the friction brakes take over below 9 mph', () => {
  assert.equal(soundMix({ speedMph: 3, power: 0, electricBrake: 0.3, frictionBrake: 0.6 }).brake, 1);
});
