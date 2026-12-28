// The other trains' legs driven ahead, a few a frame, then used by the schedule (src/otherTrainsSchedule.js driveLegs).
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createOtherTrack, createSchedule, driveLegs } from '../src/otherTrainsSchedule.js';
import { createTrack } from '../src/track.js';

const LENGTH = 4000;
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });

function otherTrack() {
  const main = [];
  const other = [];
  for (let s = 0; s <= LENGTH; s += 2) {
    main.push([s, 0, s, 0]);
    other.push([s, -10, LENGTH - s, 0, LENGTH - s]);
  }
  const mainTrack = createTrack({ points: main, stations: [station('Glen Park', 300), station('Balboa Park', 3400)], speed_limits: [{ s0: 1000, s1: 1400, kmh: 50, source: 'default' }] });
  return createOtherTrack({ points: other, stations: [station('Balboa Park', LENGTH - 3614), station('Glen Park', LENGTH - 514)] }, mainTrack).track;
}

// Two trips of 8 cars, which share their legs, and one of 10.
const trip = (id, depart, cars) => ({ id, line: 'Yellow-S', destination: 'SFO Airport', cars, times: [[depart, depart], [depart + 240, depart + 240]] });
const TIMETABLE = { trips: [trip('a', 54000, 8), trip('b', 54600, 8), trip('c', 55200, 10)] };

test('the legs are driven once each with a rest after each, and the schedule takes them as they are', async () => {
  // Arrange
  const track = otherTrack();
  let rests = 0;

  // Act
  const driven = await driveLegs(TIMETABLE, track, undefined, async () => { rests += 1; });
  const ahead = createSchedule(TIMETABLE, track, undefined, driven);
  const now = createSchedule(TIMETABLE, track);

  // Assert
  assert.equal(driven.size, 6, 'in, between and out, for each length of train');
  assert.equal(rests, driven.size);
  const legs = ahead.trains.flatMap((train) => train.phases.filter((p) => p.leg).map((p) => p.leg));
  for (const leg of legs) assert.ok([...driven.values()].includes(leg), 'the schedule drove a leg again');
  assert.deepEqual(ahead.trains.map((t) => t.phases.map((p) => [p.t0, p.t1])), now.trains.map((t) => t.phases.map((p) => [p.t0, p.t1])));
});

test('game.js starts the legs before the train downloads and hands them to the other trains', () => {
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  const ahead = game.indexOf('prepareOtherTrains(track, otherTrack, otherTimetable, data.points)');
  assert.ok(ahead > 0 && ahead < game.indexOf('const trainReady = createCar('), 'the legs start before the train is fetched');
  assert.match(game, /\}, data\.points, ahead[,)]/);
});
