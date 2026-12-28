// The action line under the HUD's top band: the one place that always says what to do next, with
// the key to press (or, on a touch screen, the button or the lever). When there is nothing to do it
// says that too, because a player who sees nothing cannot tell waiting from being stuck. Once read, such a note leaves the
// window clear (createPassingNotes). London Tube Simulator 3D teaches its driving with one line like this.
//
// nextAction gives { tone, parts }. The tone is 'do' (the player's turn, drawn in yellow, --your-turn in hud.css), 'info'
// (nothing to press) or 'alarm' (red). Parts are strings, {b: 'words'} in bold, or {key: 'S'} drawn
// as a key cap. newsMessage drops the run's own messages (run.js, operation.js) the line already covers.
// Both are plain data and arithmetic, so node tests them (test/coach.test.js).
import { ATP, G, HANDLE_NOTCHES, STOP, TRAIN } from '../config.js';
import { dwellLeftS, hasTaken } from '../operation.js';
import { resistanceAccel, tractionAccel } from '../train.js';
import { speedIn, stopDistanceIn } from './units.js';
import { PHONE_TEST } from '../phoneTest.js';

// "Brake now" for a lower limit ahead once slowing for it needs this much of the normal brake.
export const brakeAdvice = () => 0.6 * TRAIN.brakeService; // read when asked: it is the trip's train's (config.js setTrain)
// "Brake now" counts the room left for slowing down after the player has taken this long to react and the brake to
// build up (hud.js limitAhead). Without it the advice came about a second late: a driver braking when it lit still
// crossed a 50 to 36 code drop at 42 mph and drew the penalty brake (the codes read from the Cab Cam).
export const BRAKE_ADVICE_REACTION_S = 1.5;
const STOP_COACH_M = 500; // in manual, the stop is coached from this far out, or from further at speed (coachFromM)
const notchMps2 = () => TRAIN.brakeService / HANDLE_NOTCHES; // what one notch of brake takes off the speed
// How far out the stop is coached (coachFromM). The run in itself is planned further down, from stopPlan.
const REACT_S = 2.5; // from the line changing to the train answering: reading, the key, the lever, the brakes
const START_NOTCHES = 2.5; // a stop that would need this much from here is coached
const FAR_M = 50;
const CREEP_MPS = 5; // rolling up to a mark further off
const CREEP_MPS2 = 0.2;
const COAST_SHORT_M = 5; // uphill, coasting would stand further short of the mark than this: the power stays on
const STANDING_MPS = 0.05;
const LIMIT_BRAKE = 3; // the notch for slowing to a lower limit
const LIMIT_SPARE_NOTCHES = 0.3; // a little over what the limit takes, for a need that grows while the driver answers
const OVER_BRAKE = 2; // and for getting back under the one here
const EASE_OFF_S = 1.5; // let the brake off this long before the speed is right
const PULL_UP_M = 230; // standing this close to the mark, the train is at the platform and short of it
const MOVING_MPS = 0.5; // slower than this counts as standing
const ROLLING_MPS = 1; // with the handle at Coast, so a train rolling to a stop is not asked for power in two wordings
export const OVER_MPS = 1; // this far over the limit before the line says so
const ROOM_MPS = 4; // this far under the limit, the line offers more speed
const LOWER_NEAR_M = 800; // with a lower limit this close, it does not
const WELL_UNDER = 0.6; // below this share of the limit power is asked for, and stays asked until it is on
const PULL_MPS2 = 0.5; // what the notch it asks for then gains, the slope taken off: more notches uphill
const STANDS_WITHIN_S = 60; // coasting would stand this soon, short of the stop: power is asked for
const COAST_UNDER_MPS = 1; // under power, the line asks for Coast once the speed would come this near the limit after REACT_S
const BRAKE_UNDER_MPS = 0.5; // coasting downhill, it asks for Brake 1 once the speed would come this near it after REACT_S
const GAINING_MPS2 = 0.05; // coasting gains speed faster than this: downhill
const EASY_NOTCHES = 1; // the braking a newcomer is eased down to a lower limit with, after REACT_S

// The keys, and what a gamepad and a touch screen have in their place. The keys and the gamepad's
// buttons are ui/input.js's bindings (test/coach.test.js compares them). The touch lever has its notches marked
// beside it, so there the words "Power" and "Brake" are enough and no cap is drawn.
const CONTROLS = {
  power: { key: 'W', pad: 'RT', touch: '' },
  brake: { key: 'S', pad: 'LT', touch: '' },
  open: { key: 'O', pad: 'D-pad left', touch: 'Open' },
  close: { key: 'X', pad: 'D-pad right', touch: 'Close' },
  look: { key: 'Drag', pad: 'Right stick', touch: 'Drag' }, // these four for the invitations of a first drive (ui/firstDrive.js)
  nextView: { key: 'V', pad: 'B', touch: 'View' },
  horn: { key: 'Q', pad: 'X', touch: 'Horn' },
  pause: { key: 'Esc', pad: 'Menu / Start', touch: 'Menu' },
};

// The test version for phones has one button for both doors, so its hints name that (phoneTest.js).
const PHONE_DOORS = { open: 'Doors', close: 'Doors' };

/**
 * A control as a key cap: the key, or what a touch screen or the gamepad in use has for it.
 * @param {boolean} [phone] the test version for phones, whose touch buttons differ for the doors
 */
export const keyCap = (control, touch, pad, phone = PHONE_TEST) =>
  ({ key: (touch && phone && PHONE_DOORS[control]) || CONTROLS[control][touch ? 'touch' : pad ? 'pad' : 'key'], control });

/** A line that asks the player for something, and one that only tells. */
export const turn = (...parts) => ({ tone: 'do', parts });
export const info = (...parts) => ({ tone: 'info', parts });
/** Between two parts: what follows starts a new row. */
export const NEW_ROW = { row: true };
/** The same, for what stays true for the whole way to the next station: it goes once it has been read (createPassingNotes). */
const passingInfo = (...parts) => ({ ...info(...parts), passing: true });
const alarm = (...parts) => ({ tone: 'alarm', parts });

/**
 * What to do next. There is always an answer.
 * @param {object} run from createRun
 * @param {{units: string, touch: boolean, pad?: boolean, toStopM: number, stationName: string,
 *   lower: {words: string, limit: number, s0: number} | null, brakeNeeded: number, slowingMps2?: number, boarding?: boolean}} at
 *   pad: a gamepad is in use; slowingMps2: from slowingOf; boarding: somebody gets on or off (people.js);
 *   stationName: the next stop; lower: the next lower limit ahead; brakeNeeded: the braking that
 *   slowing for it takes (m/s²)
 * @returns {{tone: 'do' | 'info' | 'alarm', parts: (string | {b: string} | {key: string})[]}}
 */
export function nextAction(run, at) {
  const key = (control) => keyCap(control, at.touch, at.pad);
  return alarmAction(run, at, key) ?? heldAction(run, at, key) ?? stationAction(run, at, key) ?? drivingAction(run, at, key);
}

/** The brakes the train puts on by itself, and the way out of each. */
function alarmAction(run, at, key) {
  const { train } = run;
  const powerOn = run.mode === 'manual' && train.handle > 0;
  if (train.emergency || train.penalty) {
    const name = { b: train.emergency ? 'Emergency brake' : 'Penalty brake' };
    // Coasting alone releases neither: the emergency brake waits for the stop, the penalty brake for the limit.
    const when = train.emergency ? 'It releases once the train has stopped.' : 'It releases at the speed limit.';
    if (powerOn) return alarm(name, key('brake'), `Handle to Coast. ${when}`);
    return alarm(name, when);
  }
  if (run.overspeed) {
    // The notch that holds off the penalty brake (ATP.assuredBrake), so a newcomer knows how far to go.
    const notch = Math.ceil(ATP.assuredBrake * HANDLE_NOTCHES);
    const { value, unit } = speedIn(at.units, run.speedCommand);
    return alarm(...slowDown('Slow down now', notch, `The limit is ${value}.`, `${value} ${unit}`, run, key).parts);
  }
  return null;
}

/** At the first station the doors stand open, and closing them is the operator's first move. */
function heldAction(run, at, key) {
  if (!run.held || run.operation === 'auto' || run.doors !== 'open') return null;
  return turn({ b: 'Close the doors' }, key('close'), run.operation === 'manual' ? 'Then take power.' : `Then the train leaves for ${at.stationName}.`);
}

/** At a platform: the doors, and waiting for people to board. Null between stations. */
function stationAction(run, at, key) {
  const player = run.operation !== 'auto'; // in automatic the train works the doors
  if (run.phase === 'finished') {
    const missed = (run.results?.at(-1)?.status ?? 'ok') !== 'ok'; // the last platform run through or overshot
    return info({ b: 'End of the trip' }, missed ? 'The doors stay closed.' : 'All passengers leave the train here.');
  }
  if (run.endChange) return info({ b: 'Changing ends' }, 'You walk to the cab at the other end.');
  if (run.phase === 'running') {
    if (run.doors === 'opening') return info({ b: 'Doors opening' });
    return player && run.atMark && run.canOpenDoors ? turn({ b: 'Open the doors' }, key('open'), 'You are on the mark.') : null;
  }
  if (run.phase === 'doors_closing' && run.doors === 'closed') return info({ b: 'Doors closed' }, 'The train is about to leave.');
  if (run.phase === 'doors_closing' || run.doors === 'closing') {
    return info({ b: 'Doors closing' }, run.operation === 'manual' ? 'Power available once they are closed.' : 'Wait for the train to start.');
  }
  if (player && run.doors === 'open' && dwellLeftS(run) === 0) return turn({ b: 'Close the doors' }, key('close'), 'The dwell is over.');
  if (!player) return info({ b: 'Station dwell' }, 'The train closes the doors.');
  return info({ b: 'Station dwell' }, at.boarding ? 'Passengers are boarding. Close the doors when it is over.' : 'The doors are open. Close them when it is over.');
}

function drivingAction(run, at, key) {
  const { train } = run;
  const atPlatform = Math.abs(at.toStopM) < PULL_UP_M;
  if (hasTaken(run)) return takenAction(run, at, key);
  if (run.operation !== 'manual') forgetRequests(run); // the train drives: nothing asked before may come back on a later leg
  if (run.operation === 'auto') return passingInfo({ b: 'Automatic operation' }, `${at.stationName} is next.`);
  if (run.operation === 'semi') {
    const stopping = run.ato?.state === 'Station stop' || (train.v < MOVING_MPS && atPlatform);
    if (stopping) return info({ b: `Station stop at ${at.stationName}` }, 'The train opens the doors on the mark.');
    return passingInfo({ b: 'Semi-automatic operation' }, `${at.stationName} is next.`);
  }
  if (train.v < (train.handle === 0 ? ROLLING_MPS : MOVING_MPS) && !atPlatform) return standingAction(at, key);
  return manualAction(run, at, key);
}

/** The player has the throttle until the next stop, which the train makes: only a limit needs a word. */
function takenAction(run, at, key) {
  const line = run.train.v < MOVING_MPS ? null : manualAction(run, { ...at, toStopM: Infinity }, key);
  const slows = line?.asks > 0 || (line?.asks === 0 && run.train.handle > 0); // not the notch to run at, nor to let a brake go
  return slows ? line : passingInfo({ b: 'You drive' }, `The train stops itself at ${at.stationName}.`);
}

function standingAction({ stationName }, key) {
  return turn({ b: 'Power away' }, key('power'), `${stationName} is next.`);
}

/** Moving, in manual: the limits, then the stop, then how fast to go. */
function manualAction(run, at, key) {
  const line = manualLine(run, at, key);
  const { pending, open } = answersOf(run);
  // The same notch asked again, in other words, keeps the words being answered: into Daly City 'Power off' changed its
  // reason as the limit passed, a newcomer read it again from the start, and held power 2.2 s longer.
  if (pending && line?.asks === pending.n) return pending.action;
  // Coast keeps its words until the handle is there, however slow the answer: two notches into it, "The limit is 36."
  // became "Platform ahead." into Montgomery St.
  const coastAgain = open?.n === 0 && line?.asks === 0;
  // Out of SFO 18 went up to 36 and power was asked for in between: new words, or the line said 18 near 36.
  if (coastAgain && !requests.get(run)) open.action = line;
  if (coastAgain && Math.sign(run.train.handle) === Math.sign(open.from)) return open.action;
  if (line.asks !== undefined) answersOf(run).asked(line);
  return standingRequest(run, at, line);
}

const CLEAR_S = 2; // the speed has to stay clear of the limit this long before a request to slow is taken back
const requests = new WeakMap(); // by run: the request to slow that is on the line, and when it was last needed

function forgetRequests(run) {
  requests.delete(run);
  const book = answerBook.get(run);
  if (book) book.asked = null;
}

/**
 * A request to slow stays until the driver has answered it or the need is plainly gone. Each notch of power let off
 * lowers the speed to come, and the line was taken back half answered and asked again seconds later.
 * It only outlasts a passing note: any other line is newer or more urgent, and takes its place.
 */
function standingRequest(run, at, line) {
  const { train, clock } = run;
  if (!line.passing) {
    requests.set(run, line.asks === undefined ? null : { line, neededAt: clock });
    return line;
  }
  const request = requests.get(run);
  if (!request) return line;
  const gain = Math.max(train.a ?? 0, 0);
  const { keepUnder } = keepUnderOf(run, at);
  // Coast asked from power stays until the speed is down to where power would be offered again: on Power 1 at 47 mph
  // under 50 a rise slowed the train for 8 s, the line went blank, and asked for Coast again 11 s later,
  // MacArthur toward Ashby).
  const stillNear = request.line.asks === 0 && train.handle > 0 && train.v > keepUnder - ROOM_MPS;
  if (stillNear || train.v + gain * (REACT_S + CLEAR_S) > keepUnder - COAST_UNDER_MPS) request.neededAt = clock;
  const bites = train.handle < 0 && train.a < 0; // the notch on already slows it
  if (train.handle > -request.line.asks && !bites && clock - request.neededAt < CLEAR_S) return request.line;
  requests.delete(run); // answered or past: power taken later must not bring it back
  return line;
}

/**
 * The limit to keep under now: the one in force, or less with a lower one near, the speed from which Brake 1 after
 * REACT_S just meets it. Asked only past limit + OVER_MPS (hud.js limitAhead), a newcomer under power came up to a
 * lower limit, 70 to 50 at Ashby northbound, and met it 1.4 mph over.
 */
function keepUnderOf({ train, speedCommand }, { lower }) {
  const toLowerM = lower ? lower.s0 - train.s - train.v * REACT_S : Infinity;
  const easesTo = lower ? Math.sqrt(lower.limit ** 2 + 2 * EASY_NOTCHES * notchMps2() * Math.max(toLowerM, 0)) : Infinity;
  return { toLowerM, keepUnder: Math.min(speedCommand, easesTo) };
}

/** The line for manual running, the notch it asks for in `asks` when it names one. */
function manualLine(run, at, key) {
  const { train } = run;
  const limit = speedIn(at.units, run.speedCommand);
  const answers = answersOf(run);
  // What coasting would gain here, the brake taken out (as stopsInM): downhill above 0. Under power, the slope's share.
  // Just after Power off the power still fading out is not a downhill: read as one, it asked for Brake 1 at 32 mph
  // under 36.
  const effort = train.effort ?? 0;
  const coastGain = train.handle > 0 ? -(at.slowingMps2 ?? 0) : (train.a ?? 0) + Math.max(-effort, 0) * TRAIN.brakeService - Math.max(effort, 0) * tractionAccel(train.v);
  const { toLowerM, keepUnder } = keepUnderOf(run, at);
  // Coasting would take it to the limit, as it will be then, before a notch asked now could bite: the stop coach does
  // not let go then.
  const thenUnder = at.lower ? Math.sqrt(at.lower.limit ** 2 + 2 * EASY_NOTCHES * notchMps2() * Math.max(toLowerM - train.v * EASE_GAP_S, 0)) : Infinity;
  const limitBinds = train.v + Math.max(coastGain, 0) * (EASE_GAP_S + REACT_S) > Math.min(run.speedCommand, thenUnder) - BRAKE_UNDER_MPS;
  const stopping = at.toStopM <= coachFromM(train.v) ? stoppingAction(run, limitBinds ? { ...at, limitBinds } : at, key) : null;
  // A limit and the stop both wanting the brake: the firmer ask, so the notch is not raised again a moment later.
  const firmer = (line) => (stopping?.asks > Math.max(line.asks ?? -train.handle, 0) ? stopping : line);
  const stopMps2 = train.v ** 2 / (2 * Math.max(at.toStopM, 1)); // the braking the stop takes, if it begins now
  const stopFirst = at.toStopM <= coachFromM(train.v) && stopMps2 > START_NOTCHES * notchMps2() * 0.8;
  if (at.lower && at.brakeNeeded > brakeAdvice() && !(stopFirst && stopMps2 > at.brakeNeeded * 0.8)) {
    // Never less than a notch still being answered: asking less a moment later is as much a change as asking more.
    const notch = Math.max(LIMIT_BRAKE, limitNotch(run, at), answers.pending?.n ?? 0);
    return firmer(slowDown('Brake now', notch, `The limit drops to ${at.lower.words}.`, at.lower.words, run, key));
  }
  if (train.v > run.speedCommand + OVER_MPS && !stopFirst) return firmer(slowDown('Slow down', OVER_BRAKE, `The limit is ${limit.value}.`, limit.value, run, key));
  // Before its braking point the stop coach only warns, and a limit may still want the brake (downhill into
  // Balboa Park it said "Prepare to brake" while the train ran 3 mph over).
  const stopWaits = stopping && stopping.asks === undefined && train.handle >= 0 && !answers.pending;
  if (stopping && !(stopWaits && limitBinds)) return stopping;
  const aim = at.lower ? Math.min(at.lower.limit, run.speedCommand) : run.speedCommand;
  const regains = train.v + coastGain * (EASE_GAP_S + REACT_S) > run.speedCommand - COAST_UNDER_MPS; // let go, back near the limit
  // Under already, it waits for no gap: held for 3 s, Brake 4 took a train from 18 mph down to a walk.
  const gapOver = answers.sinceAskedS >= EASE_GAP_S || train.v < aim - OVER_MPS;
  if (train.handle < 0 && train.v + train.handle * notchMps2() * EASE_OFF_S < aim - OVER_MPS && gapOver && !regains) {
    return { ...turn({ b: 'Release the brake' }, key('power'), 'to Coast.'), asks: 0 };
  }
  const why = keepUnder < run.speedCommand ? `The limit drops to ${at.lower.words}.` : `The limit is ${limit.value}.`;
  const forLower = keepUnder < run.speedCommand && train.v > at.lower.limit - BRAKE_UNDER_MPS;
  // With the stop near, the notch the stop itself takes from here: a lighter one, and the stop coach would raise it a
  // moment later (Brake 1 for the limit, then Brake 2 a second later into 24th St).
  const stopNear = at.toStopM <= coachFromM(train.v) + train.v * (EASE_GAP_S + REACT_S);
  const brakeTo = (notch) => {
    const n = Math.min(Math.max(notch, stopNear ? stopNotch(run, at) : 0), HANDLE_NOTCHES);
    return n > -train.handle ? { ...turn({ b: 'Brake' }, key('brake'), `to Brake ${n}. ${why}`), asks: n } : null;
  };
  // for a lower limit, the notch that meets it
  const lowerNotch = forLower ? Math.max(Math.ceil((train.v ** 2 - at.lower.limit ** 2) / (2 * Math.max(toLowerM, 1)) / notchMps2()), 1) : 0;
  // Coast just asked from power has its time too: Brake 1 a moment after it is a second change.
  const offJustNow = answers.last?.n === 0 && answers.last.from > 0 && answers.sinceAskedS < EASE_GAP_S;
  // Without it a newcomer who only follows the line holds Power 3 to 3 or 4 mph over before 'Slow down' comes.
  // Downhill, or with a lower limit near, straight to the brake: Coast and then Brake 1 a second later is two changes.
  if (train.handle > 0 && train.v + Math.max(train.a, 0) * REACT_S > keepUnder - COAST_UNDER_MPS) {
    const coastsOver = coastGain > GAINING_MPS2 && train.v + Math.max(train.a, 0) * REACT_S + coastGain * EASE_GAP_S > keepUnder - BRAKE_UNDER_MPS;
    return ((coastsOver || forLower) && !offJustNow ? brakeTo(Math.max(lowerNotch, 1)) : null) ?? { ...turn({ b: 'Power off' }, key('brake'), `to Coast. ${why}`), asks: 0 };
  }
  // Coasting downhill gains speed too: a touch of brake holds it under the limit, a notch more where that still gains
  // (MacArthur to 12th St). A notch asked has its time to bite before the next.
  const gaining = train.handle === 0 ? coastGain : train.a ?? 0;
  // A firmer notch asked and not yet answered stays asked: counted as a change, it put its own ask off for 3 s, and
  // a newcomer answering in 2.2 s came into 12th St 2.5 mph over.
  const firmerPending = (answers.pending?.n ?? 0) > -train.handle;
  const settled = train.handle === 0 ? !offJustNow : answers.sinceAskedS >= EASE_GAP_S || firmerPending;
  if (train.handle <= 0 && settled && (gaining > GAINING_MPS2 || forLower) && train.v + Math.max(gaining, 0) * REACT_S > keepUnder - BRAKE_UNDER_MPS) {
    // downhill, one more than the one on
    const asked = brakeTo(gaining > GAINING_MPS2 ? Math.max(1 - train.handle, lowerNotch) : lowerNotch);
    if (asked) return asked;
  }
  if (stopping) return stopping;
  // Power offered is taken and let off again by this driver's answers: what full power gains meanwhile counts too. At
  // 27 mph, 131 m before a 36 limit downhill, it offered power and a 2.2 s newcomer met the limit 5.9 mph over.
  const powerGain = Math.max(TRAIN.accelMax - (at.slowingMps2 ?? 0), 0) * 2 * answers.reactS;
  const lowerNear = at.lower && at.lower.s0 - train.s < LOWER_NEAR_M && train.v + powerGain > at.lower.limit - ROOM_MPS;
  const wanted = powerWanted(run, at, toLowerM, key);
  if (wanted) return wanted;
  // Nor from as far out as the brake is asked for: at 61 mph, 1 km before a drop from 70 to 36, the two took turns every second.
  const roomTo = keepUnder < run.speedCommand ? keepUnder - powerGain : run.speedCommand;
  if (train.v < roomTo - ROOM_MPS && train.handle <= 0 && !lowerNear && !brakingPointNear(run, at)) {
    // Uphill, coasting would stand short of the platform soon: a passing note was used up by then.
    const slowing = at.slowingMps2 ?? 0;
    const standsShort = slowing > 0 && train.v < slowing * STANDS_WITHIN_S && train.v ** 2 / (2 * slowing) < at.toStopM - COAST_SHORT_M;
    if (standsShort) return turn({ b: 'Power available' }, key('power'), 'Coasting stops short of the platform.');
    return passingInfo({ b: 'Power available' }, key('power'), `The limit is ${limit.value}.`);
  }
  // Coasting the last metres slowly, neither the limit nor the brake asks for anything yet. At the end of the track the limit
  // falls with every metre, and the line counted it down: 4, 3, 2. A limit that asks for something has returned above,
  // and one the train is a little over keeps its name, but for the end of the track, where the train stops by itself (run.js).
  const underLimit = train.v <= run.speedCommand || run.endInForce;
  if (at.toStopM > 0 && at.toStopM <= FAR_M && underLimit) return rollUp();
  return passingInfo({ b: `Limit ${limit.value} ${limit.unit}` }, `${at.stationName} is next.`);
}

/**
 * Well under the limit with room ahead, the notch of power to go to; null when there is no need or no room.
 * A driver who only followed the line crawled for minutes: the passing offer goes away once read, is not made with a
 * lower limit near, and ends at Power 1, which loses speed uphill.
 */
function powerWanted(run, at, toLowerM, key) {
  const { v, handle } = run.train;
  const roomM = Math.max(toLowerM - v * POWER_ROOM_S, 0); // what is left for the brake once power has been on
  const forLower = at.lower ? Math.sqrt(at.lower.limit ** 2 + 2 * EASY_NOTCHES * notchMps2() * roomM) : Infinity;
  const notch = Math.min(Math.max(Math.ceil((PULL_MPS2 + (at.slowingMps2 ?? 0)) / POWER_NOTCH_MPS2), 1), HANDLE_NOTCHES);
  if (v >= Math.min(run.speedCommand, forLower) * WELL_UNDER || handle < 0 || handle >= notch || brakingPointNear(run, at)) return null;
  const why = forLower < run.speedCommand ? `The limit drops to ${at.lower.words}.` : `The limit is ${speedIn(at.units, run.speedCommand).value}.`;
  return turn({ b: 'Power available' }, key('power'), `to Power ${notch}. ${why}`);
}

/** The lightest notch that stops the train on the mark from here, once the driver has answered. */
function stopNotch(run, at) {
  const { v, handle } = run.train;
  const slowingMps2 = at.slowingMps2 ?? 0;
  const then = afterReaction(v, at.toStopM + AIM_PAST_M, rateOf(Math.max(-handle, 0), slowingMps2), answersOf(run).reactS);
  return firstNeeded((n) => shortOn(then, n, slowingMps2), FINAL_NOTCH);
}

const SLOPE_SAMPLES = 8;
const AHEAD_MAX_M = 1500;

/**
 * What the slope and the air take off the speed by themselves, m/s² (below 0 downhill). Given the way to the
 * stop, the slope is the mean over that way, which the whole stop works against: the slope under the train
 * alone can be far from it on the way into a platform.
 */
export function slowingOf(track, train, aheadM = 0) {
  const toM = Number.isFinite(aheadM) ? Math.min(Math.max(aheadM, 0), AHEAD_MAX_M) : 0;
  let grade = 0;
  for (let i = 0; i < SLOPE_SAMPLES; i += 1) grade += track.grade(train.s + (toM * (i + 0.5)) / SLOPE_SAMPLES, TRAIN.lengthM);
  return resistanceAccel(train.v) + (G * grade) / SLOPE_SAMPLES;
}

/** How far out the stop is coached: further at speed, for 70 mph takes half a mile to stop from gently. */
const coachFromM = (v) => Math.max(STOP_COACH_M, v ** 2 / (2 * START_NOTCHES * notchMps2()) + v * REACT_S * 2);

/**
 * How long from the lever and the brake where they are until Brake n bites in full, counted as lost time: the lever's
 * travel (none with the lever set to jump) and half the rise of the brake at the jerk limit.
 */
function buildS(train, n) {
  const travel = Math.max(n + train.lever, 0); // notches still to go, from power if it is on
  const rise = Math.max(n / HANDLE_NOTCHES + train.effort, 0); // the effort still to come, from power if it is on
  return travel * (train.leverNotchS ?? 0) + (rise * TRAIN.brakeService) / (2 * TRAIN.jerk);
}

/**
 * The notch a lower limit ahead takes, asked for as the driver will find it once they answer, so that it need not
 * climb again a moment later. 0 with no lower limit to slow for.
 */
function limitNotch(run, at) {
  if (!at.lower || !(at.brakeNeeded > 0)) return 0;
  const { train } = run;
  const { v, s } = train;
  const answers = answersOf(run);
  const toLowerM = at.lower.s0 - s;
  const notchFor = (need) => Math.min(HANDLE_NOTCHES, Math.ceil(need / notchMps2() + LIMIT_SPARE_NOTCHES));
  // The HUD's need counts the braking from a reaction time on, and keeps growing until the brake goes on. A notch asked
  // for and being answered starts once that answer lands and the brake has built; a notch on, once it has built. If
  // that notch meets the limit, it is the one: counted from the HUD's start, the line asked for more a moment after its
  // first ask (Daly City southbound: Brake 3, then Brake 5 a second later). Not with power still on: from there
  // the first ask is a first guess, and the brake is a longer way off than the answer.
  const held = answers.pending?.n ?? Math.max(-train.handle, 0);
  const room = toLowerM - v * BRAKE_ADVICE_REACTION_S;
  if (held > 0 && room > 0 && train.handle <= 0) {
    const startS = (answers.pending ? answers.leftS : 0) + buildS(train, held);
    if (notchFor((at.brakeNeeded * room) / Math.max(toLowerM - v * startS, room)) <= held) return held;
  }
  const growth = Number.isFinite(toLowerM) && toLowerM > 0 ? toLowerM / Math.max(toLowerM - v * answers.reactS, toLowerM / 2) : 1;
  return notchFor(at.brakeNeeded * growth);
}

/** Slowing for a speed limit: the notch to go to and why, then to leave it there. */
function slowDown(what, notch, why, target, run, key) {
  if (run.train.handle > -notch) return { ...turn({ b: what }, key('brake'), `to Brake ${notch}. ${why}`), asks: notch };
  return info({ b: 'Keep braking' }, `to ${target}.`);
}

/**
 * How far the train still runs before it stands, with the brake it has on now. Infinity while the
 * brake does not slow it.
 * @param {object} train
 * @param {number} slowingMps2 what the track and the air take off the speed as well
 */
export function stopsInM(train, slowingMps2) {
  const rate = Math.max(-train.effort, 0) * TRAIN.brakeService + slowingMps2;
  return train.effort < 0 && rate > 0 ? train.v ** 2 / (2 * rate) : Infinity;
}

// The run in to the mark is planned as a driver brakes: a firm notch at the braking point, eased off
// as the train comes in, and the gentle final notch for the last metres. With the lever left alone the train stops at
// one place, so the line asks for less brake only once the lighter notch still leaves the train its share of room:
// a few metres short while there are notches still to ease, on the mark with the last. Each answer is planned for
// where the train will be once this driver has answered, and while they answer the line does not change its mind.

// How long this driver takes to answer the line, learnt from their own answers: the time from a notch being asked
// to the lever first moving for it.
const FIRST_GUESS_S = 1.4; // a newcomer reading a new line, before any answer
const LEARN = 1; // how much each answer moves the guess
const REACT_MIN_S = 0.5;
const REACT_MAX_S = 4; // slower than this and the driver was not answering the line
const STILL_ANSWERING_S = 0.2; // the least of an answer still to come, while the lever is on its way
const answerBook = new WeakMap();

/**
 * What the coach knows of this run's driver: how quickly they answer, and the notch it asked for while the lever
 * is still on its way there.
 */
function answersOf(run) {
  const { train, clock } = run;
  const book = answerBook.get(run) ?? { reactS: FIRST_GUESS_S, asked: null };
  answerBook.set(run, book);
  if (book.asked && !book.moved && train.handle !== book.asked.from) {
    const took = clock - book.asked.at;
    // A move away from the notch asked, or quicker than anyone reads, ends the answer before: no answer to this one.
    // Counted, one such press set the guess to 0.5 s for a driver taking 2.2 s, and a pull ran 3 m past.
    const away = Math.sign(train.handle - book.asked.from) !== Math.sign(-book.asked.n - book.asked.from);
    if (away) book.asked.from = train.handle;
    else {
      if (took >= REACT_MIN_S && took <= REACT_MAX_S) book.reactS = book.reactS + (took - book.reactS) * LEARN;
      book.moved = true;
    }
  }
  // Answered, it is over: power taken after Coast was answered brought "Release the brake" back.
  if (book.asked && train.handle === -book.asked.n) book.answered = true;
  const waiting = book.asked && !book.answered && train.handle !== -book.asked.n && clock - book.asked.at < REACT_MAX_S;
  return {
    reactS: book.reactS,
    pending: waiting ? book.asked : null,
    /** The last notch asked while it is still to be answered, however long the answer takes. */
    open: book.asked && !book.answered && train.handle !== -book.asked.n ? book.asked : null,
    /** The answer still to come: all of it, or what is left of it while the driver is answering. */
    leftS: waiting ? Math.max(book.reactS - (clock - book.asked.at), STILL_ANSWERING_S) : book.reactS,
    sinceAskedS: book.asked ? clock - book.asked.at : Infinity,
    /** The last notch asked, with the handle it was asked from. */
    last: book.asked,
    ask: (n, action) => ({ ...action, asks: n }),
    /** Notes a line shown that asks for a notch: the answer to it is timed from now. */
    asked(action) {
      // The same notch asked again after the last ask was answered is a new ask: timed from the old one, Power off
      // flipped to Brake 1 half a second later into Embarcadero.
      if (book.asked?.n !== action.asks || book.answered) Object.assign(book, { asked: { n: action.asks, at: clock, from: train.handle, action }, moved: false, answered: false });
    },
  };
}

const FINAL_NOTCH = 1;
// How far short of the mark each notch leaves the train while it is on: the room that easing to it uses up.
// 1 m on Brake 2 eases to Brake 1 at about 1 m/s, 2 mph.
const SHORT_OF_M = [0, 0, 1, 4, 12, 30];
const ENTRY_SPARE_S = 1.2; // the first notch is asked this much early, for a driver slower than the last answers
// Coming in slowly, Brake 1 is the first notch and the last: no lighter one is left to ease to, so it is asked to stop
// only this far short of the aim. With the time spare above (5 m at 10 mph) the line took it back 3 s later.
const FINAL_SPARE_M = 0.8;
const AIM_PAST_M = 0.3; // the plan aims this far past the mark: a slow answer stops short, inside the tolerance
const PREPARE_S = 6; // "Prepare to brake" shows this long before the braking point
const EASE_GAP_S = 3; // the least time between two asked notches when the brake comes off
const FINAL_TRIM_M = 1.5; // short by more than this on the last notch, the brake comes off for a while
const OVER_M = STOP.toleranceM - AIM_PAST_M - 0.15; // further past than this with the lever left alone, more brake

const rateOf = (notches, slowingMps2) => notches * notchMps2() + slowingMps2;

/** Speed and the way left once the player has answered, the train slowing at this rate until then. */
function afterReaction(v, toM, rate, reactS) {
  if (rate > 0 && v <= rate * reactS) return { v: 0, toM: toM - v ** 2 / (2 * rate) };
  const thenV = v - rate * reactS;
  return { v: thenV, toM: toM - ((v + thenV) / 2) * reactS };
}

/** How far short of the mark the train stops on this notch from there: below 0 past it. */
function shortOn(then, notches, slowingMps2) {
  const rate = rateOf(notches, slowingMps2);
  return rate > 0 ? then.toM - then.v ** 2 / (2 * rate) : -Infinity;
}

/** The notch the braking starts with: firmer from speed. */
const firstNotch = (v) => (v > 9 ? 3 : v > 5 ? 2 : FINAL_NOTCH);

const POWER_ROOM_S = 15; // power is offered only this long before the braking point for the stop, or longer

/** Whether the braking point for the stop is too near for power: a slow answer to Power off would run past it. */
function brakingPointNear(run, at) {
  const { v, handle } = run.train;
  const slowingMps2 = at.slowingMps2 ?? 0;
  const then = afterReaction(v, at.toStopM + AIM_PAST_M, rateOf(Math.max(-handle, 0), slowingMps2), answersOf(run).reactS);
  const first = firstNotch(v);
  return shortOn(then, first, slowingMps2) - SHORT_OF_M[first] - v * ENTRY_SPARE_S < v * POWER_ROOM_S;
}

/**
 * The run in to the stopping mark. The line names the notch to go to, which the player can read off under the bar.
 * Null while the braking point is still far off, for the speed lines to say what to do meanwhile.
 */
function stoppingAction(run, at, key) {
  const { train } = run;
  const { v, handle } = train;
  const { toStopM } = at;
  if (Math.abs(toStopM) <= STOP.toleranceM && v < MOVING_MPS && handle <= 0) {
    return handle < 0 ? info({ b: 'Hold the brake' }, 'You are on the mark.') : turn({ b: 'Brake' }, key('brake'), 'You are on the mark.');
  }
  const rolling = creepingAction(train, at, key, answersOf(run).reactS);
  if (rolling) return rolling;
  const answers = answersOf(run);
  const { pending } = answers;
  const decided = stopPlan(run, at, answers, key);
  // While the driver answers, what was asked stays asked, unless the plan now wants another notch.
  if (!pending || (decided?.asks !== undefined && decided.asks !== pending.n)) return decided;
  return pending.action;
}

/** The line the stop wants now, the notch it asks for in `asks`. */
function stopPlan(run, at, answers, key) {
  const { train } = run;
  const { v, handle } = train;
  const { toStopM, slowingMps2 = 0 } = at;
  const notches = answers.pending ? answers.pending.n : Math.max(-handle, 0);
  const then = afterReaction(v, toStopM + AIM_PAST_M, rateOf(Math.max(-handle, 0), slowingMps2), answers.leftS);
  const short = (n) => shortOn(then, n, slowingMps2);
  const brakeTo = (n) => answers.ask(n, turn({ b: 'Brake' }, key('brake'), `to Brake ${n}.`));
  const first = firstNotch(v);
  const spare = first === FINAL_NOTCH ? FINAL_SPARE_M : SHORT_OF_M[first] + v * ENTRY_SPARE_S;
  if (notches === 0) {
    // A lower limit on the way in that takes more: its notch, or "Brake now" would raise it a moment later.
    const forLimit = at.lower && at.lower.s0 - train.s < toStopM && at.brakeNeeded > brakeAdvice() * 0.7 ? limitNotch(run, at) : 0;
    if (short(first) <= spare) return brakeTo(Math.max(firstNeeded(short, first), forLimit));
    const secondsLeft = (short(first) - spare) / Math.max(v, MOVING_MPS);
    // With power on, the warning comes earlier: the lever has two answers to make before the brake goes on.
    if (secondsLeft > PREPARE_S + (handle > 0 ? 2 * answers.reactS : 0) || v < MOVING_MPS) return null;
    if (handle > 0) return answers.ask(0, turn({ b: 'Power off' }, key('brake'), 'to Coast. Platform ahead.')); // asks Coast, as the limit's Power off
    return info({ b: 'Prepare to brake' }, 'Platform ahead.');
  }
  // Past the mark with this notch: the lightest one that brings it in. Not while that one would stop so far short that
  // the line would take it back a few seconds later (as farShort below): this notch holds until then.
  // Just eased to this notch, the line takes it back only to keep the train within the mark's reach.
  const justEased = answers.last?.n === notches && answers.last.from < -notches && answers.sinceAskedS < EASE_GAP_S;
  if (short(notches) < (justEased ? AIM_PAST_M - STOP.toleranceM : -OVER_M) && notches < HANDLE_NOTCHES && then.v > 0) {
    const more = firstNeeded(short, notches + 1);
    if (short(more) <= SHORT_OF_M[more] + v * (ENTRY_SPARE_S + EASE_GAP_S)) return brakeTo(more);
    return info({ b: 'Hold the brake' }, 'More brake soon.');
  }
  // A lower limit before the stop still has to be met: letting go now would only bring "Brake now" back, or Brake 1 for
  // the same limit when the train is close over it (Montgomery St). So the brake stays on until it is under.
  const overLower = at.lower && (at.brakeNeeded > 0 || v > at.lower.limit - BRAKE_UNDER_MPS);
  const limitFirst = overLower && at.lower.s0 - train.s < toStopM;
  if (limitFirst && toStopM > FAR_M) return info({ b: 'Keep braking' }, `to ${at.lower.words}.`);
  // Less brake waits until the last notch asked for has been on a while: the line steps the brake down slowly.
  // So far short that even the first notch could wait a while: off, and the braking starts again from there. Not while
  // a limit binds: coasting would bring the brake back a moment later (into Balboa Park).
  const farShort = short(first) > spare + v * EASE_GAP_S;
  // On the last notch and still well short, while coasting would run on past: off for a while, then on again. Not once
  // the train will stand before the driver can answer.
  const lastShort = notches === FINAL_NOTCH && short(FINAL_NOTCH) > FINAL_TRIM_M && short(0) < 0 && then.v > 0;
  const release = (farShort || lastShort) && !at.limitBinds && v >= MOVING_MPS;
  // On the last notch the line says where the train will stand, and short of the mark what comes next: past
  // the mark's reach, the branch above asks for more.
  const onMark = short(notches) - AIM_PAST_M <= STOP.toleranceM;
  const stillMoving = v - rateOf(notches, slowingMps2) * Math.max(EASE_GAP_S - answers.sinceAskedS, 0) >= MOVING_MPS; // when the brake may come off
  const next = onMark ? 'You will stop on the mark.' : (release && stillMoving) || toStopM > FAR_M ? 'Less brake soon.' : 'Then pull forward to the mark.';
  const hold = info({ b: 'Hold the brake' }, notches > FINAL_NOTCH ? 'Good braking rate.' : next);
  if (answers.sinceAskedS < EASE_GAP_S) return hold;
  if (release) return answers.ask(0, turn({ b: 'Release the brake' }, key('power'), 'to Coast. Platform ahead.'));
  // Short: the lightest notch that still leaves the train its share of room, the last onto the mark.
  let fewer = FINAL_NOTCH;
  while (fewer < notches && short(fewer) < SHORT_OF_M[fewer]) fewer += 1;
  if (fewer < notches) return answers.ask(fewer, turn({ b: 'Ease off the brake' }, key('power'), `to Brake ${fewer}.`));
  return hold;
}

/** The lightest notch from this one up that does not run past the mark. */
function firstNeeded(short, from) {
  let n = from;
  while (n < HANDLE_NOTCHES && short(n) < 0) n += 1;
  return n;
}

/** Short of the mark with the train standing, or with power on: how to roll up to it. Null when it is for the brake. */
function creepingAction({ v, handle }, { toStopM, units, slowingMps2 = 0 }, key, reactS) {
  // The last steps are one move from a stand, power and straight back, where pulling forward leaves this driver no
  // room to answer the brake. Further off it pulls forward, and under power the room alone says when to brake.
  if (toStopM > 0 && v < STANDING_MPS && toStopM < pullRoomM(0, reactS, slowingMps2) + AIM_PAST_M) {
    return turn({ b: 'Nudge forward' }, key('power'), 'to Power 1, then', key('brake'), 'to Brake 1.');
  }
  const creep = Math.min(CREEP_MPS, Math.sqrt(2 * CREEP_MPS2 * Math.max(toStopM, 0))); // slow enough to stop from easily
  if (handle > 0 && v < CREEP_MPS) {
    // Uphill, coasting from here would stand short of the mark: power stays on, and the stop says when it comes off.
    const coastsM = slowingMps2 > 0 ? v ** 2 / (2 * slowingMps2) : Infinity;
    // Far enough for the brake: straight to Brake 1, one answer, not Power off and then the brake.
    if (pullRoomM(v, reactS, slowingMps2) >= toStopM + AIM_PAST_M) return turn({ b: 'Brake' }, key('brake'), 'to Brake 1.');
    if (v < creep * 0.8 || coastsM < toStopM - COAST_SHORT_M) return rollUp();
    return turn({ b: 'Power off' }, key('brake'), 'to Coast.');
  }
  if (toStopM > STOP.toleranceM && (v < STANDING_MPS || (handle === 0 && v < creep * 0.4))) return pullForward(toStopM, units, key);
  return null;
}

const POWER_NOTCH_MPS2 = TRAIN.accelMax / HANDLE_NOTCHES;
// From the key to Brake 1 biting: the lever back two notches through Coast, and the brake building at its jerk limit.
// Left out, pulls from 1.2 m ran up to 1 m past the mark's reach.
const BRAKE_BITES_S = 0.5;

/** How far the train runs from here on Power 1 while the driver answers Brake 1 asked now, until it bites, and on to its stop. */
function pullRoomM(v, reactS, slowingMps2) {
  const top = v + (POWER_NOTCH_MPS2 - slowingMps2) * reactS;
  return ((v + top) / 2) * reactS + top * BRAKE_BITES_S + top ** 2 / (2 * rateOf(FINAL_NOTCH, slowingMps2));
}

const rollUp = () => info({ b: 'Roll up to the mark' }, 'Prepare to brake.');
const pullForward = (toStopM, units, key) =>
  turn({ b: 'Pull forward' }, key('power'), `to Power ${toStopM > FAR_M ? 2 : 1}. The mark is ${stopDistanceIn(units, toStopM)} ahead.`);

const NEW_REQUEST_S = 0.4; // longer, and slow readers run past the mark; shorter, and the line flickers

/**
 * Keeps the line from flickering at a driver who needs no telling. A new request, or one for the
 * opposite key, shows once it has been wanted for a moment. That a thing is done shows at once, so
 * nobody presses a key once too often.
 * @returns {(action: object, dt: number) => object} the line to show now, from what nextAction says
 */
export function createSteadyLine() {
  let shown = null;
  let waited = 0;
  const keyOf = (action) => action.parts.map((part) => part.control ?? part.key).find(Boolean);
  return (action, dt) => {
    const asksAnew = shown && action.tone === 'do' && (shown.tone === 'info' || (shown.tone === 'do' && keyOf(action) !== keyOf(shown)));
    waited = asksAnew ? waited + dt : 0;
    if (asksAnew && waited < NEW_REQUEST_S) return shown;
    waited = 0;
    shown = action;
    return shown;
  };
}

const PASSING_S = 8; // long enough to read two short sentences twice

/**
 * Takes a passing note off the line once it has been up for PASSING_S, until the next change of mode: it lay
 * over the window for the whole way to the next station. What the player must do, and how the brake and
 * the doors are doing, stays.
 * @returns {(action: object, run: object, dt: number) => object | null} the action, or null for an empty line
 */
export function createPassingNotes() {
  let mode = '';
  const upS = new Map(); // by the note's name, so the next station's name does not bring it back
  return (action, run, dt) => {
    if (mode !== run.operation) upS.clear();
    mode = run.operation;
    if (!action.passing) return action;
    const name = action.parts[0].b;
    const seconds = (upS.get(name) ?? 0) + dt;
    upS.set(name, seconds);
    return seconds > PASSING_S ? null : action;
  };
}

// The run's messages the action line already covers.
const COVERED = [
  /^Stopped on the mark at .*Open the doors\.$/,
  /^Emergency brake\. .*$/, // the alarm says it (alarmAction)
  /^The doors are closing\.$/,
  /^Doors closed\. .*$/,
  /^The doors have closed\. .*$/,
  /^Changing ends at .*$/,
];

/** A message from the run, or '' when the action line already says it. */
export const newsMessage = (message) => (COVERED.some((pattern) => pattern.test(message)) ? '' : message);

/** A line's parts as DOM nodes: bold words, key caps and plain text. An empty cap is left out. */
export function lineNodes(parts) {
  return parts.filter((part) => part.key !== '').map((part) => {
    if (typeof part === 'string') return Object.assign(document.createElement('span'), { textContent: part });
    if (part.row) return Object.assign(document.createElement('span'), { className: 'new-row' });
    if (part.key) return Object.assign(document.createElement('kbd'), { textContent: part.key });
    return Object.assign(document.createElement('b'), { textContent: part.b });
  });
}
