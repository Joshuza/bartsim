// How the train is operated, and its doors. BART trains normally run under automatic train
// operation: between stations the train drives itself and opens its doors on the mark, and the operator
// watches the line and closes them at each platform. ATO is "speed control, programmed stopping, and door
// operation" (BART Operations Rules); trains stop and open their doors automatically over 99% of the time (APTA,
// Defensive Ops 2020 part II, apta.com/wp-content/uploads/Defensive-Ops-APTA_Presentation-Defensive-Ops_2020-Part-II_FINAL.pdf);
// operators on Reddit say the same.
// In the sim the train leaves by itself as soon
// as the doors are shut (a separate dispatch button confused players).
// The sim offers three ways to play:
//
//   'semi'    semi-automatic, the default and BART's normal service. The train drives itself
//             between stations and opens the doors on the mark. The player closes them, and the
//             train leaves.
//   'manual'  the player drives with no help, and works the doors: in manual BART's operators open
//             them on command, as they say on Reddit. Driving a whole trip by hand is a game choice;
//             BART's road manual is held to 25 mph and is rare.
//   'auto'    the train does everything, doors and departures included, for watching.
//
// Moving the lever in semi-automatic hands the player the throttle for this leg only, and the mode stays as chosen
// The train takes it back for the programmed stop at the next mark, or once the player has left it standing for
// IDLE_S. A press on a later leg takes it again. In automatic the lever puts the train in manual, and so does the emergency
// brake in either.
//
// What this adds to the run (createRun calls initOperation, stepRun calls stepDoors and
// updateOperation), for the HUD, the sound and the buttons:
//   run.operation              'semi' | 'manual' | 'auto'
//   run.doors                  'closed' | 'opening' | 'open' | 'closing'
//   run.canOpenDoors, run.canReopenDoors, run.canCloseDoors   booleans
//   run.held                   standing at the first station, until the train leaves it
//   run.mode                   who has the throttle: 'auto' (automatic train operation) or 'manual' (the player: in
//                              manual, and in semi while they have taken it, hasTaken below)
// and the actions openDoors(run), closeDoors(run) and setOperation(run, mode).
// Each action returns true when it did something; when it is refused, run.message says why.
//
// A trip starts at its first platform with the doors open and riders boarding. The operator's first
// move is to close them, as at every stop after it; in automatic the train closes them once the dwell is up.
//
// Power is locked out while any door is not closed and locked, as on BART: the operator "can't move the train
// without having all the doors closed" (https://www.bart.gov/node/28226). The door interlock keeps propulsion
// off while any door's switch is open (NTSB RIR-23-02; FTA Safety Advisory 22-1). The train is held anyway while it stands (run.js); this also keeps the handle at Coast.
//
// The doors follow the run's phases (run.js), so the sound cues keep working from them:
//   running        doors closed, between stations or standing on the mark before they open; 'opening' once
//                  asked for, if the train stopped less than STOP.doorWaitS ago
//   dwell          doors opening, open, then the closing announcement (doors 'closing')
//   doors_closing  the chime and the door leaves closing, then (doors 'closed') a few seconds until the
//                  train moves off. In manual the player may leave at once
// Times are in config.js STOP and AUDIO with their sources. No three.js or DOM, so node tests it.
import { AUDIO, HANDLE_NOTCHES, STOP } from './config.js';

export const OPERATIONS = ['manual', 'semi', 'auto']; // in the switch's order, and T goes along it
const IDLE_S = 10; // left standing this long out on the line, a train the player took drives itself again
const LEAVING_S = 3; // power asked for this soon after the train leaves is still the press that started it

const INTERLOCK = 'No power with the doors open. Close the doors first.';

const OPERATION_WORDS = {
  semi: 'Semi-automatic. The train drives itself and opens the doors. You close them.',
  manual: 'Manual. You drive and work the doors.',
  auto: 'Automatic. The train drives itself and works the doors.',
};

/** Whole seconds of dwell left before the closing announcement, as the HUD and the cab screens count it. */
export const dwellLeftS = (run) => Math.ceil(Math.max(0, (run.phaseTime ?? 0) - AUDIO.doorsClosingLeadS));

/** The share of the dwell left before the closing announcement, 1 to 0, for the bar in the doors panel. */
export function dwellShare(run) {
  if (run.phase !== 'dwell' || run.doors === 'closing') return 0;
  const whole = (run.dwellS ?? 0) - AUDIO.doorsClosingLeadS;
  return whole > 0 ? Math.max(0, Math.min(1, (run.phaseTime - AUDIO.doorsClosingLeadS) / whole)) : 0;
}

/**
 * Give a new run its operation and door state: standing at the first platform with the doors open.
 * In automatic the train closes them after the station's dwell; the operator closes them at once.
 * @param {object} run from createRun
 * @param {'semi' | 'manual' | 'auto'} operation
 * @param {number} dwellS the first station's dwell, for automatic
 */
export function initOperation(run, operation, dwellS) {
  run.phase = 'dwell';
  run.doors = 'open';
  run.held = true;
  run.atMark = false; // standing on the next mark, doors not yet opened
  setOperation(run, operation);
  // The operator may close them at once: no dwell is left to count down (dwellLeftS).
  run.phaseTime = run.operation === 'auto' ? Math.max(dwellS, AUDIO.doorsClosingLeadS) : AUDIO.doorsClosingLeadS;
  run.dwellS = run.phaseTime;
  updateOperation(run);
}

/**
 * Switch between manual, semi-automatic and automatic operation, at any time. Going to manual keeps
 * the effort the train has now, on the nearest notch, so nothing jumps.
 * @param {object} run
 * @param {'semi' | 'manual' | 'auto'} operation
 */
export function setOperation(run, operation) {
  run.operation = OPERATIONS.includes(operation) ? operation : 'semi';
  const hadIt = run.operation === 'semi' && hasTaken(run); // the lever stays where the player has it
  run.mode = run.operation === 'manual' ? 'manual' : 'auto';
  if (run.mode === 'manual' && !hadIt) handOver(run);
  run.message = OPERATION_WORDS[run.operation];
  updateOperation(run);
  return true;
}

/** The handle goes to the player on the notch nearest to what the train is doing. */
function handOver({ train, held }) {
  train.autoDemand = null;
  // Held ready at the first station, the handle starts from coast, so one notch of power leaves.
  train.handle = held ? 0 : Math.max(-HANDLE_NOTCHES, Math.min(HANDLE_NOTCHES, Math.round(train.effort * HANDLE_NOTCHES)));
}

/** Whether the player has taken the throttle for this leg, in semi-automatic. */
export const hasTaken = (run) => run.mode === 'manual' && run.operation !== 'manual';

/** Whether the train is making the stop, down to its last moments, when automatic operation already holds it. */
const makesStop = ({ ato, legClock }) => ato.state === 'Station stop' || (ato.state === 'Holding' && legClock >= LEAVING_S);

/** Give the throttle back to the train where a leg the player took ends: at the programmed stop, or left standing. Each step, after ATO has looked ahead. */
export function endTaken(run) {
  if (!hasTaken(run)) return;
  const stopping = run.phase !== 'running' || run.ato.state === 'Station stop';
  if (!stopping && (run.stoodS < IDLE_S || run.train.emergency)) return;
  run.mode = 'auto';
  if (run.phase === 'running') run.message = stopping ? 'The train makes the stop.' : 'The train drives itself again.'; // else the doors' own words
}

/**
 * Move the handle so many notches toward power (or brake, below 0). While the train drives itself
 * between stations this takes the throttle: in semi-automatic until the next stop, in automatic by going to manual. No power with a door open (the interlock, above).
 * @param {boolean} [walking] the key is being held (ui/input.js): the handle then stops at Coast, so a
 *   long press never runs from power into brake, and the next press goes on
 */
export function moveHandle(run, notches, walking = false) {
  if (walking && (run.train.handle === 0 || run.mode === 'auto')) return;
  if (notches > 0 && run.doors !== 'closed') {
    if (!walking) refuse(run, INTERLOCK);
    return;
  }
  if (run.mode === 'auto') {
    if (run.phase !== 'running' || run.atMark || (notches > 0 && run.legClock < LEAVING_S)) return;
    if (run.operation === 'auto') setOperation(run, 'manual');
    else if (makesStop(run)) {
      if (!walking) refuse(run, 'The train is making the stop. Choose Manual to stop it yourself.');
      return;
    } else {
      run.mode = 'manual';
      handOver(run);
      run.stoodS = 0; // a train that stands gets its full IDLE_S
      run.message = 'You drive. The train makes the next stop itself.';
    }
  }
  if (run.phase === 'running') run.drove = true; // for the results (ui/results.js driverOf)
  run.train.handle = Math.max(-HANDLE_NOTCHES, Math.min(HANDLE_NOTCHES, run.train.handle + notches));
}

/** Says why a key did nothing. Counted, so the HUD says the same words again for a later press (hud.js). */
export const refuse = (run, why) => {
  run.refusals = (run.refusals ?? 0) + 1;
  run.message = why;
  return false;
};

/** Open the doors on the platform side: in manual, once the train stands on the mark, or to reopen them (below). */
export function openDoors(run) {
  if (run.canReopenDoors) return reopen(run);
  if (!run.canOpenDoors) return refuse(run, openBlockedReason(run));
  run.doors = 'opening'; // stepRun records the stop and starts the dwell, once the train has stood STOP.doorWaitS
  run.train.handle = Math.min(run.train.handle, 0); // the interlock: at SFO the train stops by itself, over a handle left at power
  run.message = 'The doors are opening.';
  updateOperation(run);
  return true;
}

/**
 * In manual the operator may reopen the doors until the train moves: during the announcement, while the leaves
 * close, and once they have met with the train standing for power. Semi-automatic and automatic leave by themselves.
 */
const reopenable = (run) =>
  run.operation === 'manual' && !run.endChange &&
  ((run.phase === 'dwell' && run.doors === 'closing') || run.phase === 'doors_closing' || (run.phase === 'running' && run.leftFrom === run.train.s && run.train.v === 0));

/** Back to the dwell at the same platform, its stop already logged; the dwell is over, so they close when the operator says. */
function reopen(run) {
  run.phase = 'dwell';
  run.doors = 'opening';
  run.doorTime = STOP.doorOpenS;
  run.phaseTime = 0;
  run.leftFrom = null;
  run.held = run.target === 1; // at the first station the ride has not begun yet: the clock starts as the doors close again
  run.train.handle = Math.min(run.train.handle, 0); // the interlock
  run.reopened = (run.reopened ?? 0) + 1; // audio/cues.js: the doors' sound, and the closing announcement once more
  run.message = 'The doors are opening again.';
  updateOperation(run);
  return true;
}

/** Start BART's closing sequence: "The doors are closing", the chime, the doors. */
export function closeDoors(run) {
  if (!run.canCloseDoors) return refuse(run, closeBlockedReason(run));
  startClosing(run);
  run.closedDoors = true; // for the results (ui/results.js driverOf)
  updateOperation(run);
  return true;
}

function startClosing(run) {
  run.doors = 'closing';
  // "The doors are closing" plays from now (audio/cues.js) and the chime follows it.
  run.phaseTime = AUDIO.doorsClosingLeadS;
  run.message = 'The doors are closing.';
}

/** The doors are shut: the train is under way on the next leg. From the first station, the run's clock starts now. */
export function depart(run) {
  if (run.held) {
    run.waitedS += run.clock; // more than once, if the doors were opened again before it left
    run.clock = 0;
  }
  run.phase = 'running';
  run.held = false;
  run.legClock = 0;
  run.leftAtS = run.clock;
  run.underwayS = 0;
  run.atMark = false;
  run.leftFrom = run.train.s; // until it moves, manual may still reopen the doors
  updateOperation(run);
}

function closeBlockedReason(run) {
  if (run.doors === 'closing') return 'The doors are already closing.';
  if (run.doors !== 'open') return 'The doors are not open.';
  if (run.phase === 'finished') return 'This is the end of the line.';
  if (run.endChange) return 'The doors stay open while you change ends.';
  return 'In automatic the train closes the doors itself.';
}

function openBlockedReason(run) {
  if (run.phase === 'finished') return 'This is the end of the line.';
  if (run.doors === 'closing') return 'The doors are closing.';
  if (run.phase === 'doors_closing') return 'The doors have closed. The train is about to leave.';
  if (run.doors === 'opening') return 'The doors are opening.';
  if (run.doors !== 'closed' || run.phase !== 'running') return 'The doors are already open.';
  if (run.operation !== 'manual') return 'Automatic train operation opens the doors itself.';
  if (run.train.v > 0) return 'Stop the train first.';
  return 'The doors open only with the train stopped on the mark at a platform.';
}

/** Work out what the operator may do now. Runs after every step and every action. */
export function updateOperation(run) {
  const operator = run.operation !== 'auto';
  run.canOpenDoors = run.operation === 'manual' && run.phase === 'running' && run.doors === 'closed' && run.atMark && run.train.v === 0;
  run.canReopenDoors = reopenable(run);
  run.canCloseDoors = operator && run.phase === 'dwell' && run.doors === 'open' && !run.endChange; // not while changing ends
}

/**
 * Door and dwell timers, each step. Automatic operation closes the doors when the dwell runs
 * out; otherwise they wait for the operator. In every operation the train leaves once they are shut.
 * @param {object} run
 * @param {number} dt seconds
 */
export function stepDoors(run, dt) {
  run.held &&= run.phase !== 'running'; // a check script may set the phase itself
  if (run.phase === 'running') {
    run.legClock += dt;
    if (run.train.v > 0 || run.underwayS > 0) run.underwayS += dt;
    if (run.train.v > 0) run.leftFrom = null;
    if (run.doors !== 'opening') run.doors = 'closed';
    return;
  }
  if (run.phase === 'finished') return;
  run.phaseTime = Math.max(0, run.phaseTime - dt);
  run.doorTime = Math.max(0, (run.doorTime ?? 0) - dt);
  if (run.phase === 'dwell') {
    if (run.doors === 'opening' && run.doorTime === 0) run.doors = 'open';
    if (run.operation === 'auto' && run.doors === 'open' && !run.endChange && run.phaseTime <= AUDIO.doorsClosingLeadS) {
      const left = run.phaseTime;
      startClosing(run);
      if (left > AUDIO.doorsClosingLeadS - dt) run.phaseTime = left; // the part of a frame gone by counts, or it adds up over a trip (test/frameRates.test.js)
    }
    if (run.doors === 'closing' && run.phaseTime === 0) {
      run.phase = 'doors_closing';
      run.phaseTime = STOP.doorCloseS;
    }
    return;
  }
  // doors_closing: the chime while the leaves close; they meet STOP.doorsShutS after it and
  // show closed from then on, and the train moves off when the phase's time is up. In manual the
  // player has power as soon as the leaves have met.
  if (STOP.doorCloseS - run.phaseTime >= STOP.doorsShutS) run.doors = 'closed';
  if (run.phaseTime > 0 && !(run.operation === 'manual' && run.doors === 'closed')) return;
  run.doors = 'closed';
  depart(run);
  run.message = run.operation === 'manual' ? 'Doors closed. You have the train.' : 'Doors closed. Automatic train operation has the train.';
}

/**
 * The time of day on the run, seconds after midnight: the first station's departure time, the wait there and the clock
 * since. depart() moves the wait from run.clock into run.waitedS, so only their sum runs on without a step. The HUD, the
 * other trains and the road traffic all read this one clock (a road clock that dropped the wait jumped back at departure).
 * @param {{waitedS: number, clock: number}} run
 * @param {number} departureS
 * @returns {number}
 */
export function timeOfDay(run, departureS) {
  return departureS + run.waitedS + run.clock;
}
