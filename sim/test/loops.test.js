// Every looping sound at the moment it jumps back to its start, as Safari plays it, the strictest of the three (loopPlayer.js): the join
// may not be sharper than the sound itself, or it ticks each time round.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createHorn } from '../src/audio/horn.js';
import { startLoop } from '../src/audio/layers.js';
import { createPassingPlayer } from '../src/audio/passing.js';
import { FakeContext } from './fakeAudio.js';
import { joinOf } from './loopPlayer.js';

const RATES = [48000, 44100, 16000, 24000, 96000]; // browsers decode at the speakers' rate, a headset's included
const SPEEDS = [1, 0.87, 0.9437, 1.0037, 1.13]; // the wheels follow the speed by AUDIO.motorRateRange, and wander
const TICK_DB = 12; // this much sharper than the sound itself: bad joins measured 25 to 60, a made join of a chord up to 8
const { clips } = JSON.parse(readFileSync(new URL('../../assets/audio/manifest.json', import.meta.url), 'utf8'));

/** A steady chord that fits no loop a whole number of times: any join not made for it ticks. */
function chord(seconds, sampleRate) {
  const data = Float32Array.from({ length: Math.round(seconds * sampleRate) }, (_, i) => [235.3, 470.9, 1176.7].reduce((sum, hz) => sum + 0.2 * Math.sin((2 * Math.PI * hz * i) / sampleRate), 0));
  return { sampleRate, length: data.length, duration: data.length / sampleRate, numberOfChannels: 1, getChannelData: () => data };
}

/** The source a player starts, with the loop points it was given. */
function sourceOf(play) {
  const context = new FakeContext();
  play(context);
  return [...context.sources][0];
}

function noTick(source, speeds, what) {
  for (const speed of speeds) {
    const { join, most } = joinOf(source, speed);
    assert.ok(join < most + TICK_DB, `${what} at ${speed} times its speed: ${join.toFixed(1)} dB at the join, ${most.toFixed(1)} at most elsewhere`);
  }
}

test('no horn ticks as its held sound comes round', () => {
  for (const rate of RATES) {
    for (const { id, role, loop_s: loopS } of clips.filter((clip) => clip.loop_s)) {
      noTick(sourceOf((context) => createHorn(context, context.destination, () => ({ buffer: chord(loopS[1] + 0.3, rate), gain: 1, loopS }), { role }).press(true)), [1], `${id}, ${rate} Hz`);
    }
  }
});

test('no wheel, motor, air, rain or crowd loop ticks, at its own speed or any other', () => {
  for (const rate of RATES) {
    for (const seconds of [4, 5.003, 7.77, 10.0137, 28.1]) noTick(sourceOf((context) => startLoop(context, chord(seconds, rate), context.destination)), SPEEDS, `${seconds} s, ${rate} Hz`);
  }
});

test('the rush of a passing train does not tick', () => {
  const train = { id: 1, level: 1, speedMps: 30, side: 1, toStation: 0 };
  for (const rate of RATES) {
    noTick(sourceOf((context) => createPassingPlayer(context, [{ buffer: chord(5.004, rate), gain: 1 }], context.destination).update([train], 1, 20)), [1], `${rate} Hz`);
  }
});
