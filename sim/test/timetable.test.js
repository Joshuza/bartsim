// The HUD's timetable arithmetic (src/ui/timetable.js): the run's scheduled times, how late
// the train is, and the time of day. Run with: node --test
import assert from 'node:assert/strict';
import test from 'node:test';
import { ATC, STOP } from '../src/config.js';
import { delaySeconds, formatTimeOfDay, joinTimetable, runTimetable, secondsToStop, stationsAhead } from '../src/ui/timetable.js';

// Three stations, two legs of 120 s and 90 s; the middle one has BART's standard dwell.
const stations = [{ name: 'A' }, { name: 'B' }, { name: 'C' }];
const track = {
  stations,
  scheduledSeconds: (from, to) => ({ 'A>B': 120, 'B>C': 90 })[`${from.name}>${to.name}`] ?? null,
  dwellSeconds: () => STOP.dwellS,
};
const stand = STOP.dwellS + STOP.doorCloseS;
// Times are sums of decimals, so compare them to the millisecond.
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-3, `${actual} is not ${expected}`);

test('the timetable starts as the train leaves the first station, however long it stood ready', () => {
  const table = runTimetable(track);
  near(table[0].departS, 0);
  near(table[1].arriveS, 120);
  near(table[1].departS, 120 + stand);
  near(table[2].arriveS, 120 + stand + 90);
  near(delaySeconds({ phase: 'doors_closing', held: true, target: 1, clock: 300, phaseTime: 0 }, table), 0);
});

test('a leg with no scheduled time leaves the rest of the timetable blank', () => {
  const table = runTimetable({ ...track, scheduledSeconds: (from) => (from.name === 'A' ? null : 90) });
  assert.equal(table[1].arriveS, null);
  assert.equal(table[2].arriveS, null);
});

test('the delay while running counts a late departure and a leg run past its time', () => {
  const table = runTimetable(track);
  // Left A on time and 100 s into a 120 s leg: on time.
  const onTime = { phase: 'running', target: 1, clock: 100, legClock: 100 };
  near(delaySeconds(onTime, table), 0);
  // Left A 30 s late, and 140 s into the leg: 30 s plus the 20 s over the leg.
  const late = { phase: 'running', target: 1, clock: 30 + 140, legClock: 140 };
  near(delaySeconds(late, table), 50);
});

test('a train that will reach the next stop ahead of its time runs early while it is still under way', () => {
  // Arrange: it left A on time and stands 500 m short of B after 40 s of a 120 s leg, at 20 m/s
  const table = runTimetable(track);
  const line = { ...track, stopPoint: () => 1500, commandsAhead: () => [] };
  const run = { phase: 'running', target: 1, clock: 40, legClock: 40, speedCommand: 20 + ATC.regulateBelow, train: { s: 1000, v: 20 } };

  // Act: what a platform board counts down from
  const inS = table[1].arriveS + delaySeconds(run, table, line) - run.clock;

  // Assert: 500 m at 20 m/s and the braking, not the 80 s the timetable has left
  near(inS, 500 / 20 + 20 / (2 * ATC.brakeRate));
});

test('the delay at a platform is when the train will leave against when it should', () => {
  const table = runTimetable(track);
  // Standing at B (target is already C), arrived on time with the whole dwell to go.
  const dwell = { phase: 'dwell', target: 2, clock: table[1].arriveS, phaseTime: STOP.dwellS };
  near(delaySeconds(dwell, table), 0);
  // The doors held 40 s past the dwell: 40 s late, and it grows while they stay open.
  const held = { phase: 'dwell', target: 2, clock: table[1].arriveS + STOP.dwellS + 40, phaseTime: 0 };
  near(delaySeconds(held, table), 40);
  assert.equal(delaySeconds({ ...held, phase: 'finished' }, table), null);
});

test('a train ahead of the timetable runs early, as a negative delay', () => {
  const table = runTimetable(track);
  // Standing at B, arrived 60 s before it was due, with the whole dwell to go.
  const dwell = { phase: 'dwell', target: 2, clock: table[1].arriveS - 60, phaseTime: STOP.dwellS };
  near(delaySeconds(dwell, table), -60);
  // Left B those 60 s early: still 60 s early on the next leg until it runs past the leg's time.
  const running = { phase: 'running', target: 2, clock: table[1].departS - 60 + 10, legClock: 10 };
  near(delaySeconds(running, table), -60);
});

test('a run started out on the line joins the timetable there, neither early nor late', () => {
  const table = runTimetable(track);
  const stops = [0, 1000, 2000];
  const at = { ...track, stopPoint: (station) => stops[track.stations.indexOf(station)], departurePoint: (station) => stops[track.stations.indexOf(station)] };
  // Halfway from B to C, on a clock that started at A.
  const run = { phase: 'running', target: 2, clock: 0, legClock: 0, train: { s: 1500 } };
  joinTimetable(run, table, at);
  near(run.legClock, (table[2].arriveS - table[1].departS) / 2);
  near(delaySeconds(run, table), 0);
});

test('the stations ahead are the next ones with BART\'s times there, and nothing more', () => {
  const table = runTimetable(track);
  const ahead = stationsAhead({ phase: 'running', target: 1 }, table, 3);
  assert.deepEqual(ahead, [{ name: 'B', dueS: table[1].arriveS }, { name: 'C', dueS: table[2].arriveS }]);
});

test('the time of day reads as a 12-hour clock in US units and a 24-hour one in metric', () => {
  assert.equal(formatTimeOfDay(15 * 3600 + 4 * 60 + 9, 'imperial'), '3:04 pm');
  assert.equal(formatTimeOfDay(15 * 3600 + 4 * 60, 'metric'), '15:04');
  assert.equal(formatTimeOfDay(24 * 3600 + 30 * 60, 'imperial'), '12:30 am'); // past midnight
  assert.equal(formatTimeOfDay(12 * 3600, 'imperial'), '12:00 pm');
});

test('the time to the stop counts the limits ahead and the braking', () => {
  const MPH = 0.44704;
  assert.equal(secondsToStop(10, 0, 20), 0);
  // Braking already: 10 m/s evenly down to a stand over 30 m takes 6 s.
  assert.ok(Math.abs(secondsToStop(10, 30, 20) - 6) < 1e-6);
  // 2 km at a held speed, plus the time the braking adds.
  const held = 50 * MPH - ATC.regulateBelow;
  assert.ok(Math.abs(secondsToStop(held, 2000, 50 * MPH) - (2000 / held + held / (2 * ATC.brakeRate))) < 1e-6);
  // A slower stretch ahead, or starting from a stand, takes longer.
  const clear = secondsToStop(held, 2000, 50 * MPH);
  assert.ok(secondsToStop(held, 2000, 50 * MPH, [{ at: 500, command: 27 * MPH }]) > clear + 20);
  assert.ok(secondsToStop(0, 2000, 50 * MPH) > clear + 5);
});
