// Tests for operating the train like a BART operator (src/operation.js, src/run.js): the
// doors open only with the train stopped on the mark, the train leaves once they are shut, and moving
// the lever under way puts the train in manual.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AUDIO, MPH, STOP, setTrain } from '../src/config.js';
import { OPERATIONS, closeDoors, dwellShare, hasTaken, moveHandle, openDoors, setOperation, timeOfDay } from '../src/operation.js';
import { applyEmergency, createRun, stepRun } from '../src/run.js';
import { doorsWanted } from '../src/doors.js';
import { driverOf } from '../src/ui/results.js';
import { createTrack } from '../src/track.js';
import { leaveFirst } from './firstStation.js';

const DT = 1 / 60;

// A straight, level 3 km line: stations A and B (B's mark at 2714 m) and a 50 mph code from 1000 to 1400 m.
function straightTrack(platformStarts = [0, 2500], grade = 0, limits = [{ s0: 1000, s1: 1400, kmh: 45 * 1.609344, source: 'film' }]) {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, grade * s]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });
  return createTrack({
    points,
    stations: platformStarts.map((start, i) => station('ABC'[i], start)),
    speed_limits: limits,
  });
}

function steps(run, track, seconds, eachStep = () => {}) {
  for (let t = 0; t < seconds && run.phase !== 'finished'; t += DT) {
    eachStep(run);
    stepRun(run, track, DT);
  }
}

/** Run a semi-automatic leg from A until it stands on B's mark; returns the worst speed over the command. */
function leg(run, track, eachStep = () => {}) {
  leaveFirst(run, track); // the doors shut, and the train leaves
  let worstOver = -Infinity;
  for (let t = 0; t < 400 && !run.atMark; t += DT) {
    eachStep(run);
    stepRun(run, track, DT);
    worstOver = Math.max(worstOver, run.train.v - run.speedCommand);
  }
  return worstOver;
}

test('the emergency brake on a train that stands still says so, and leaves the brake and the door instruction alone', () => {
  const run = { train: { v: 0, emergency: false }, canOpenDoors: false, message: '' };
  applyEmergency(run);
  assert.equal(run.train.emergency, false);
  assert.equal(run.message, 'The train is already stopped.');
  const atPlatform = { train: { v: 0, emergency: false }, canOpenDoors: true, message: 'Open the doors.' };
  applyEmergency(atPlatform);
  assert.equal(atPlatform.message, 'Open the doors.');
});

test('a run starts at the platform with its doors open, power locked out, and leaves by itself once the player closes them', () => {
  const track = straightTrack();
  const run = createRun(track);
  const start = track.stopPoint(track.stations[0]);

  assert.equal(run.operation, 'semi');
  assert.deepEqual([run.phase, run.doors, run.held], ['dwell', 'open', true]);
  assert.equal(doorsWanted(run), true, 'the leaves stand open');
  assert.equal(run.canCloseDoors, true, 'closing them is the first move');
  steps(run, track, 60);
  assert.deepEqual([run.train.s, run.doors], [start, 'open'], 'it waits with them open as long as the player does');
  moveHandle(run, 1);
  assert.match(run.message, /No power with the doors open/);

  assert.equal(closeDoors(run), true);
  steps(run, track, AUDIO.doorsClosingLeadS + STOP.doorCloseS - 0.1);
  assert.notEqual(run.phase, 'running', 'the announcement, the chime and the doors first');
  steps(run, track, 0.2);
  assert.equal(run.phase, 'running');
  assert.equal(run.held, false);
  assert.equal(run.mode, 'auto', 'automatic train operation drives on');
  assert.ok(run.clock < 0.2, 'the wait does not make it late');
  assert.ok(Math.abs(run.waitedS - 60 - AUDIO.doorsClosingLeadS - STOP.doorCloseS) < 1);
  steps(run, track, 10);
  assert.ok(run.train.s > start + 1, 'the train set off by itself');
});

test('in manual the handle stays at Coast until the doors are closed and locked, then power is the player\'s', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  moveHandle(run, 1);
  assert.equal(run.train.handle, 0, 'the interlock');
  closeDoors(run);
  moveHandle(run, 1);
  assert.equal(run.train.handle, 0, 'still locked out while they close');
  for (let t = 0; t < 30 && run.doors !== 'closed'; t += DT) stepRun(run, track, DT);
  assert.equal(run.phase, 'running', 'the leaves have met');
  steps(run, track, 2);
  assert.equal(run.train.s, track.stopPoint(track.stations[0]), 'it waits for power');
  moveHandle(run, 1);
  assert.equal(run.train.handle, 1);
  steps(run, track, 5);
  assert.ok(run.train.v > 0);
});

test('in automatic the train closes the doors itself once the dwell at the first station is up', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'auto' });
  assert.equal(closeDoors(run), false);
  steps(run, track, track.dwellSeconds(track.stations[0]) - STOP.doorWaitS - AUDIO.doorsClosingLeadS - 0.1);
  assert.equal(run.doors, 'open');
  steps(run, track, 0.2);
  assert.equal(run.doors, 'closing');
});

test('a run started out on the line (?s=) leaves at once for the next stop, with nothing from the first platform', () => {
  const track = straightTrack();
  const run = createRun(track, { startS: 1200 });

  assert.equal(run.train.s, 1200);
  assert.equal(run.target, 1);
  assert.doesNotMatch(run.message, /A\b/, 'no "Doors closing at A"');
  stepRun(run, track, DT);
  assert.equal(run.phase, 'running');
});

test('a run started out on the line is under way at once, so a leg time set for the timetable holds', () => {
  const track = straightTrack();
  const run = createRun(track, { startS: 1200 });
  assert.equal(run.phase, 'running');
  run.legClock = 50; // as ui/timetable.js joinTimetable sets it
  stepRun(run, track, DT);
  assert.ok(Math.abs(run.legClock - 50 - DT) < 1e-9, `leg clock ${run.legClock}`);
});

test('a run started past every stop (?s=) stands there and logs no stations', () => {
  const track = straightTrack();
  const run = createRun(track, { startS: 2900 });

  assert.equal(run.train.s, 2900);
  assert.equal(run.phase, 'finished');
  for (let i = 0; i < 60; i++) stepRun(run, track, DT);
  assert.deepEqual(run.results, [], 'no station is listed as overshot');
});

test('a run started inside a platform short of the mark (?s=) is not told it stopped short', () => {
  const track = straightTrack();
  const run = createRun(track, { startS: 2550, operation: 'manual' }); // B's platform starts at 2500

  for (let i = 0; i < 30; i++) stepRun(run, track, DT);
  assert.doesNotMatch(run.message, /short/);
});

test('running through the last stop of a trip ends the run with the train braking to a stand, not frozen', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  leaveFirst(run, track);
  for (let i = 0; i < 60 * 600 && run.phase !== 'finished'; i++) {
    run.train.handle = 5; // full power through B
    stepRun(run, track, DT);
  }
  assert.equal(run.phase, 'finished');
  assert.equal(run.results.at(-1).status, 'ran_through');
  const s = run.train.s;
  const v = run.train.v;
  assert.ok(v > 0, 'still moving as it finished');
  for (let i = 0; i < 60 * 60; i++) stepRun(run, track, DT);
  assert.ok(run.train.s > s, 'it carried on moving');
  assert.equal(run.train.v, 0, 'and braked to a stand');
});

test('the clock runs on after the last stop, so the doors open and people get off there', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'auto' });
  for (let i = 0; i < 60 * 600 && run.phase !== 'finished'; i++) stepRun(run, track, DT);
  const opened = run.clock;
  assert.equal(run.doors, 'open');
  for (let i = 0; i < 60; i++) stepRun(run, track, DT);
  assert.ok(Math.abs(run.clock - opened - 1) < 0.05, `a second later the clock read ${(run.clock - opened).toFixed(2)} s more`);
});

test('asked to open the doors while they close, the train says they are closing', () => {
  const track = straightTrack();
  const run = createRun(track);
  assert.equal(openDoors(run), false);
  assert.equal(run.message, 'The doors are already open.');
  Object.assign(run, { held: false, phase: 'doors_closing', doors: 'closing', phaseTime: STOP.doorCloseS });
  assert.equal(openDoors(run), false);
  assert.equal(run.message, 'The doors are closing.');
  while (run.phase === 'doors_closing' && run.doors !== 'closed') stepRun(run, track, DT);
  assert.equal(run.phase, 'doors_closing', 'shut, and the train about to leave');
  openDoors(run);
  assert.equal(run.message, 'The doors have closed. The train is about to leave.');
});

test('the doors open only with the train stopped on the mark', () => {
  const track = straightTrack();
  const mark = track.stopPoint(track.stations[1]);
  const run = createRun(track, { operation: 'manual' });
  run.phase = 'running';

  run.train.s = mark - 50; // stopped short
  stepRun(run, track, DT);
  assert.equal(run.canOpenDoors, false);
  assert.equal(openDoors(run), false);
  assert.equal(run.doors, 'closed');

  run.train.s = mark - 0.5; // on the mark but still moving
  run.train.v = 1;
  stepRun(run, track, DT);
  assert.equal(run.canOpenDoors, false);

  run.train.s = mark - 0.5;
  run.train.v = 0;
  run.train.handle = -5;
  stepRun(run, track, DT);
  assert.equal(run.canOpenDoors, true);
  assert.equal(run.results.length, 0); // not recorded until the doors open
  assert.equal(openDoors(run), true);
  assert.equal(run.doors, 'opening');
  steps(run, track, STOP.doorWaitS);
  assert.equal(run.results[0].status, 'ok');
  assert.ok(Math.abs(run.results[0].errorM + 0.5) < 0.05);
});

test('the train stays while the doors are open or closing, and leaves once they are shut', () => {
  // Three stations so B has a dwell.
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, s_center: start + 50, s_platform_start: start, s_platform_end: start + 100, platform_side: 'left' });
  const track = createTrack({ points, stations: [station('A', 0), station('B', 1200), station('C', 2800)] });
  const run = createRun(track);
  run.phase = 'running';
  run.train.s = track.stopPoint(track.stations[1]);
  stepRun(run, track, DT);
  openDoors(run);
  steps(run, track, STOP.doorWaitS);

  assert.equal(run.phase, 'dwell');
  assert.equal(run.doors, 'opening');
  assert.equal(run.canCloseDoors, false); // not until they are fully open

  steps(run, track, STOP.doorOpenS);
  assert.equal(run.doors, 'open');
  assert.equal(run.canCloseDoors, true);
  assert.equal(closeDoors(run), true);
  assert.equal(run.doors, 'closing');

  // The announcement, then the chime and the doors: the train waits for all of it.
  steps(run, track, AUDIO.doorsClosingLeadS + STOP.doorCloseS - 0.1);
  assert.notEqual(run.phase, 'running');
  steps(run, track, 0.2);
  assert.equal(run.doors, 'closed');
  assert.equal(run.phase, 'running');
});

// Nothing is said before the doors close on the Legacy Fleet, so there is no delay after X.
test('on the older train the doors close as soon as they are asked to, and the newer one says so first', () => {
  const chimeAfterS = (train) => {
    setTrain(train);
    const track = straightTrack([0, 1200, 2700]);
    const run = createRun(track, { operation: 'semi' });
    closeDoors(run);
    return secondsUntil(run, track, (r) => r.phase === 'doors_closing');
  };
  try {
    assert.ok(chimeAfterS('legacy') < 0.1);
    assert.ok(Math.abs(chimeAfterS('fotf') - 4.4) < 0.1);
  } finally {
    setTrain('fotf');
  }
});

/** Drive to B and come to rest there; `drive` works the controls. Returns the run at the first step it stands still. */
function standingAtB(operation) {
  const track = straightTrack([0, 1200, 2700]);
  const run = createRun(track, { operation });
  leaveFirst(run, track);
  if (operation === 'manual') moveHandle(run, 1);
  for (let t = 0; t < 400 && !(run.train.s > 1300 && run.train.v === 0); t += DT) stepRun(run, track, DT);
  return { run, track };
}

/** Seconds until `done(run)`. */
function secondsUntil(run, track, done) {
  let t = 0;
  for (; t < 60 && !done(run); t += DT) stepRun(run, track, DT);
  return t;
}

// On real trains the doors open about a second after the stop.
test('in automatic the doors open STOP.doorWaitS after the train has stopped, and it stands no longer for it', () => {
  const { run, track } = standingAtB('auto');
  assert.equal(run.doors, 'closed');
  const waited = secondsUntil(run, track, (r) => r.phase === 'dwell');
  assert.ok(Math.abs(waited - STOP.doorWaitS) < 0.05, `opened after ${waited.toFixed(2)} s`);
  const stood = waited + secondsUntil(run, track, (r) => r.phase === 'running');
  assert.ok(Math.abs(stood - STOP.dwellS - STOP.doorCloseS) < 0.1, `stood ${stood.toFixed(2)} s`);
});

test('the results give the moment the train stopped as its arrival', () => {
  const { run, track } = standingAtB('auto');
  const stopped = run.clock;
  secondsUntil(run, track, (r) => r.phase === 'dwell');
  assert.ok(Math.abs(run.results[0].arrivedS - stopped) < 0.05);
});

test('semi-automatic opens the doors itself once the train stands on the mark, and the operator closes them (as BART ATO does)', () => {
  const { run, track } = standingAtB('semi');
  assert.equal(run.canOpenDoors, false, 'nothing for the operator to open');
  assert.equal(openDoors(run), false);
  assert.equal(run.message, 'Automatic train operation opens the doors itself.');
  const waited = secondsUntil(run, track, (r) => r.phase === 'dwell');
  assert.ok(waited <= STOP.doorWaitS + 0.05, `opened after ${waited.toFixed(2)} s`);
  assert.deepEqual([run.results[0].status, run.results[0].operation], ['ok', 'semi']);
  secondsUntil(run, track, (r) => r.doors === 'open');
  assert.equal(run.doors, 'open');
  assert.equal(run.canCloseDoors, true, 'closing is still the operator\'s');
});

test('doors asked for as the train stops open after the same wait, and the train holds still meanwhile', () => {
  const { run, track } = standingAtB('semi');
  setOperation(run, 'manual'); // in manual the operator opens them
  secondsUntil(run, track, (r) => r.canOpenDoors);
  const left = STOP.doorWaitS - run.stoodS;
  assert.ok(left > 1, 'the player may ask at once');
  assert.equal(openDoors(run), true);
  assert.equal(run.canOpenDoors, false);
  assert.equal(doorsWanted(run), false, 'the leaves are still shut');
  moveHandle(run, 5); // power does not move it off with the doors about to open
  const waited = secondsUntil(run, track, (r) => r.phase === 'dwell');
  assert.ok(Math.abs(waited - left) < 0.05, `opened after ${waited.toFixed(2)} s`);
  assert.equal(doorsWanted(run), true);
  assert.equal(run.results[0].status, 'ok');
});

test('doors asked for later open at once', () => {
  const { run, track } = standingAtB('semi');
  setOperation(run, 'manual');
  steps(run, track, STOP.doorWaitS + 1);
  openDoors(run);
  stepRun(run, track, DT);
  assert.equal(run.phase, 'dwell');
});

test('in manual the player has power as soon as the doors have shut', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  Object.assign(run, { held: false, phase: 'dwell', doors: 'closing', phaseTime: 0 });
  steps(run, track, STOP.doorsShutS - 0.1);
  assert.equal(run.phase, 'doors_closing');
  steps(run, track, 0.2);
  assert.equal(run.phase, 'running');
});

test('a held key walks the handle to Coast and no further, and the next press goes on', () => {
  const run = createRun(straightTrack(), { operation: 'manual' });
  run.train.handle = 2;
  for (let i = 0; i < 9; i += 1) moveHandle(run, -1, true);
  assert.equal(run.train.handle, 0);
  moveHandle(run, -1);
  assert.equal(run.train.handle, -1);
  moveHandle(run, -1, true);
  assert.equal(run.train.handle, -2);
});

/** A run under way between A and B in semi-automatic. */
function underWay(seconds = 20) {
  const track = straightTrack();
  const run = createRun(track);
  leaveFirst(run, track);
  steps(run, track, seconds);
  return { run, track };
}

// W or S in semi does not change the mode to manual: the player has control until the next stop, and the train stops itself
// at the mark.
test('in semi any move of the lever under way takes the throttle and leaves the mode, until the train makes the next stop', () => {
  for (const notches of [-1, 1]) {
    const { run } = underWay();
    moveHandle(run, notches);
    assert.deepEqual([run.operation, run.mode, hasTaken(run)], ['semi', 'manual', true], `${notches}`);
  }
  for (const handle of [5, 0, -1]) { // full power up to the stop, coasting, and braked to a stand on the way
    const { run, track } = underWay(10);
    moveHandle(run, 1);
    run.train.handle = handle;
    steps(run, track, 1);
    assert.equal(run.train.autoDemand, null, 'the handle alone');
    for (let t = 0; t < 400 && !run.results.length; t += DT) stepRun(run, track, DT);
    assert.equal(run.results[0].status, 'ok', `handle ${handle}: stopped by itself`);
    assert.ok(Math.abs(run.results[0].errorM) < 0.2, `handle ${handle}: ${run.results[0].errorM} m from the mark`);
    assert.deepEqual([run.operation, run.mode, run.results[0].drove], ['semi', 'auto', true]);
  }
});

test('tapping power all through the stop never carries the train past the mark', () => {
  for (let phase = 0; phase < 15; phase += 1) { // four taps a second, begun a frame later each time
    const { run, track } = underWay(10);
    for (let i = phase; i < 400 / DT && !run.results.length; i += 1) {
      stepRun(run, track, DT);
      if (i % 15 === 0 && track.stopPoint(track.stations[1]) - run.train.s < 150) moveHandle(run, 1);
    }
    assert.equal(run.results[0].status, 'ok', `begun ${phase} frames late`);
  }
});

test('choosing Manual while the player already drives leaves the lever where it is', () => {
  const { run } = underWay();
  moveHandle(run, -1);
  run.train.handle = 5;
  setOperation(run, 'manual');
  assert.deepEqual([run.operation, run.train.handle], ['manual', 5]);
});

// The rule above is for semi only.
test('in auto the lever goes to manual, and stays there', () => {
  for (const notches of [-1, 1]) {
    const { run } = underWay();
    setOperation(run, 'auto');
    moveHandle(run, notches);
    assert.deepEqual([run.operation, run.mode, hasTaken(run)], ['manual', 'manual', false], `${notches}`);
  }
});

test('while the train makes the stop the lever is the train\'s, and Manual still takes it', () => {
  const { run, track } = underWay();
  for (let t = 0; t < 400 && run.ato.state !== 'Station stop'; t += DT) stepRun(run, track, DT);
  for (const notches of [1, -1]) moveHandle(run, notches);
  assert.deepEqual([run.operation, run.mode], ['semi', 'auto']);
  assert.match(run.message, /Choose Manual/);
  setOperation(run, 'manual');
  moveHandle(run, 1);
  assert.equal(run.mode, 'manual');
});

test('a press of power as the train leaves does not take it from automatic operation, held on, repeated or pulled further', () => {
  const track = straightTrack();
  const run = createRun(track);
  leaveFirst(run, track);
  moveHandle(run, 1);
  steps(run, track, 0.4);
  moveHandle(run, 1); // a second tap
  steps(run, track, 5);
  for (let i = 0; i < 5; i += 1) moveHandle(run, 1, true); // W still down
  assert.deepEqual([run.operation, run.mode], ['semi', 'auto']);
  moveHandle(run, 1);
  assert.deepEqual([run.operation, run.mode], ['semi', 'manual'], 'a new press is meant');
});

test('braking takes the train at any moment under way, and the lever does nothing while it stands in semi-automatic', () => {
  const { run: leaving } = underWay(0.5);
  moveHandle(leaving, -1);
  assert.equal(hasTaken(leaving), true);
  const { run, track } = standingAtB('semi');
  steps(run, track, 0.5);
  for (const notches of [1, -1]) moveHandle(run, notches);
  assert.equal(run.operation, 'semi');
  const ready = createRun(straightTrack());
  moveHandle(ready, -1);
  assert.deepEqual([ready.operation, ready.held], ['semi', true]);
});

test('one click on Semi gives the train back, also once the player has left it standing', () => {
  const { run, track } = underWay();
  moveHandle(run, -1);
  run.train.handle = -5;
  for (let t = 0; t < 100 && run.train.v > 0; t += DT) stepRun(run, track, DT);
  steps(run, track, 5);
  assert.deepEqual([run.train.v, run.atMark, run.mode], [0, false, 'manual']);
  setOperation(run, 'semi');
  for (let t = 0; t < 400 && !run.atMark; t += DT) stepRun(run, track, DT);
  assert.ok(Math.abs(run.train.s - track.stopPoint(track.stations[1])) < 0.2);
});

test('T goes along the switch in the order it shows, so from manual the next one is semi-automatic', () => {
  assert.deepEqual(OPERATIONS, ['manual', 'semi', 'auto']);
});

test('the dwell bar runs from full to empty as the closing announcement comes due', () => {
  const dwell = { phase: 'dwell', doors: 'open', dwellS: 20, phaseTime: 20 };
  assert.equal(dwellShare(dwell), 1);
  assert.ok(Math.abs(dwellShare({ ...dwell, phaseTime: (20 + AUDIO.doorsClosingLeadS) / 2 }) - 0.5) < 1e-9);
  assert.equal(dwellShare({ ...dwell, phaseTime: 3 }), 0);
  assert.equal(dwellShare({ ...dwell, doors: 'closing' }), 0);
  assert.equal(dwellShare({ ...dwell, phase: 'running' }), 0);
});

test('semi-automatic drives the leg itself and stops on the mark under the command', () => {
  const track = straightTrack();
  const run = createRun(track);

  const worstOver = leg(run, track);

  assert.equal(run.atMark, true);
  assert.equal(run.canOpenDoors, false, 'the train opens them itself');
  assert.ok(Math.abs(run.train.s - track.stopPoint(track.stations[1])) < 0.2);
  assert.ok(worstOver <= 0, `went ${(worstOver / MPH).toFixed(1)} mph over the command`);
});

test('in manual full power runs through the station', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  leaveFirst(run, track);
  steps(run, track, 300, (r) => (r.train.handle = 5));
  assert.equal(run.results[0].status, 'ran_through');
});

test('automatic operation works the doors and departs by itself; the operator buttons stay off', () => {
  const track = straightTrack();
  const run = createRun(track);
  setOperation(run, 'auto');

  steps(run, track, 400);

  assert.equal(run.phase, 'finished');
  assert.equal(run.results[0].status, 'ok');
  assert.equal(run.doors, 'open');
});

// A train placed 0.4 m short of the mark used to creep on and stop 0.5 m past it,
// and from 3 m or more short to overshoot the tolerance, when the programmed stop did not
// count the time the brake takes to build at the jerk limit (ato.js stoppingDistance).
test('the automatic approach finishes on the mark from any short distance', () => {
  const track = straightTrack();
  const mark = track.stopPoint(track.stations[1]);
  for (const short of [0.2, 0.4, 0.7, 1, 2, 3, 5, 10, 20]) {
    const run = createRun(track);
    run.phase = 'running';
    run.train.s = mark - short;
    let moved = false;
    for (let t = 0; t < 60 && !(moved && run.train.v === 0); t += DT) {
      stepRun(run, track, DT);
      moved ||= run.train.v > 0;
    }
    const error = run.train.s - mark;
    assert.ok(Math.abs(error) < 0.1, `${short} m short: stopped ${error.toFixed(3)} m from the mark`);
    steps(run, track, STOP.doorWaitS + 0.1);
    assert.equal(run.results[0]?.status, 'ok', `${short} m short: the doors did not open`);
  }
});

test('approaching a station behind a lower command, the train does not power up again only to brake for the stop', () => {
  // Without this rule, from 50 mph it braked for a 36 mph approach code, dipped under it, powered back
  // up for a few seconds, then braked again for the stop. Real ATO coasts there instead.
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214, platform_side: 'left' });
  const track = createTrack({
    points,
    stations: [station('A', 0), station('B', 2400)],
    speed_limits: [
      { s0: 0, s1: 1900, kmh: 50 * 1.609344, source: 'film' },
      { s0: 1900, s1: 3000, kmh: 36 * 1.609344, source: 'film' },
    ],
  });
  const run = createRun(track, { limits: true });
  leaveFirst(run, track);
  let brakedFromCruise = false;
  let repowered = null;
  steps(run, track, 400, (r) => {
    if (r.phase !== 'running' || r.atMark) return;
    if (r.train.v > 45 * MPH && r.train.effort < -0.05) brakedFromCruise = true;
    if (brakedFromCruise && r.train.effort > 0.1 && repowered === null) repowered = r.train.s;
  });
  assert.equal(brakedFromCruise, true);
  assert.equal(repowered, null, `powered up again at s ${repowered?.toFixed(0)} after braking for the approach`);
  assert.ok(Math.abs(run.train.s - track.stopPoint(track.stations[1])) < 0.2, 'still stops on the mark');
});

test('a run-through stays on screen after the emergency brake that could not stop short of it resets', () => {
  const track = straightTrack([0, 1200, 2700]);
  const run = createRun(track, { operation: 'manual' });
  leaveFirst(run, track);
  for (let t = 0; t < 300 && run.train.s < 1200; t += DT) {
    run.train.handle = 5;
    stepRun(run, track, DT);
  }
  applyEmergency(run); // too late, at the platform's start
  run.train.handle = -5;
  for (let t = 0; t < 120 && run.train.emergency; t += DT) stepRun(run, track, DT);
  assert.equal(run.results[0]?.status, 'ran_through');
  assert.equal(run.train.emergency, false, 'the brake reset');
  assert.match(run.message, /Ran through B/);
});

test('once the programmed stop begins, the cab says Station stop until the train stands on the mark', () => {
  for (const platforms of [[0, 2500], [0, 1000]]) {
    const track = straightTrack(platforms);
    const run = createRun(track);
    let began = false;
    const after = new Set();
    leg(run, track, (r) => {
      if (r.ato?.state === 'Station stop') began = true;
      if (began) after.add(r.ato.state);
    });
    stepRun(run, track, DT);
    after.add(run.ato.state);
    assert.ok(began, 'it made a programmed stop');
    assert.deepEqual([...after].filter((s) => s !== 'Station stop' && s !== 'Holding'), [], `states after the stop began: ${[...after]}`);
    assert.ok(Math.abs(run.train.s - track.stopPoint(track.stations[1])) < 0.2, 'still stops on the mark');
  }
});

test('automatic operation stops on the mark on a grade, neither past it downhill nor creeping on uphill (Daly City)', () => {
  // Daly City's grades at its stop, southbound -2.8% and northbound +2.3%, and a middling -1.7% downgrade.
  for (const grade of [-0.028, -0.017, 0.023]) {
    const track = straightTrack([0, 2500], grade);
    const run = createRun(track, { operation: 'auto' });
    const mark = track.stopPoint(track.stations[1]);
    let close = null; // when the front came within 3 m of the mark
    let t = 0;
    for (; t < 400 && !(close != null && run.train.v === 0); t += DT) {
      stepRun(run, track, DT);
      if (close == null && mark - run.train.s < 3) close = t;
    }
    assert.ok(Math.abs(run.train.s - mark) < 0.2, `grade ${grade}: stopped ${(run.train.s - mark).toFixed(2)} m from the mark`);
    assert.ok(t - close < 10, `grade ${grade}: the last 3 m took ${(t - close).toFixed(1)} s`);
  }
});

// The next four cases came from driving every trip with a check on each step.
const zone = (s0, s1, mph) => ({ s0, s1, kmh: mph * 1.609344, source: 'film' });

test('pulling away toward a lower command just past the platform, the train is never over it (Colma, 12th St Oakland)', () => {
  for (const [start, lower] of [[255, 27], [295, 18]]) {
    const track = straightTrack([0, 2500], 0, [zone(0, start, 36), zone(start, 3000, lower)]);
    const worstOver = leg(createRun(track), track);
    assert.ok(worstOver <= 0, `into ${lower} mph: ${(worstOver / MPH).toFixed(2)} mph over`);
  }
});

test('down a grade the train still slows for a lower command', () => {
  const track = straightTrack([0, 2500], -0.034, [zone(0, 1200, 50), zone(1200, 3000, 36)]);
  const worstOver = leg(createRun(track), track);
  assert.ok(worstOver <= 0, `${(worstOver / MPH).toFixed(2)} mph over`);
});

test('a driver who brakes a little early and gives the train back does not crawl up to the mark', () => {
  const track = straightTrack([0, 2500], 0, [zone(0, 3000, 50)]);
  const mark = track.stopPoint(track.stations[1]);
  const run = createRun(track, { operation: 'auto' });
  const until = (there) => {
    for (let t = 0; t < 400 && !there(); t += DT) stepRun(run, track, DT);
  };
  until(() => run.train.s > mark - 215);
  setOperation(run, 'manual');
  run.train.handle = -5;
  until(() => run.train.v < 5 * MPH);
  const [shortM, began] = [mark - run.train.s, run.clock];
  setOperation(run, 'auto');
  until(() => run.phase !== 'running');
  assert.ok(shortM > 10 && shortM < 60, `given back ${shortM.toFixed(0)} m short`);
  assert.equal(run.results[0].status, 'ok');
  assert.ok(run.clock - began < 15, `the last ${shortM.toFixed(0)} m took ${(run.clock - began).toFixed(0)} s`);
});

test('an alarm at the last stop ends once the train stands, so the cab does not warn for good', () => {
  const track = straightTrack();
  const run = createRun(track, { operation: 'manual' });
  leaveFirst(run, track);
  const fast = (r) => {
    if (r.train.s < track.stations[1].s_platform_start) r.train.handle = 5;
    else applyEmergency(r); // too late to stop at the platform
  };
  steps(run, track, 400, fast);
  assert.equal(run.results[0].status, 'ran_through');
  run.overspeed = true; // as it is when the last platform is passed over the command
  for (let t = 0; t < 60; t += DT) stepRun(run, track, DT);
  assert.equal(run.train.v, 0);
  assert.deepEqual([run.train.emergency, run.train.penalty, run.overspeed], [false, false, false]);
});

test('the emergency brake while the train drives itself puts it in manual, and it stays stopped', () => {
  for (const operation of ['semi', 'auto']) {
    const track = straightTrack([0, 3000]);
    const run = createRun(track, { operation });
    leaveFirst(run, track);
    for (let t = 0; t < 30; t += DT) stepRun(run, track, DT);
    assert.ok(run.train.v > 5, 'under way');
    applyEmergency(run);
    assert.equal(run.operation, 'manual', `from ${operation}`);
    assert.match(run.message, /^Emergency brake/);
    for (let t = 0; t < 60; t += DT) stepRun(run, track, DT);
    assert.deepEqual([run.train.v, run.train.emergency, run.train.handle], [0, false, -5], 'stopped, and the brake reset');
  }
});

// In manual the doors can be opened again after closing them. Until the train moves, Open brings them back: during the announcement, while the leaves close, and
// once they have met and the train stands waiting for power. Then they close as before.
test('in manual the doors reopen until the train has moved, and close again as before', () => {
  for (const when of ['announcement', 'leaves', 'waiting']) {
    const track = straightTrack();
    const run = createRun(track, { operation: 'manual' });
    const start = run.train.s;
    closeDoors(run);
    const until = { announcement: (r) => r.doors === 'closing', leaves: (r) => r.phase === 'doors_closing', waiting: (r) => r.phase === 'running' }[when];
    for (let t = 0; t < 30 && !until(run); t += DT) stepRun(run, track, DT);
    if (when === 'waiting') steps(run, track, 2);
    assert.equal(run.canReopenDoors, true, `${when}: Open is offered`);
    assert.equal(openDoors(run), true, when);
    steps(run, track, 3);
    assert.deepEqual([run.phase, run.doors], ['dwell', 'open'], `${when}: open again`);
    assert.equal(doorsWanted(run), true);
    assert.equal(run.results.length, 0, 'the first stop is not logged again');
    assert.equal(closeDoors(run), true, `${when}: and they close again`);
    for (let t = 0; t < 30 && run.phase !== 'running'; t += DT) stepRun(run, track, DT);
    moveHandle(run, 1);
    steps(run, track, 5);
    assert.ok(run.train.s > start + 1, `${when}: then it leaves`);
    assert.equal(run.canReopenDoors, false, 'not once it has moved');
  }
});

test('reopening is manual only, and not after the train has moved or out on the line', () => {
  const track = straightTrack();
  const semi = createRun(track);
  closeDoors(semi);
  for (let t = 0; t < 30 && semi.phase !== 'doors_closing'; t += DT) stepRun(semi, track, DT);
  assert.equal(openDoors(semi), false, 'semi-automatic: the train is leaving by itself');
  const run = createRun(track, { operation: 'manual' });
  leaveFirst(run, track);
  moveHandle(run, 1);
  steps(run, track, 5);
  moveHandle(run, -20);
  steps(run, track, 30);
  assert.equal(run.train.v, 0, 'braked to a stand out on the line');
  assert.equal(run.canReopenDoors, false, 'it has moved: no reopening');
});

test('a run started out on the line cannot open its doors there', () => {
  const run = createRun(straightTrack(), { startS: 1200, operation: 'manual' });
  assert.equal(run.canReopenDoors, false);
  assert.equal(openDoors(run), false);
  assert.equal(run.doors, 'closed');
});

/** A leg from A to B in the operation given, with something done on the way; returns its result. */
function result(operation, onTheWay = () => {}) {
  const track = straightTrack();
  const run = createRun(track, { operation });
  leaveFirst(run, track);
  let done = false;
  steps(run, track, 400, () => {
    if (done || run.legClock < 15) return;
    done = true;
    onTheWay(run, track);
  });
  return run.results.at(-1);
}

test('the results know the player drove, though the train made the stop', () => {
  const drove = result('semi', (run) => {
    moveHandle(run, -1);
    setOperation(run, 'auto');
  });
  assert.equal(drove.mode, 'auto');
  assert.equal(driverOf([drove]), 'Driven by you');
  const passedThrough = result('auto', (run) => {
    setOperation(run, 'manual'); // T goes round by way of Manual
    setOperation(run, 'auto');
  });
  assert.equal(driverOf([passedThrough]), 'Driven by the train');
});

test('only a player who closed the doors is told so', () => {
  assert.equal(driverOf([result('semi')]), 'Driven by the train. You closed the doors.');
  assert.equal(driverOf([result('auto', (run) => setOperation(run, 'semi'))]), 'Driven by the train');
});

test('the time of day runs on through the wait at the first station and the departure', () => {
  const track = straightTrack();
  const run = createRun(track);
  const leaves = 8 * 3600;
  const seen = [];
  steps(run, track, 30, () => seen.push(timeOfDay(run, leaves))); // waiting with the doors open
  closeDoors(run);
  for (let t = 0; t < 120 && run.phase !== 'running'; t += DT) { stepRun(run, track, DT); seen.push(timeOfDay(run, leaves)); }
  assert.equal(run.phase, 'running');
  steps(run, track, 5, () => seen.push(timeOfDay(run, leaves)));
  const jumps = seen.slice(1).map((t, i) => t - seen[i]);
  assert.ok(Math.max(...jumps.map(Math.abs)) < 0.1, `no jump: ${Math.min(...jumps)} to ${Math.max(...jumps)} s a step`);
  assert.ok(seen.at(-1) - seen[0] > 30, 'and it counts the wait');
});
