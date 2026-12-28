// A train passing on the other track: its sound follows the train as it is drawn (src/audio/listener.js toTrain,
// passing.js, rollingBy.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { loudestMomentS } from '../src/audio/layers.js';
import { createListener } from '../src/audio/listener.js';
import { createPassingPlayer, rushLevel, rushOf } from '../src/audio/passing.js';
import { leftToStation, STATION_ZONE_M } from '../src/audio/opposite.js';
import { wheelsOf } from '../src/audio/rollingBy.js';
import { createTrack } from '../src/track.js';
import { FakeContext, recording } from './fakeAudio.js';

const LENGTH = 4000;
const TRAIN_M = 214;
const HEARING_M = 600;
const FRAME_S = 1 / 30;
const CLIP = recording(5, 8000);
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214 });
const line = (at) => createTrack({ points: Array.from({ length: LENGTH / 2 + 1 }, (_, i) => [i * 2, ...at(i * 2)]), stations: [station('A', 0), station('B', 3700)] });

// The player's line runs east. The other track runs west beside it, `apart` metres to the left of it.
const track = line((s) => [s, 0, 0]);
const beside = (apart) => line((s) => [LENGTH - s, apart, 0]);

/** Where each view has its camera, for the front of the train at s. */
const EYES = {
  cab: (s) => [s - 3, 2.5, 0],
  passenger: (s) => [s - 150, 2.3, -0.5],
  outside: (s) => [s - 100, 5, 9],
  trackside: () => [2000, 2, 6],
};

/**
 * One meeting, frame by frame: the player's train and the other one go at the speeds given for each moment.
 * @returns the level heard each frame, with where the other train's front and rear are: metres still to go to the listener
 */
function meet({ view = 'cab', own = () => 20, other = () => 20, apart = 4.5, shared = true, seconds = 30, toStation = () => 0, from = 1400 } = {}) {
  const context = new FakeContext();
  const player = createPassingPlayer(context, [{ buffer: CLIP, gain: 1 }], context.destination);
  const otherTrack = beside(apart);
  const ear = createListener(track);
  const rows = [];
  let [s, frontS] = [1400, LENGTH - from - 800];
  for (let t = 0; t < seconds; t += FRAME_S) {
    const [v, speedMps] = [own(t), other(t)];
    s += v * FRAME_S;
    frontS += speedMps * FRAME_S;
    context.advance(FRAME_S);
    const eye = EYES[view](s);
    ear.update({ camera: { matrixWorld: { elements: [0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0, ...eye, 1] } }, mode: view === 'cab' ? 'cab' : 'outside', current: view, s }, { train: { s, v }, doors: 'closed' });
    const train = { id: 'T', track: otherTrack, frontS, lengthM: TRAIN_M, sMainFront: LENGTH - frontS, speedMps, standing: speedMps === 0, toStation: toStation(t) };
    const near = Math.abs(LENGTH - frontS - s) < HEARING_M; // otherTrains.js lists no others
    player.update(near ? [{ ...train, ...ear.toTrain(train) }] : [], shared, ear.movingMps);
    const toFront = LENGTH - frontS - eye[0];
    rows.push({ t, heard: context.heard, toFront, toRear: toFront + TRAIN_M, speed: ear.movingMps + speedMps });
  }
  return { rows, context };
}

/** Seconds from the front going by to the sound coming within `down` of its loudest, and from the rear to its leaving that. */
function timing(rows, down) {
  const loud = rows.filter(({ heard }) => heard >= down * Math.max(...rows.map((row) => row.heard)));
  return { rise: loud[0].t - rows.find(({ toFront }) => toFront <= 0).t, fall: loud.at(-1).t - rows.find(({ toRear }) => toRear <= 0).t };
}

const SLOWING = (from, to, atS, overS) => (t) => from + (to - from) * Math.min(Math.max((t - atS) / overS, 0), 1);
const SPEEDS = {
  'steady': {},
  'the other train slowing before they meet': { other: SLOWING(25, 8, 6, 8), seconds: 60 },
  'the player slowing before they meet': { own: SLOWING(20, 4, 6, 8), seconds: 60 },
  'both speeding up': { own: SLOWING(5, 20, 2, 20), other: SLOWING(6, 25, 2, 20), seconds: 60 },
  'the player standing': { own: () => 0, seconds: 60 },
};

for (const view of Object.keys(EYES)) {
  for (const [name, speeds] of Object.entries(SPEEDS)) {
    test(`from ${view}, ${name}: the rush swells as the train comes, holds while its cars go by and falls away behind it`, () => {
      const { rows } = meet({ view, ...speeds });
      const [half, tenth] = [timing(rows, 0.5), timing(rows, 0.1)];
      const closing = rows.find(({ toFront }) => toFront <= 0).speed;
      const leaving = rows.find(({ toRear }) => toRear <= 0).speed;
      // 10 m of full level and 6 dB a doubling: half as loud 20 m off and a tenth as loud 100 m off, at any speed.
      assert.ok(half.rise < 0.1 && half.rise > -30 / closing - 0.1, `half as loud ${half.rise.toFixed(2)} s from the front at ${closing.toFixed(0)} m/s`);
      assert.ok(tenth.rise > -160 / closing - 0.5, `a tenth ${tenth.rise.toFixed(2)} s from the front`);
      // A train that has slowed to a crawl rushes less (rushLevel), so its last cars are quieter than its first.
      if (leaving > 15) assert.ok(half.fall > -0.1 && half.fall < 30 / leaving + 0.2, `half as loud until ${half.fall.toFixed(2)} s after the last car`);
      const full = Math.max(...rows.map((row) => row.heard));
      for (const row of rows) if (row.toFront < -5 && row.toRear > 5 && row.speed > 15) assert.ok(row.heard > 0.8 * full, `held at ${row.t.toFixed(1)} s`);
    });
  }
}

test('a train that stops just before it reaches the player falls silent there, and rushes by once it moves on', () => {
  const stands = (t) => (t > 10 && t < 25 ? 0 : 25);
  const { rows } = meet({ own: () => 0, other: (t) => stands(t) * Math.min(Math.abs(t - 10) / 3, Math.abs(t - 25) / 3 + (t > 25 ? 0.1 : 1), 1), seconds: 70 });
  const full = Math.max(...rows.map((row) => row.heard));
  for (const { t, heard } of rows) if (t > 12 && t < 25) assert.ok(heard < 0.01, `${heard.toFixed(3)} at ${t.toFixed(1)} s`);
  assert.ok(full > 0.9);
  assert.ok(Math.abs(timing(rows, 0.9).rise) < 1);
});

test('beside a train that stands, with the player standing too, there is no rush', () => {
  assert.equal(rushLevel({ level: 1, speedMps: 0 }, 0), 0);
  assert.ok(rushLevel({ level: 1, speedMps: 3 }, 0) < 0.1);
  assert.equal(rushLevel({ level: 1, speedMps: 20 }, 0), 1);
});

test('no level jumps from one frame to the next, and nothing plays on once the train has gone', () => {
  const { rows, context } = meet({ seconds: 60 });
  for (let i = 1; i < rows.length; i++) assert.ok(Math.abs(rows[i].heard - rows[i - 1].heard) < 0.15, `at ${rows[i].t.toFixed(2)} s`);
  assert.equal(context.sources.size, 0);
});

test('two tracks that stand apart are heard as far apart as they are drawn, and through a wall the rush is quieter', () => {
  const loudest = (options) => Math.max(...meet(options).rows.map((row) => row.heard));
  const near = loudest();
  assert.ok(loudest({ apart: 29 }) < 0.7 * near, 'MacArthur, 29 m');
  assert.ok(loudest({ shared: false }) < 0.4 * near);
});

test('a train coming into the station the player hears is left to the station sounds, not the passing recording', () => {
  const arriving = { nextStop: { name: 'P', toStopM: STATION_ZONE_M - 50 }, lastStop: null };
  const loudest = (heardStation) => Math.max(...meet({ toStation: () => leftToStation(arriving, heardStation, 0) }).rows.map((row) => row.heard));
  assert.equal(loudest('P'), 0);
  assert.ok(loudest('Q') > 0.9, 'at a station the player cannot hear, it passes as before');
  const creeping = { nextStop: { name: 'Q', toStopM: 900 }, lastStop: { name: 'P', sinceStopM: -0.3 } };
  assert.equal(leftToStation(creeping, 'P', 0), 1, 'half a metre before its mark it has not left yet');
  assert.equal(leftToStation({ standing: true, stationName: 'P' }, 'P', 0), 1);
});

test('a train that left the station before the player came has no recording there, so its rush is heard all the way', () => {
  const left = { nextStop: { name: 'Q', toStopM: 900 }, lastStop: { name: 'P', sinceStopM: 120 } };
  assert.equal(leftToStation(left, 'P', 0), 0);
  assert.equal(leftToStation(left, 'P', 1), 1, 'one whose departure is playing is left to it');
});

test('the rush takes over as the recording of a leaving train ends, without a jump, and is half as loud while the platform is half heard', () => {
  const { rows } = meet({ own: () => 0, other: () => 10, seconds: 120, toStation: (t) => Math.min(Math.max(92 - t, 0), 1) });
  const beside = rows.filter(({ toFront, toRear }) => toFront < 0 && toRear > 0);
  assert.ok(beside[0].t < 90 && beside.at(-1).t > 94, 'the recording ends while the train goes by');
  assert.ok(beside[0].heard < 0.01 && beside.at(-1).heard > 0.5);
  for (let i = 1; i < rows.length; i++) assert.ok(Math.abs(rows[i].heard - rows[i - 1].heard) < 0.05, `at ${rows[i].t.toFixed(2)} s`);
  const loudest = (options) => Math.max(...meet(options).rows.map((row) => row.heard));
  assert.ok(Math.abs(loudest({ toStation: () => 0.5 }) / loudest() - 0.5) < 0.05);
});

test('the wheels of a train on the other track are higher as it comes, lower as it goes, and dull through a wall', () => {
  const [coming, beside, gone] = [40, 0, -40].map((closingMps) => wheelsOf({ level: 1, closingMps }, true));
  assert.ok(coming.pitch > 1.1 && beside.pitch === 1 && gone.pitch < 0.92);
  const walled = wheelsOf({ level: 1, closingMps: 0 }, false);
  assert.ok(walled.level < beside.level / 2 && walled.level > beside.level / 5 && walled.hz < beside.hz);
});

test('the wheels of a train give way to a station recording of it, which has its wheels in it', () => {
  const alone = wheelsOf({ level: 1, closingMps: 0 }, true);
  const half = wheelsOf({ level: 1, closingMps: 0, toStation: 0.5 }, true);
  const recorded = wheelsOf({ level: 1, closingMps: 0, toStation: 1 }, true);
  assert.equal(recorded.level, 0, 'heard twice while its arrival or departure plays');
  assert.ok(Math.abs(half.level / alone.level - 0.5) < 1e-9);
});

test('the loud part of a passing recording is found, from one rising zero crossing to another', () => {
  // 5 s: 1 s quiet, 3 s loud, 1 s quiet again, a 50 Hz tone. 44.1 kHz too: browsers decode at the output's rate.
  for (const rate of [1000, 44100]) {
    const samples = Float32Array.from({ length: 5 * rate }, (_, i) => Math.sin((2 * Math.PI * 50 * i) / rate) * (i >= rate && i < 4 * rate ? 1 : 0.2));
    const [from, to] = rushOf(samples, rate);
    assert.ok(Math.abs(from - 1) < 0.15 && Math.abs(to - 4) < 0.15, `${rate} Hz: ${from} to ${to}`);
    for (const t of [from, to]) {
      const i = Math.round(t * rate);
      assert.ok(samples[i - 1] <= 0 && samples[i] >= 0, `rising through zero at ${t}`);
    }
    assert.ok(Math.abs(loudestMomentS(samples, rate) - 2.5) < 1.6);
  }
});
