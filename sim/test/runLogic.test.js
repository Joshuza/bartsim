// What a stop, a departure and the end of a trip count as, each for both trains: when the ride begins, who made
// the stop, how long the train stands, what is announced when, and when the results may show. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { after, test } from 'node:test';
import { createCues, updateCues } from '../src/audio/cues.js';
import { AUDIO, setTrain, STOP } from '../src/config.js';
import { closeDoors, dwellLeftS, moveHandle, openDoors, setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { chainCenterlines, createTrack } from '../src/track.js';
import { controlsState } from '../src/ui/driverControls.js';
import { swallowKey } from '../src/ui/input.js';
import { driverOf, rideOver, stopWords } from '../src/ui/results.js';
import { joinTimetable, runTimetable } from '../src/ui/timetable.js';

const DT = 1 / 60;
const route = { radiusAt: () => Infinity, spaceAt: () => 'tunnel', sectionAt: () => '', otherTrackAt: () => ({ shared: true, side: 'left' }) };
const platform = (name, at, extra = {}) => ({ name, gtfs_stop_id: name, s_platform_start: at, s_platform_end: at + 214, s_center: at + 107, platform_side: 'left', ...extra });
/** A straight, level line past its last station. */
const straight = (...at) => createTrack({
  points: Array.from({ length: 401 }, (_, i) => [20 * i, 20 * i, 0, 0]),
  stations: at.map((start, i) => platform('ABCD'[i], start)),
  speed_limits: [{ s0: 0, s1: 8000, kmh: 80 }],
});
/** A leg into a stub, folded back onto the line the train goes on along, as at SFO. */
const folded = () => createTrack(chainCenterlines(
  {
    points: Array.from({ length: 101 }, (_, i) => [-2000 + 20 * i, -1900 + 20 * i, 0, 0]).filter((p) => p[0] <= -10),
    stations: [platform('Start', -1900), platform('Stub', -300)],
    segments: [{ s0: -2000, s1: -10, kind: 'bridge' }], speed_limits: [{ s0: -2000, s1: -10, kmh: 80 }],
    scheduled_run_times_s: [{ from: 'Start', to: 'Stub', seconds: 150 }],
    continues: { centerline: 'line.json', at_station: 'Stub', reverse: true, scheduled_dwell_s: 30, fold_s: 0, shared_from_s: -500 },
  },
  {
    points: Array.from({ length: 201 }, (_, i) => [20 * i, 100 - 20 * i, 0, 0]),
    stations: [platform('Stub', 86.64), platform('End', 3000)],
    segments: [{ s0: 0, s1: 4000, kind: 'at_grade' }], speed_limits: [{ s0: 0, s1: 4000, kmh: 100 }],
    scheduled_run_times_s: [{ from: 'Stub', to: 'End', seconds: 200 }],
  },
));

function until(run, track, done, each = () => {}, most = 600) {
  for (let t = 0; !done(run); t += DT) {
    assert.ok(t < most, `not within ${most} s: ${run.phase} at ${run.train.s.toFixed(1)}`);
    stepRun(run, track, DT);
    each(run);
  }
}
const wait = (run, track, seconds, each) => {
  let left = seconds;
  until(run, track, () => (left -= DT) < 0, each, seconds + 1);
};
const shut = (run) => run.phase === 'running' && run.doors === 'closed';
/** Close the doors and wait until they are shut and the train may go. */
const close = (run, track, each) => {
  assert.equal(closeDoors(run), true, run.message);
  until(run, track, shut, each);
};
/** Standing on the mark of the next station, its doors still shut. */
const toMark = (run, track) => until(run, track, (r) => r.atMark && r.train.v === 0);

after(() => setTrain('fotf'));
for (const train of ['fotf', 'legacy']) {
  const both = (name, check) => test(`${name} (${train})`, () => {
    setTrain(train);
    check();
  });

  both('in manual nothing is announced for the way before the train moves, and a cancelled departure starts it over', () => {
    const track = straight(300, 6000);
    const run = createRun(track, { operation: 'manual' });
    const cues = createCues();
    const heard = [];
    const listen = (r) => updateCues(cues, r, track, route).events.forEach(({ type }) => heard.push(type));
    const onTheWay = () => heard.filter((type) => /welcome|next_station|arriving|approaching/.test(type));
    close(run, track, listen);
    wait(run, track, 40, listen);
    assert.deepEqual(onTheWay(), [], 'standing with the doors shut');
    openDoors(run);
    until(run, track, (r) => r.doors === 'open', listen);
    close(run, track, listen);
    wait(run, track, 40, listen);
    assert.deepEqual(onTheWay(), []);
    moveHandle(run, 3);
    let moved = null;
    until(run, track, () => heard.includes('train_next_station'), (r) => {
      listen(r);
      if (r.train.v > 0) moved ??= r.clock;
      if (r.train.v > 12) r.train.handle = 0;
    });
    assert.ok(Math.abs(run.clock - moved - AUDIO.nextStationAfterS) < 0.2, `${run.clock - moved} s after it moved`);
    assert.deepEqual(onTheWay(), ['train_welcome', 'train_next_station']);
  });

  both('the stop is credited to whoever brought the train to rest, not to who opens the doors', () => {
    const track = straight(300, 2000, 4000);
    const byTrain = createRun(track, { operation: 'semi' });
    close(byTrain, track);
    until(byTrain, track, (r) => r.target === 1 && r.train.v === 0 && r.atMark);
    setOperation(byTrain, 'manual');
    openDoors(byTrain);
    until(byTrain, track, (r) => r.phase === 'dwell');
    assert.equal(byTrain.results[0].mode, 'auto');
    assert.equal(driverOf(byTrain.results), 'Driven by the train. You closed the doors.');

    const byHand = createRun(track, { operation: 'manual' });
    close(byHand, track);
    byHand.train.s = track.stopPoint(track.stations[1]) - 0.01; // the last of a stop by hand, so near that Auto has nothing to put right
    byHand.train.v = 0.05;
    byHand.train.handle = -2;
    toMark(byHand, track);
    setOperation(byHand, 'auto');
    until(byHand, track, (r) => r.phase === 'dwell');
    assert.equal(byHand.results[0].mode, 'manual');
    assert.equal(driverOf(byHand.results), 'Driven by you');
  });

  both('the dwell counts from the moment the train stands, with time left to open and to warn', () => {
    const track = straight(300, 2000, 4000);
    const whole = track.dwellSeconds(track.stations[1]);
    for (const [waited, left] of [[8, whole - 8], [90, STOP.doorOpenS + AUDIO.doorsClosingLeadS]]) {
      const run = createRun(track, { operation: 'semi' });
      close(run, track);
      until(run, track, (r) => r.train.v > 5);
      until(run, track, (r) => r.train.v < 1);
      setOperation(run, 'manual');
      run.train.s = track.stopPoint(track.stations[1]);
      run.train.v = 0;
      run.train.handle = -2;
      wait(run, track, waited);
      openDoors(run);
      until(run, track, (r) => r.phase === 'dwell');
      assert.ok(Math.abs(run.phaseTime - left) < 0.1, `${run.phaseTime} s left after ${waited} s, not ${left}`);
      until(run, track, (r) => r.doors === 'open');
      setOperation(run, 'auto');
      until(run, track, (r) => r.doors === 'closing');
      assert.ok(run.phaseTime > AUDIO.doorsClosingLeadS - 0.1, 'the whole warning is still heard');
    }
  });

  both('opened late at the reversal, the doors still wait for the walk to the other cab', () => {
    const track = folded();
    const run = createRun(track, { operation: 'manual' });
    close(run, track);
    run.train.s = track.stopPoint(track.stations[1]);
    run.train.handle = -2;
    wait(run, track, 60);
    openDoors(run);
    until(run, track, (r) => r.phase === 'dwell');
    setOperation(run, 'auto');
    until(run, track, (r) => r.doors === 'closing', (r) => assert.ok(r.doors !== 'closing' || !r.endChange, 'closing while the operator walks'));
  });

  both('the results wait until a train that ran through its last station stands, and the run time ends there', () => {
    const track = straight(300, 2000);
    const run = createRun(track, { operation: 'manual' });
    close(run, track);
    run.train.s = track.stopPoint(track.stations[1]) - 5;
    run.train.v = 20;
    until(run, track, (r) => r.phase === 'finished');
    assert.ok(run.train.v > 5);
    assert.equal(rideOver(run), false, 'still moving');
    assert.equal(run.endedS, null);
    until(run, track, (r) => r.train.v === 0);
    assert.equal(rideOver(run), true);
    assert.ok(Math.abs(run.endedS - run.clock) < 0.1);
    assert.ok(run.endedS > run.results[0].arrivedS + 5, 'the station keeps the time it was passed');
    wait(run, track, 3);
    assert.ok(run.clock - run.endedS > 2.9, 'and it stays the moment the train stood');
  });

  both('a trip that ends at the platform ends as the train came to rest', () => {
    const track = straight(300, 2000);
    const run = createRun(track, { operation: 'auto' });
    until(run, track, (r) => r.phase === 'finished');
    assert.equal(run.endedS, run.results[0].arrivedS);
    assert.equal(rideOver(run), true);
    assert.equal(rideOver({ ...run, results: [] }), false, 'a start past every stop has no ride to log');
  });

  both('a start on the exact mark of the reversal is turned round and goes on', () => {
    const track = folded();
    for (const operation of ['auto', 'semi', 'manual']) {
      const run = createRun(track, { operation, startS: track.stopPoint(track.stations[1]) });
      assert.equal(run.train.s, track.departurePoint(track.stations[1]));
      assert.equal(track.stations[run.target].name, 'End');
      if (operation === 'manual') moveHandle(run, 2);
      wait(run, track, 10);
      assert.ok(run.train.v > 1, `${operation} stands at ${run.train.v} m/s`);
    }
  });

  both('a start at the reversal joins the timetable as the train leaves it', () => {
    const track = folded();
    const run = createRun(track, { startS: track.stopPoint(track.stations[1]) + 1 });
    const table = runTimetable(track);
    joinTimetable(run, table, track);
    assert.ok(Math.abs(run.clock - table[1].departS) < 1e-6, `${run.clock - table[1].departS} s of the next leg counted already`);
  });

  both('in manual the doors panel says that the player gives the power', () => {
    const track = straight(300, 2000);
    const run = createRun(track, { operation: 'manual' });
    const note = () => controlsState(run, track.stations[0], track.stations[1]).note;
    closeDoors(run);
    assert.equal(note(), 'Power available once they are closed');
    until(run, track, (r) => r.phase === 'doors_closing');
    assert.equal(note(), 'Power available once they are closed');
    until(run, track, shut);
    assert.equal(note(), 'Doors closed. Power when ready');
    moveHandle(run, 2);
    until(run, track, (r) => r.train.v > 1);
    assert.equal(note(), 'Next platform on the left');
    const semi = createRun(track, { operation: 'semi' });
    closeDoors(semi);
    assert.equal(controlsState(semi, track.stations[0], track.stations[1]).note, 'The train leaves once the doors are shut');
  });

  both('the ride begins with the last closing of the doors before the train moves, on both clocks', () => {
    const track = straight(300, 2000, 4000);
    const run = createRun(track, { operation: 'manual' });
    let day = 0;
    const steady = (r) => {
      const now = r.waitedS + r.clock;
      assert.ok(Math.abs(now - day - DT) < 1e-6, 'the daylight never jumps');
      day = now;
    };
    close(run, track, steady);
    wait(run, track, 30, steady);
    openDoors(run);
    assert.equal(run.held, true, 'at the first station again, as before it left');
    until(run, track, (r) => r.doors === 'open', steady);
    close(run, track, steady);
    assert.ok(run.clock < 2 * DT && run.legClock < 2 * DT, `${run.clock} and ${run.legClock}`);
    wait(run, track, 12, steady);
    assert.equal(run.leftAtS, 0, 'since the last stop and the trip so far agree');
  });

  both('running through a station does not start "since the last stop" over', () => {
    const track = straight(300, 2000, 4000);
    const run = createRun(track, { operation: 'manual' });
    close(run, track);
    const left = run.leftAtS;
    run.train.s = track.stopPoint(track.stations[1]) - 5;
    run.train.v = 20;
    wait(run, track, 10);
    assert.equal(run.results[0].status, 'ran_through');
    assert.equal(run.leftAtS, left);
    assert.ok(run.clock - run.leftAtS > 9.9);
  });

  both('a train that stood at a platform and left with its doors shut did not run through it', () => {
    const track = straight(300, 2000, 4000);
    const run = createRun(track, { operation: 'manual' });
    close(run, track);
    run.train.s = track.stopPoint(track.stations[1]) - 0.01;
    run.train.v = 0.05;
    run.train.handle = -2;
    toMark(run, track);
    const stood = run.clock;
    wait(run, track, 10);
    run.train.handle = 3;
    until(run, track, (r) => r.results.length > 0);
    assert.match(run.message, /^Left B without opening the doors\. Continue to C\.$/);
    assert.equal(stopWords(run.results[0], 'imperial'), 'Doors not opened');
    assert.ok(Math.abs(run.results[0].arrivedS - stood) < 1, 'arrived as it came to rest, not as it left');
    run.train.s = track.stopPoint(track.stations[2]) - 5;
    run.train.v = 20;
    until(run, track, (r) => r.results.length > 1);
    assert.match(run.message, /^Ran through C without stopping\.$/, 'the next one is judged by itself');
  });

  both('at SFO the handle left at power goes to coast as the doors open, so the train waits there for the driver', () => {
    const track = folded();
    const run = createRun(track, { operation: 'manual' });
    close(run, track);
    for (let i = 0; i < 4; i += 1) moveHandle(run, 1);
    toMark(run, track); // the train makes this stop by itself, over the handle
    assert.equal(openDoors(run), true, run.message);
    assert.equal(run.train.handle, 0);
    until(run, track, (r) => r.canCloseDoors);
    close(run, track);
    const { s } = run.train;
    wait(run, track, 10);
    assert.equal(run.train.s, s, 'nothing was pressed since');
  });
}

test('the key that skips the walk to the other cab presses nothing, down or up', () => {
  const page = new EventTarget();
  const press = (type, code) => {
    const event = Object.assign(new Event(type, { cancelable: true }), { code });
    page.dispatchEvent(event);
    return event.defaultPrevented;
  };
  page.addEventListener('keydown', (event) => event.code === 'Space' && !event.defaultPrevented && swallowKey(event, page), { once: true });
  assert.equal(press('keydown', 'Space'), true);
  assert.equal(press('keyup', 'KeyW'), false, 'another key is let go as always');
  assert.equal(press('keyup', 'Space'), true, 'a button is pressed as Space comes up');
  assert.equal(press('keyup', 'Space'), false, 'and only that once');
  assert.match(readFileSync(new URL('../src/game.js', import.meta.url), 'utf8'), /if \(finishEndChange\(run\)\) swallowKey\(event\)/);
});

test('the menus and the HUD go by the moment the trip ended', () => {
  const read = (file) => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
  assert.match(read('ui/menus.js'), /!rideOver\(sim\.run\)/);
  assert.match(read('hud.js'), /run\.endedS \?\? run\.clock/);
  assert.match(read('hud.js'), /run\.clock - run\.leftAtS/);
});
