// The trains on the other track: timetable to motion (src/otherTrainsSchedule.js).
// Run with: npm test   (node --test)
import { consistLength } from '../src/config.js';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MPH, STOP } from '../src/config.js';
import {
  createOtherTrack,
  createSchedule,
  legAt,
  ownDeparture,
  ownLineAround,
  parseTimeOfDay,
  planTrip,
  simulateLeg,
  standSeconds,
} from '../src/otherTrainsSchedule.js';
import { createTrack } from '../src/track.js';

const LENGTH = 4000;
const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });

// A straight, level 4 km line, two stations, a 50 km/h zone at s 1000 to 1400 of the player's track.
function mainTrack() {
  const points = [];
  for (let s = 0; s <= LENGTH; s += 2) points.push([s, 0, s, 0]);
  return createTrack({
    points,
    stations: [station('Glen Park', 300), station('Balboa Park', 3400)],
    speed_limits: [{ s0: 1000, s1: 1400, kmh: 50, source: 'default' }],
  });
}

// The other track beside it, 10 m to the left, running the other way: its s_main falls as s grows.
function otherData() {
  const points = [];
  for (let s = 0; s <= LENGTH; s += 2) points.push([s, -10, LENGTH - s, 0, LENGTH - s]);
  return { points, stations: [station('Balboa Park', LENGTH - 3614), station('Glen Park', LENGTH - 514)] };
}

const trip = (id, departFirst, runS = 240) => ({ id, line: 'Yellow-S', destination: 'SFO Airport', cars: 8, times: [[departFirst, departFirst], [departFirst + runS, departFirst + runS]] });

test('the other track takes the speed limit of the player track beside it', () => {
  // Arrange
  const { track, sMainAt } = createOtherTrack(otherData(), mainTrack());

  // Act: s 2800 on the other track is beside s 1200 on the player's, inside the 50 km/h zone
  const inZone = track.limitAt(2800);
  const outside = track.limitAt(500);

  // Assert
  assert.equal(sMainAt(2800), 1200);
  assert.ok(Math.abs(inZone - 50 / 3.6) < 0.01, `limit in the zone ${inZone}`);
  assert.ok(outside > 25, 'outside the zone the default line speed applies');
});

test('a leg starts from rest, speeds up, brakes and stops on its mark without going backward', () => {
  // Arrange
  const { track } = createOtherTrack(otherData(), mainTrack());
  const length = consistLength(8);
  const [from, to] = track.stations.map((st) => track.stopPoint(st, length));

  // Act
  const leg = simulateLeg(track, from, to, length);

  // Assert
  const peak = Math.max(...leg.v);
  assert.ok(Math.abs(leg.s.at(-1) - to) < 0.5, `stopped at ${leg.s.at(-1)}, mark ${to}`);
  assert.ok(leg.s.every((s, i) => i === 0 || s >= leg.s[i - 1] - 1e-9), 'the train went backward');
  assert.ok(peak > 20 * MPH && peak <= 70 * MPH, `peak speed ${peak}`); // the default line speed, 70 mph
  assert.ok(legAt(leg, 2 * leg.duration / 3).s > from, 'partway through the leg the train has moved');
  // Through the 50 km/h zone (other s 2600 to 3000) it holds under that limit's speed code (36 mph).
  const inZone = [...leg.s].map((s, i) => [s, leg.v[i]]).filter(([s]) => s > 2650 && s < 2950);
  assert.ok(inZone.every(([, v]) => v < track.speedCommandAt(2800) + 0.3), 'over the speed code in the 50 km/h zone');
});

test('a trip leaves its stations on the timetable on average and stands for the film dwell', () => {
  // Arrange
  const { track } = createOtherTrack(otherData(), mainTrack());
  const schedule = createSchedule({ trips: [trip('a', 54000)] }, track);
  const [train] = schedule.trains;

  // Act
  const stands = train.phases.filter((p) => p.station != null);
  const departs = stands.map((p) => p.t1);

  // Assert: the mean departure equals the mean scheduled departure
  const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  assert.ok(Math.abs(mean(departs) - mean([54000, 54240])) < 1e-6);
  assert.deepEqual(stands.map((p) => Math.round((p.t1 - p.t0) * 1000) / 1000), [standSeconds('Balboa Park'), standSeconds('Glen Park')]);
  assert.equal(standSeconds('Glen Park'), STOP.filmStandS['Glen Park']);
  assert.ok(train.phases.every((p, i) => i === 0 || Math.abs(p.t0 - train.phases[i - 1].t1) < 1e-9), 'phases leave a gap');
});

test('a train whose run ends at a station is not due there, on the boards or in the voice, as BART lists the trains leaving', () => {
  const { track } = createOtherTrack(otherData(), mainTrack());
  const schedule = createSchedule({ trips: [{ ...trip('ends', 54000), destination: 'Glen Park' }, trip('on', 54300)] }, track);
  assert.deepEqual(schedule.arrivals(1, 54000, 5).map((a) => a.train.trip.id), ['on']);
  assert.equal(schedule.nextArrival(1, 54000).train.trip.id, 'on');
});

test('where a train is: off before it runs, standing at the platform, moving between stations', () => {
  // Arrange
  const { track } = createOtherTrack(otherData(), mainTrack());
  const schedule = createSchedule({ trips: [trip('a', 54000)] }, track);
  const [train] = schedule.trains;
  const stand = train.phases.find((p) => p.station === 0);
  const run = train.phases.find((p) => p.leg && p.t0 >= stand.t1);

  // Act
  const before = schedule.at(train, train.start - 1);
  const standing = schedule.at(train, (stand.t0 + stand.t1) / 2);
  const moving = schedule.at(train, (run.t0 + run.t1) / 2);

  // Assert
  assert.equal(before, null);
  assert.equal(standing.standing, true);
  assert.equal(standing.s, track.stopPoint(track.stations[0], consistLength(8)));
  assert.equal(moving.standing, false);
  assert.ok(moving.v > 0 && moving.s > standing.s, 'between stations it moves on along its track');
  assert.equal(schedule.running((stand.t0 + stand.t1) / 2).length, 1);
});

test('planTrip keeps a train late rather than cutting its dwell when the timetable is tight', () => {
  // Arrange: the timetable allows 30 s between the stations, far less than the run takes
  const { track } = createOtherTrack(otherData(), mainTrack());
  const schedule = createSchedule({ trips: [trip('tight', 54000, 30)] }, track);

  // Act
  const phases = planTrip(trip('tight', 54000, 30), legsOf(schedule), schedule.stands);

  // Assert: every stand is the full dwell
  assert.ok(phases.filter((p) => p.station != null).every((p) => p.t1 - p.t0 >= STOP.dwellS));
});

// The legs a schedule built, recovered from its first train's phases.
function legsOf(schedule) {
  const phases = schedule.trains[0].phases;
  const runs = phases.filter((p) => p.leg).map((p) => p.leg);
  return { entry: runs[0], between: runs.slice(1, -1), exit: runs.at(-1), marks: phases.filter((p) => p.station != null).map((p) => p.s) };
}

// The player's own direction as the game knows it: three stations, 120 s between each, the middle one a turn.
const ownTrack = {
  stations: [{ name: 'Millbrae' }, { name: 'SFO', reverse: { dwell_s: 120 } }, { name: 'San Bruno' }],
  scheduledSeconds: () => 120,
  dwellSeconds: (st) => (st.reverse ? 30 : STOP.dwellS),
};
const ownTrip = (line, first, times) => ({ id: `${line}${times[0][0]}`, line, destination: 'Richmond', cars: 10, first, times });

test("the player's train leaves its first station when BART's train of its line nearest the chosen time does", () => {
  // Arrange: Red trains leave Millbrae at 14:51 and 15:11, a Yellow at 15:00
  const timetable = { stations: ['Millbrae', 'SFO', 'San Bruno'], trips: [ownTrip('Red-N', 0, [[53460, 53460]]), ownTrip('Red-N', 0, [[54660, 54660]]), ownTrip('Yellow-N', 0, [[54000, 54000]])] };

  // Act, Assert: 15:00 is nearer 14:51; 15:05 nearer 15:11; no Blue train at all
  assert.equal(ownDeparture(timetable, ownTrack, 54000, 'Red'), 53460);
  assert.equal(ownDeparture(timetable, ownTrack, 54300, 'Red'), 54660);
  assert.equal(ownDeparture(timetable, ownTrack, 54000, 'Blue'), null);
});

test("BART's first train of the day has none of its line in front of it, and the last none behind it", () => {
  // Arrange: Red trains leave Millbrae at 14:51, 15:11 and 15:31, a Yellow at 15:00
  const reds = [53460, 54660, 55860].map((s) => ownTrip('Red-N', 0, [[s, s]]));
  const timetable = { stations: ['Millbrae', 'SFO', 'San Bruno'], trips: [...reds, ownTrip('Yellow-N', 0, [[54000, 54000]])] };

  // Act, Assert: the Yellow train is not counted
  const counts = (around) => ({ ahead: around.ahead, behind: around.behind });
  assert.deepEqual(counts(ownLineAround(timetable, ownTrack, 53460, 'Red')), { ahead: 0, behind: 2 });
  assert.deepEqual(counts(ownLineAround(timetable, ownTrack, 54660, 'Red')), { ahead: 1, behind: 1 });
  assert.deepEqual(counts(ownLineAround(timetable, ownTrack, 55860, 'Red')), { ahead: 2, behind: 0 });
});

test('the Red trains in front of the player and behind it keep their own lengths, nearest first', () => {
  // Arrange: 5 cars at 14:51 and 15:31, 10 at 15:11 and 15:51; the player leaves at 15:31
  const reds = [[53460, 5], [54660, 10], [55860, 5], [57060, 10]].map(([s, cars]) => ({ ...ownTrip('Red-N', 0, [[s, s]]), cars }));
  const timetable = { stations: ['Millbrae', 'SFO', 'San Bruno'], trips: reds };

  // Act
  const around = ownLineAround(timetable, ownTrack, 55860, 'Red');

  // Assert
  assert.deepEqual(around.aheadCars, [10, 5]);
  assert.deepEqual(around.behindCars, [10]);
});

test("where BART's timetable has the train only further on, its start counts back by the legs and BART's turnaround", () => {
  // Arrange: the Red train is in the timetable from San Bruno, arriving there at 15:00
  const timetable = { stations: ['SFO', 'San Bruno'], trips: [ownTrip('Red-N', 1, [[54000, 54000]])] };

  // Act
  const startS = ownDeparture(timetable, ownTrack, 54000, 'Red');

  // Assert: Millbrae to SFO 120 s, the 120 s turn there (not the game's shorter one), SFO to San Bruno 120 s
  assert.equal(startS, 54000 - 360);
});

test('times of day are read as a 24-hour clock', () => {
  assert.equal(parseTimeOfDay('15:00'), 54000);
  assert.equal(parseTimeOfDay('7:30'), 27000);
  assert.equal(parseTimeOfDay('noon'), null);
  assert.equal(parseTimeOfDay('15:75'), null);
});
