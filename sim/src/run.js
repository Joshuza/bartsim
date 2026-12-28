// One run from the first station to the last: the cab speed command and overspeed
// protection, who drives, and the station stops: where the train stopped against the mark,
// the leg's time and when it arrived. Nothing is scored. The doors and how the train is
// operated (semi-automatic, manual or automatic) are in operation.js.
// No three.js or DOM, so node can test it.
//
// What other modules read from the run each frame (keep these names working):
//   run.phase          'doors_closing' | 'running' | 'dwell' | 'finished'
//   run.phaseTime      seconds left in a door or dwell phase (0 while waiting for the operator)
//   run.held           standing at the first station, doors open, until it leaves (operation.js)
//   run.target         index of the next station to stop at
//   run.operation, run.doors, run.canOpenDoors, run.canCloseDoors   see operation.js
//   run.mode           who has the throttle: 'manual' (the handle) or 'auto' (automatic train operation)
//   run.speedCommand   the cab speed command at the front of the train, m/s (a BART code, or
//                      lower near the end of the track); run.speedCommandMph is the same as a whole number of mph
//   run.endCommand     the braking curve to the end of the track ahead (m/s), in force in every mode;
//                      run.endInForce is true while it is the lower of the two; run.endStopping is
//                      true while the train is braking itself onto the mark there
//   run.endChange      { station, leftS } while the operator changes ends at a reversal, else null
//   run.ato            { state, target } what automatic operation is doing, in either mode
//   run.limits         speed protection on (warning and penalty brake in manual)
//   run.train          see train.js: s, v, a, handle, lever, startCount, effort, autoDemand, brakeElectric,
//                      brakeFriction, emergency, penalty
import { ATC, ATP, AUDIO, G, HANDLE_NOTCHES, MPH, STOP, TRAIN } from './config.js';
import { atoDemand, programmedStop, stoppingSpeed } from './ato.js';
import { depart, endTaken, initOperation, refuse, setOperation, stepDoors, updateOperation } from './operation.js';
import { createTrain, leverNotch, stepTrain } from './train.js';
import { reversedFront } from './track.js';
import { shortName } from './ui/mapGeometry.js';

const metres = (m) => `${Math.abs(m).toFixed(3)} m`; // the HUD rounds it, in the player's units (hud.js inUnits)
const EMERGENCY_WORDS = 'Emergency brake. It resets once the train has stopped with the handle at coast or brake.';

/**
 * The operator's emergency brake. On a train that stands still it only says so. Like any other brake
 * the player puts on, it is manual from here on, with the handle at full brake, so the train stays stopped.
 */
export function applyEmergency(run) {
  if (run.train.emergency) return;
  if (run.train.v <= 0) {
    if (!run.canOpenDoors) refuse(run, 'The train is already stopped.');
    return;
  }
  if (run.operation !== 'manual') {
    setOperation(run, 'manual');
    run.train.handle = -HANDLE_NOTCHES;
  }
  run.drove = true;
  run.train.emergency = true;
  run.message = EMERGENCY_WORDS;
}

/**
 * @param {object} track from createTrack
 * @param {{ limits?: boolean, operation?: 'semi' | 'manual' | 'auto', mode?: 'manual' | 'auto' }} [options]
 *   limits: enforce speed limits in manual (warning and penalty brake)
 *   operation: how the train is operated (operation.js), semi-automatic unless given;
 *   mode: the older name for it, 'auto' or 'manual'
 *   startS: debug (?s=), start out on the line at this arclength instead of on the first platform
 *   service: the train's line, destination and length, as the announcements and cab display say
 *     them (audio/announcements.js Service); a Yellow Line train to Antioch unless given
 */
export function createRun(track, { limits = ATP.enabledByDefault, operation, mode, startS, service = AUDIO.service } = {}) {
  const first = track.stations[0];
  const run = {
    limits,
    service,
    mode: 'manual',
    train: createTrain(track.stopPoint(first)),
    phase: 'dwell', // 'doors_closing' | 'running' | 'dwell' | 'finished'
    phaseTime: 0, // seconds left in a door or dwell phase
    dwellS: 0, // how long the train stands with its doors open at this station
    target: 1, // index of the next station to stop at
    clock: 0, // seconds since the train left the first station, or while it stands ready, since the player sat down
    waitedS: 0, // how long it stood ready: the daylight and the other trains run by clock + waitedS
    legClock: 0, // seconds since the doors closed at the last station, or since it was run through
    leftAtS: 0, // clock as the doors closed at the last stop, or with a new start (joinTimetable)
    underwayS: 0, // seconds since the train first moved on this leg, 0 until then: the announcements go by it (audio/cues.js)
    endedS: null, // clock as the train came to rest at the end of the trip
    stoppedBy: null, // the operation that last brought the train to rest
    stoodS: 0, // how long the train has been at rest, 0 while it moves
    speedCommand: track.speedCommandAt(track.stopPoint(first)),
    speedCommandMph: 0,
    endCommand: Infinity,
    endInForce: false,
    endStopping: false,
    endChange: null,
    ato: { state: 'Holding', target: 0 },
    overspeed: false,
    overspeedTime: 0,
    shortReported: false,
    stoodAtS: null, // clock as the train came to rest at the next platform, its doors not open yet
    results: [], // one entry per station after the first
    message: '',
  };
  run.speedCommandMph = Math.round(run.speedCommand / MPH);
  initOperation(run, operation ?? mode ?? 'semi', track.dwellSeconds(first) - STOP.doorWaitS);
  if (run.mode === 'manual') run.train.lever = run.train.handle;
  run.message = '';
  if (startS != null) startOnTheLine(run, track, startS);
  else if (first.reverse) turnRound(run, first); // a trip from SFO leaves from the far end of its platform
  return run;
}

/**
 * The train turns round at a reversal station (track.js chainCenterlines): the driver changes ends,
 * so the front is now the old back, on the line the run carries on along. It stands still there.
 */
function turnRound(run, station) {
  run.train.s = reversedFront(run.train.s, station.reverse.fold_s);
  run.train.v = 0;
  run.train.a = 0;
}

/** Put the train at startS with the next station ahead as its stop; it leaves on the first step. */
function startOnTheLine(run, track, startS) {
  run.train.s = outOfTheFold(track, startS);
  startS = run.train.s;
  run.doors = 'closed'; // they are shut already
  const ahead = track.stations.findIndex((station) => track.stopPoint(station) > startS);
  if (ahead < 0) {
    // Past every stop: the train stands there with nothing to stop at and nothing to log.
    run.target = track.stations.length;
    run.phase = 'finished';
    run.message = '';
    return;
  }
  run.target = Math.max(1, ahead);
  run.shortReported = true; // standing at the start is not a stop short of the mark; moving clears it
  // Under way at once, so a leg time set from the timetable
  // (ui/timetable.js joinTimetable) is not reset by departing on the first step.
  run.phaseTime = 0;
  depart(run);
  run.leftFrom = null; // it left no platform, so there are no doors to open again (operation.js reopenable)
  updateOperation(run);
  run.speedCommand = track.speedCommandAt(startS);
  run.speedCommandMph = Math.round(run.speedCommand / MPH);
  run.message = '';
}

/**
 * Between a reversal stop and where the turned train's front stands, the line runs into the stub
 * and folds back over itself (track.js), and a run never stands there: it turns round from the
 * stop straight to the far side. A start in there begins turned round instead.
 */
function outOfTheFold(track, s) {
  for (const station of track.stations) {
    if (!station.reverse) continue;
    const stop = track.stopPoint(station);
    const turned = reversedFront(stop, station.reverse.fold_s);
    if (s >= stop && s < turned) return turned;
  }
  return s;
}

function recordStop(run, track, error, status) {
  const station = track.stations[run.target];
  const leftShut = status === 'ran_through' && run.stoodAtS !== null; // it stood at the platform and left, the doors never opened
  const madeBy = (run.train.v === 0 && run.stoppedBy) || run.operation;
  run.results.push({
    station: station.name,
    status,
    errorM: error,
    legS: run.legClock - run.stoodS,
    // When it came to rest, on the run's clock, as ui/timetable.js runTimetable gives the timetable's.
    arrivedS: leftShut ? run.stoodAtS : run.clock - run.stoodS,
    leftShut,
    // Who brought it to rest, whoever opens the doors then; run through, who drives.
    mode: madeBy === 'manual' ? 'manual' : 'auto',
    operation: madeBy,
    drove: Boolean(run.drove), // the player has moved the handle under way on this trip, whoever made this stop
    closedDoors: Boolean(run.closedDoors), // and has closed the doors
  });

  const next = track.stations[run.target + 1];
  const onward = next ? ` Continue to ${shortName(next.name)}.` : '';
  const side = error < 0 ? 'short of' : 'past';
  const doorSide = station.platform_side && station.platform_side !== 'both' ? ` on the ${station.platform_side}` : '';
  // Under 5 cm reads as "0.0 m", so say it plainly instead.
  const where = Math.abs(error) < 0.05 ? 'on the mark' : `${metres(error)} ${side} the mark`;
  if (status === 'ok') run.message = `Doors open${doorSide} at ${shortName(station.name)}. Stopped ${where}.`;
  if (status === 'overshot') run.message = `Overshot ${shortName(station.name)} by ${metres(error)}. Doors stay closed.${onward}`;
  if (status === 'ran_through') run.message = `${leftShut ? `Left ${shortName(station.name)} without opening the doors.` : `Ran through ${shortName(station.name)} without stopping.`}${onward}`;

  run.target += 1;
  run.legClock = 0;
  run.underwayS = 0;
  if (status === 'overshot') run.leftAtS = run.clock; // it stopped there; one it ran through is no stop
  run.atMark = false;
  run.stoodAtS = null;
  // Also after an overshoot: the stub ends at the platform, so the train can only go back out.
  if (next && station.reverse) run.endChange = { station, leftS: STOP.changeEndsS, turned: false };
  if (status === 'ok') {
    run.doors = 'opening';
    run.doorTime = STOP.doorOpenS;
  }
  if (!next) {
    run.phase = 'finished';
    if (status !== 'ran_through') run.endedS = run.clock - run.stoodS; // else once it stands (stepFinished)
    if (status === 'ok') run.doors = 'open'; // the end of the line: everyone off
  } else if (status === 'ok') {
    run.phase = 'dwell';
    // The dwell counts from the moment the train stands, not from the doors. Opened late, they still have the time to open
    // and "The doors are closing" to be said.
    run.phaseTime = Math.max(STOP.doorOpenS + AUDIO.doorsClosingLeadS, track.dwellSeconds(station) - run.stoodS);
    run.dwellS = run.phaseTime;
  }
}

/**
 * The changing of ends at a reversal: once the doors are open (at once after an overshoot, when
 * they stay shut), the operator walks to the other cab. Halfway through, while the view glides
 * between the cabs (cameras.js), the train turns round. The train is held meanwhile.
 */
function stepEndChange(run, dt) {
  const change = run.endChange;
  if (!change || run.doors === 'opening') return;
  if (change.leftS === STOP.changeEndsS && run.doors === 'open') run.message = `Changing ends at ${shortName(change.station.name)}.`;
  change.leftS = Math.max(0, change.leftS - dt);
  if (change.leftS <= STOP.changeEndsS / 2) turnOnce(run, change);
  if (change.leftS === 0) run.endChange = null;
}

function turnOnce(run, change) {
  if (change.turned) return;
  turnRound(run, change.station);
  change.turned = true;
  run.message = `This train now runs to ${run.service.destination}.`; // said on the walk, before the operator is in the other cab
}

/**
 * Skip to the end of a changing of ends under way (any key, game.js): the train turns round now
 * if it has not yet. Returns whether there was one to skip.
 */
export function finishEndChange(run) {
  const change = run.endChange;
  if (!change || change.leftS === STOP.changeEndsS) return false; // not started: the doors are still opening
  turnOnce(run, change);
  run.endChange = null;
  updateOperation(run); // the doors can be closed at once, not only from the next step
  return true;
}

/** Metres to where the line's last stop before the end of the track ahead has its mark (track.js lastMarkAhead). */
const metresToEnd = (run, track) => track.lastMarkAhead(run.train.s) - run.train.s;

/**
 * The braking curve to the end of the track ahead (track.js endAhead): a stub terminal's platform
 * end, or the end of the line. It ends on a stub's stop mark, STOP.stubStopM short of the end or less for a long train, so
 * a train it stops stands on the mark, doors and all, however it came in.
 * The command shown is the speed from which a stop at ATC.brakeRate, built up at the jerk limit
 * from the braking the train already has, ends there; a downgrade lowers the rate. It lowers the cab speed command near the end in
 * every mode, limits on or off. The train keeps to it by itself (stepEndStop).
 */
function endCurve(run, track) {
  const { train } = run;
  const fullService = TRAIN.brakeService + G * track.grade(train.s, TRAIN.lengthM);
  run.endCommand = stoppingSpeed(metresToEnd(run, track), Math.min(ATC.brakeRate, 0.9 * fullService), train.a);
  const command = track.speedCommandAt(train.s);
  run.endInForce = run.endCommand < command;
  run.speedCommand = Math.min(command, run.endCommand);
  run.speedCommandMph = Math.round(run.speedCommand / MPH);
}

/**
 * The end of the track, in every mode: from the point where a normal stop just reaches the mark,
 * the train makes that stop by itself whatever the handle asks for, unless the driver brakes
 * harder. It is not a penalty brake, which would stop the train short of the platform.
 * A driver who stopped short can pull forward and is stopped again; on the mark the brake holds
 * the train.
 */
function stepEndStop(run, track) {
  const { train } = run;
  const toEnd = metresToEnd(run, track);
  const held = toEnd <= 0;
  const brake = held ? -1 : programmedStop(train, track, toEnd, run.endStopping);
  const began = brake !== null && !held && !run.endStopping;
  run.endStopping = brake !== null && !held;
  if (brake === null) return;
  const asked = train.autoDemand ?? leverNotch(train) / HANDLE_NOTCHES;
  if (brake >= asked) return;
  train.autoDemand = brake;
  if (began && run.mode === 'manual') run.message = 'The track ends ahead. The train is stopping itself.';
}

/** Overspeed warning and penalty brake against the cab speed command, with limits on. */
function stepProtection(run, track, dt) {
  const { train } = run;
  const limit = run.limits ? track.speedCommandAt(train.s) : Infinity; // the end of the track needs neither (stepEndStop)
  run.overspeed = train.v > limit + ATP.warnMargin;
  // A driver already braking for the code is left to it: a 20 mph drop takes longer than the delay even at full service.
  const braking = train.effort <= -ATP.assuredBrake;
  run.overspeedTime = train.v > limit + ATP.penaltyMargin && !braking ? run.overspeedTime + dt : 0;
  if (!train.penalty && run.overspeedTime >= ATP.penaltyDelayS) {
    train.penalty = true;
    run.message = 'Penalty brake. You were over the speed command. It releases at the speed limit with the handle at coast or brake.';
  } else if (train.penalty && train.v <= limit && (train.handle <= 0 || run.mode === 'auto')) {
    train.penalty = false;
    run.message = 'Penalty brake released.';
  }
  if (train.emergency && train.v === 0 && (train.handle <= 0 || run.mode === 'auto')) {
    train.emergency = false;
    // Said only over the brake's own message, so a stop's result (a run-through) stays up.
    if (run.message === EMERGENCY_WORDS) run.message = 'Emergency brake reset.';
  }
}

/**
 * What the train is asked for: ATO's effort while it drives itself, and the handle alone while the player has it.
 */
function setDemand(run, track, stopAt) {
  const { train } = run;
  // A programmed stop once begun runs to its own mark (ato.js), never on to the next one.
  const stopping = run.ato?.state === 'Station stop' && run.atoStopAt === stopAt;
  run.atoStopAt = stopAt;
  run.ato = atoDemand(train, track, stopAt, ATC.regulateBelow, stopping);
  endTaken(run);
  if (run.mode === 'auto') {
    train.autoDemand = run.ato.demand;
    train.handle = Math.round(run.ato.demand * HANDLE_NOTCHES); // the handle shows what ATO is doing
  } else {
    train.autoDemand = null;
  }
}

/**
 * Standing inside the tolerance, but about to move on to the mark: automatic operation has not
 * finished its stop. A manual driver stops where they choose.
 */
const stillCreeping = (run) => run.mode === 'auto' && run.ato.state !== 'Holding';

/** Stopped, moving or past the mark of the next station. */
function stepStop(run, track, station, mark) {
  const { train } = run;
  const error = train.s - mark; // positive is past the mark
  const wasAtMark = run.atMark;
  run.atMark = false;
  if (train.v === 0 && train.s > station.s_platform_start) run.stoodAtS ??= run.clock - run.stoodS;
  if (train.v > 0) {
    run.shortReported = false;
    if (error > STOP.runThroughM) recordStop(run, track, error, 'ran_through');
  } else if (Math.abs(error) <= STOP.toleranceM && stillCreeping(run)) {
    run.shortReported = false; // the programmed stop is still bringing it onto the mark
  } else if (Math.abs(error) <= STOP.toleranceM) {
    // Automatic train operation opens the doors itself, in semi-automatic too; in manual they wait for the operator.
    run.atMark = true;
    if (run.operation !== 'manual' && run.stoodS >= STOP.doorWaitS) recordStop(run, track, error, 'ok');
    else if (run.operation === 'manual' && !wasAtMark) run.message = `Stopped on the mark at ${shortName(station.name)}. Open the doors.`;
  } else if (error > 0) {
    recordStop(run, track, error, 'overshot');
  } else if (train.s > station.s_platform_start && !run.shortReported) {
    run.shortReported = true;
    run.message = `Stopped ${metres(error)} short at ${shortName(station.name)}. Pull forward to the mark.`;
  }
}

/**
 * After the last stop there is nothing left to warn of, and a brake that had acted lets go once the
 * train stands: nothing else would reset them, and the cab showed the alarm for good. A run that
 * finished on the move, by running through the last stop of a trip that ends mid-line, brakes to
 * a stand instead of freezing where it was.
 */
function stepFinished(run, track, dt) {
  const { train } = run;
  run.overspeed = false;
  if (train.v > 0) {
    train.autoDemand = -1;
    stepTrain(train, track.grade(train.s, TRAIN.lengthM), dt, true);
    train.s = Math.min(train.s, track.length);
    if (train.v === 0) run.endedS = run.clock;
  } else {
    train.emergency = false;
    train.penalty = false;
  }
}

/** Advance the whole run by dt seconds. Changes run in place. */
export function stepRun(run, track, dt) {
  const { train } = run;
  run.clock += dt; // also once finished: the doors open, people get off and other trains run by it
  if (run.phase === 'finished') return stepFinished(run, track, dt);
  run.stoodS = train.v > 0 ? 0 : run.stoodS + dt;
  // The operator asked for the doors on the mark (operation.js openDoors): they open, and the stop
  // counts, once the train has stood long enough.
  if (run.phase === 'running' && run.doors === 'opening' && run.stoodS >= STOP.doorWaitS) {
    recordStop(run, track, train.s - track.stopPoint(track.stations[run.target]), 'ok');
  }
  stepDoors(run, dt);
  stepEndChange(run, dt);

  const station = track.stations[run.target];
  const mark = station ? track.stopPoint(station) : train.s;
  setDemand(run, track, run.phase === 'running' ? mark : null);
  if (run.phase === 'running') stepEndStop(run, track);

  const moving = train.v > 0;
  stepTrain(train, track.grade(train.s, TRAIN.lengthM), dt, run.phase !== 'running' || run.doors === 'opening' || run.endChange != null);
  if (train.s >= track.length) {
    train.s = track.length; // end of the built track
    train.v = 0;
  }
  if (moving && train.v === 0) run.stoppedBy = run.operation;

  endCurve(run, track);
  stepProtection(run, track, dt);

  if (run.phase === 'running' && run.doors !== 'opening' && !run.endChange) stepStop(run, track, station, mark);
  updateOperation(run);
}
