// Checks for the action line (ui/coach.js): it always says what to do next, and the run's own
// messages show unless the line already covers them. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { OPERATIONS } from '../src/operation.js';
import { createPassingNotes, createSteadyLine, info, keyCap, newsMessage, nextAction, turn } from '../src/ui/coach.js';
import { BINDINGS } from '../src/ui/input.js';

const MPH = 0.44704;
const words = ({ parts }) => parts.filter((part) => part.key !== '').map((part) => (typeof part === 'string' ? part : (part.b ?? `[${part.key}]`))).join(' ');
const run = (more = {}) => ({
  operation: 'manual', mode: 'manual', phase: 'running', doors: 'closed', phaseTime: 0, speedCommand: 50 * MPH, ato: { state: 'Coasting' }, clock: 0,
  ...more,
  train: { v: 0, a: 0, handle: 0, s: 0, ...more.train },
});
const at = (more) => ({ units: 'imperial', touch: false, toStopM: 1000, stationName: 'Powell St', lower: null, brakeNeeded: 0, ...more });

test('on the test version for phones the doors hints name its one Doors button; elsewhere they stay as they were', () => {
  assert.equal(keyCap('close', true, false, true).key, 'Doors');
  assert.equal(keyCap('open', true, false, true).key, 'Doors');
  assert.equal(keyCap('nextView', true, false, true).key, 'View');
  assert.equal(keyCap('close', true, false).key, 'Close');
  assert.equal(keyCap('close', false, false, true).key, 'X', 'a keyboard keeps its key');
});

test('the doors come first, with the key or the touch button', () => {
  const onMark = nextAction(run({ operation: 'semi', atMark: true, canOpenDoors: true }), at());
  assert.equal(onMark.tone, 'do');
  assert.equal(words(onMark), 'Open the doors [O] You are on the mark.');
  const boarded = nextAction(run({ operation: 'semi', phase: 'dwell', doors: 'open', canCloseDoors: true }), at({ touch: true }));
  assert.equal(words(boarded), 'Close the doors [Close] The dwell is over.');
});

test('past the last platform nobody is told to leave the train', () => {
  assert.match(words(nextAction(run({ phase: 'finished', results: [{ status: 'ok' }] }), at())), /All passengers leave/);
  const missed = nextAction(run({ phase: 'finished', results: [{ status: 'ran_through' }] }), at());
  assert.equal(words(missed), 'End of the trip The doors stay closed.');
});

test('while people board there is nothing to press', () => {
  const action = nextAction(run({ phase: 'dwell', doors: 'open', canCloseDoors: true, phaseTime: 20 }), at());
  assert.equal(action.tone, 'info');
  assert.match(words(action), /^Station dwell /);
});

test('the line says that passengers are boarding only while somebody gets on or off', () => {
  const dwell = run({ phase: 'dwell', doors: 'open', canCloseDoors: true, phaseTime: 20 });
  assert.equal(words(nextAction(dwell, at({ boarding: true }))), 'Station dwell Passengers are boarding. Close the doors when it is over.');
  assert.equal(words(nextAction(dwell, at({ boarding: false }))), 'Station dwell The doors are open. Close them when it is over.');
});

test('semi-automatic and automatic operation say that nothing needs pressing', () => {
  const assisted = run({ operation: 'semi', mode: 'auto', train: { v: 20 } });
  assert.equal(nextAction(assisted, at()).tone, 'info');
  assert.equal(words(nextAction(assisted, at())), 'Semi-automatic operation Powell St is next.');
  assert.match(words(nextAction({ ...assisted, ato: { state: 'Station stop' } }, at({ toStopM: 100 }))), /^Station stop at Powell St/);
  assert.equal(words(nextAction({ ...assisted, operation: 'auto' }, at())), 'Automatic operation Powell St is next.');
});

test('a manual driver is told to go, to brake for a lower limit, and what the limit is', () => {
  const lower = { words: '36', limit: 36 * MPH, s0: 500 };
  assert.equal(words(nextAction(run(), at())), 'Power away [W] Powell St is next.');
  // 1 m/s² is nearly 4 notches now, and more by the time a newcomer has answered.
  assert.equal(words(nextAction(run({ train: { v: 50 * MPH } }), at({ lower, brakeNeeded: 1 }))), 'Brake now [S] to Brake 5. The limit drops to 36.');
  assert.equal(words(nextAction(run({ train: { v: 50 * MPH, handle: -5 } }), at({ lower, brakeNeeded: 1 }))), 'Keep braking to 36.');
  assert.equal(words(nextAction(run({ train: { v: 56 * MPH } }), at())), 'Slow down [S] to Brake 2. The limit is 50.');
  assert.equal(words(nextAction(run({ train: { v: 48 * MPH } }), at())), 'Limit 50 mph Powell St is next.');
});

test('under power near the limit the line asks for Coast in time to stay under it', () => {
  const powered = (mph, a = 0.6) => words(nextAction(run({ train: { v: mph * MPH, handle: 3, a } }), at()));
  assert.equal(powered(40), 'Limit 50 mph Powell St is next.');
  assert.equal(powered(46), 'Power off [S] to Coast. The limit is 50.');
  assert.equal(powered(48, 0), 'Power off [S] to Coast. The limit is 50.');
});

test('coasting downhill near the limit the line asks for Brake 1, and keeps it while letting go would gain speed again', () => {
  const coasting = (mph, a) => words(nextAction(run({ train: { v: mph * MPH, handle: 0, a } }), at()));
  assert.equal(coasting(48, 0), 'Limit 50 mph Powell St is next.'); // level: coasting holds the speed
  assert.equal(coasting(48, 0.25), 'Brake [S] to Brake 1. The limit is 50.');
  const onBrake1 = (mph, a) => words(nextAction(run({ train: { v: mph * MPH, handle: -1, effort: -0.2, a } }), at()));
  assert.equal(onBrake1(46, 0), 'Limit 50 mph Powell St is next.'); // downhill, Brake 1 just holding 46
  assert.match(onBrake1(40, -0.27), /^Release the brake/); // level again
  // steeper: Brake 1 still gains speed near the limit, so one notch more, once the last ask has had its time
  const gaining = (sinceS) => words(nextAction(run({ clock: sinceS, train: { v: 49 * MPH, handle: -1, effort: -0.2, a: 0.15 } }), at()));
  assert.equal(gaining(10), 'Brake [S] to Brake 2. The limit is 50.');
});

test('coming up to a lower limit the line asks for Coast or a light brake, in time to meet it, in one change', () => {
  // Ashby northbound: 70 mph, then 50. Brake now comes only past 50 + OVER_MPS, too late from 52 mph under power.
  const lower = (m) => ({ lower: { words: '50', limit: 50 * MPH, s0: m } });
  const at70 = (train, m) => words(nextAction(run({ speedCommand: 70 * MPH, train }), at(lower(m))));
  assert.equal(at70({ v: 52 * MPH, handle: 3, a: 0.4 }, 2000), 'Limit 70 mph Powell St is next.');
  // Over 50 already: straight to the brake. Coast, then Brake 1 a second later, is two changes.
  assert.equal(at70({ v: 52 * MPH, handle: 3, a: 0.4 }, 150), 'Brake [S] to Brake 1. The limit drops to 50.');
  assert.equal(at70({ v: 48 * MPH, handle: 3, a: 0.4 }, 60), 'Power off [S] to Coast. The limit drops to 50.'); // under it, power would take it over
  assert.equal(at70({ v: 51 * MPH, handle: 0, a: 0 }, 120), 'Brake [S] to Brake 1. The limit drops to 50.');
  assert.equal(at70({ v: 51 * MPH, handle: -1, a: -0.2 }, 120), 'Limit 70 mph Powell St is next.'); // Brake 1 meets it
  assert.equal(at70({ v: 48 * MPH, handle: 0, a: 0 }, 120), 'Limit 70 mph Powell St is next.'); // under it: nothing to do
});

test('downhill with a lower limit just ahead, the stop coach keeps the brake on that the limit needs', () => {
  // Into Balboa Park: 37 mph on Brake 2, 36 mph 150 m on. Let go there, it asked Brake 2 again 1.4 s later.
  const onBrake2 = (s0) => words(nextAction(run({ train: { v: 16.7, a: -0.35, effort: -0.4, handle: -2 } }),
    at({ toStopM: 499, slowingMps2: -0.19, lower: { words: '36', limit: 36 * MPH, s0 } })));
  assert.equal(onBrake2(150), 'Keep braking to 36.');
  assert.equal(onBrake2(400), 'Keep braking to 36.'); // still over it: let go here, it asked for Brake 1 again a few seconds later
});

test('the run in to the mark names the notch to go to, and holds still', () => {
  const v = 10; // from here a stop in 92 m takes about 2 of the 5 notches
  const driving = (handle, toStopM, speed = v) => words(nextAction(run({ train: { v: speed, handle } }), at({ toStopM })));
  assert.equal(driving(0, 130), 'Prepare to brake Platform ahead.');
  assert.equal(driving(0, 88), 'Brake [S] to Brake 3.'); // a firm first notch, eased off as the train comes in
  assert.equal(driving(-2, 92), 'Brake [S] to Brake 3.'); // Brake 2 would end 1.3 m past the mark
  assert.equal(driving(-2, 95), 'Hold the brake Good braking rate.');
  assert.equal(driving(-1, 50), 'Brake [S] to Brake 5.');
  assert.equal(driving(-4, 92), 'Ease off the brake [W] to Brake 2.');
  assert.equal(driving(2, 92), 'Power off [S] to Coast. Platform ahead.');
  assert.equal(driving(-1, 0.5, 0), 'Hold the brake You are on the mark.');
});

test('braking too lightly far out, the line holds the notch until the next one is due, so it never takes it back', () => {
  // 41 mph on Brake 2, downhill: Brake 2 runs past the mark, Brake 3 asked now would stop 97 m short and come off again.
  const onBrake2 = (toStopM) => words(nextAction(run({ train: { v: 18.2, handle: -2 } }), at({ toStopM, slowingMps2: -0.15 })));
  assert.equal(onBrake2(360), 'Hold the brake More brake soon.');
  assert.equal(onBrake2(300), 'Brake [S] to Brake 3.');
});

test('just after easing to Brake 1, the line keeps it while the train still stops within reach of the mark', () => {
  // Into SFO, as the newcomer drove it: eased to Brake 1 at 8 mph and 18 m out, it asked Brake 2 again 1.6 s later.
  const sfo = run({ speedCommand: 18 * MPH });
  const at1948 = (toStopM) => at({ toStopM, slowingMps2: 0.023 });
  Object.assign(sfo.train, { v: 8 * MPH, handle: -2 });
  assert.equal(words(nextAction(sfo, at1948(17.89))), 'Ease off the brake [W] to Brake 1.');
  Object.assign(sfo, { clock: 1.6 });
  Object.assign(sfo.train, { v: 6.3 * MPH, handle: -1 });
  assert.equal(words(nextAction(sfo, at1948(12.82))), 'Hold the brake You will stop on the mark.');
});

test('on the last notch, short of the mark, the line says what comes next', () => {
  // It said 'You will stop on the mark' at 1.8 mph and 4.9 m out on Brake 1, and the train stood 3.8 m short.
  const sfo = run({ speedCommand: 18 * MPH });
  const at1948 = (toStopM) => at({ toStopM, slowingMps2: 0.023 });
  Object.assign(sfo.train, { v: 3.3 * MPH, handle: -2 });
  assert.equal(words(nextAction(sfo, at1948(6.39))), 'Ease off the brake [W] to Brake 1.');
  Object.assign(sfo, { clock: 1.4 });
  Object.assign(sfo.train, { v: 1.8 * MPH, handle: -1 });
  assert.equal(words(nextAction(sfo, at1948(4.87))), 'Hold the brake Then pull forward to the mark.');
  // Into San Bruno, far out and braking for a limit: it read 'You will stop short of the mark' until the brake came off.
  const far = run({ speedCommand: 36 * MPH });
  Object.assign(far.train, { v: 37.6 * MPH, handle: -2 });
  assert.equal(words(nextAction(far, at({ toStopM: 445, slowingMps2: 0.1 }))), 'Ease off the brake [W] to Brake 1.');
  Object.assign(far, { clock: 0.5 });
  Object.assign(far.train, { v: 37.2 * MPH, handle: -1 });
  assert.equal(words(nextAction(far, at({ toStopM: 439, slowingMps2: 0.1 }))), 'Hold the brake Less brake soon.');
});

test('rolling up to the mark uphill, the power stays on while coasting would stop short of it', () => {
  const rolling = (slowingMps2) => words(nextAction(run({ train: { v: 4.2, handle: 2 } }), at({ toStopM: 255, slowingMps2 })));
  assert.equal(rolling(0.22), 'Roll up to the mark Prepare to brake.'); // coasting would stand 40 m on
  assert.equal(rolling(0), 'Power off [S] to Coast.');
});

test('a train standing short of the mark is brought up to it', () => {
  const standing = (handle, toStopM) => words(nextAction(run({ train: { handle } }), at({ toStopM })));
  assert.equal(standing(0, 12), 'Pull forward [W] to Power 1. The mark is 39 ft ahead.');
  assert.equal(standing(-1, 3), 'Pull forward [W] to Power 1. The mark is 9.8 ft ahead.');
  assert.equal(standing(-1, 1), 'Nudge forward [W] to Power 1, then [S] to Brake 1.');
});

test('pulling forward to the mark, the line asks Brake 1 once the train has room for the answer', () => {
  // 3 m short, nudges of 7 cm each took up to 76 lines; Power off and then the brake took two answers and ran past.
  const pulling = (v, toStopM) => words(nextAction(run({ train: { v, handle: 1 } }), at({ toStopM })));
  assert.equal(pulling(0.3, 3), 'Roll up to the mark Prepare to brake.');
  assert.equal(pulling(0.6, 2), 'Brake [S] to Brake 1.');
});

test('a press that runs on past the notch asked is not the answer to it', () => {
  // Easing off was asked while the driver still pressed toward Brake 3: that press, 0.1 s later, was taken for an
  // answer, the driver was then thought to answer in 0.5 s, not 2.2 s, and the next pull ran 3 m past the mark.
  const sfo = run({ speedCommand: 18 * MPH });
  const lineAt = (clock, v, handle, toStopM) => {
    Object.assign(sfo, { clock });
    Object.assign(sfo.train, { v, handle });
    return words(nextAction(sfo, at({ toStopM, slowingMps2: 0 })));
  };
  assert.equal(lineAt(0, 6, 0, 40), 'Brake [S] to Brake 3.');
  lineAt(2.2, 6, -1, 38);
  lineAt(2.6, 5.5, -2, 36);
  assert.equal(lineAt(3, 5, -3, 34), 'Ease off the brake [W] to Brake 1.');
  assert.equal(lineAt(3.3, 4.6, -4, 33), 'Ease off the brake [W] to Brake 1.');
});

test('a driver who has slowed enough is told to release the brake', () => {
  assert.match(words(nextAction(run({ train: { v: 5, handle: -5 } }), at())), /^Release the brake/);
});

test('an alarm says how to get out of it', () => {
  const fast = nextAction(run({ overspeed: true, train: { v: 60 * MPH } }), at());
  assert.equal(fast.tone, 'alarm');
  assert.equal(words(fast), 'Slow down now [S] to Brake 3. The limit is 50.'); // Brake 3 holds off the penalty
  const braking = (handle, more) => nextAction(run({ overspeed: true, train: { v: 60 * MPH, handle } }), at(more));
  assert.equal(words(braking(-2)), 'Slow down now [S] to Brake 3. The limit is 50.');
  assert.equal(words(braking(-3)), 'Keep braking to 50 mph.'); // the handle is there: nothing more to press
  assert.equal(braking(-5).tone, 'alarm');
  assert.equal(words(braking(0, { units: 'metric' })), 'Slow down now [S] to Brake 3. The limit is 80.');
  assert.equal(words(braking(-3, { units: 'metric' })), 'Keep braking to 80 km/h.');
  assert.match(words(nextAction(run({ train: { v: 9, penalty: true, handle: 3 } }), at())), /\[S\]/);
  assert.match(words(nextAction(run({ train: { v: 9, emergency: true } }), at())), /^Emergency brake/);
});

test('an alarm with power on says when it lets go, not only to coast', () => {
  // At 60 mph, coasting does not release the emergency brake: only stopping does.
  assert.equal(words(nextAction(run({ train: { v: 27, emergency: true, handle: 4 } }), at())), 'Emergency brake [S] Handle to Coast. It releases once the train has stopped.');
  assert.equal(words(nextAction(run({ train: { v: 27, penalty: true, handle: 4 } }), at())), 'Penalty brake [S] Handle to Coast. It releases at the speed limit.');
});

test('there is always a next action', () => {
  for (const operation of OPERATIONS) {
    for (const phase of ['doors_closing', 'running', 'dwell', 'finished']) {
      for (const doors of ['closed', 'opening', 'open', 'closing']) {
        for (const v of [0, 5, 20]) {
          const text = words(nextAction(run({ operation, mode: operation === 'manual' ? 'manual' : 'auto', phase, doors, train: { v } }), at()));
          assert.ok(text.length > 5);
        }
      }
    }
  }
});

test('a message the action line already covers is left out, and the rest are kept', () => {
  assert.equal(newsMessage('Stopped on the mark at Ashby. Open the doors.'), '');
  assert.equal(newsMessage('The doors are closing.'), '');
  assert.equal(newsMessage('Changing ends at SFO Airport.'), ''); // the action line says it
  assert.equal(newsMessage('Emergency brake. It resets once the train has stopped with the handle at coast or brake.'), '');
  assert.equal(newsMessage('Overshot Ashby by 2.5 m. Doors stay closed.'), 'Overshot Ashby by 2.5 m. Doors stay closed.');
});

test('once the doors are shut the action line and the doors panel say the same', () => {
  const run = { operation: 'semi', mode: 'auto', phase: 'doors_closing', doors: 'closed', train: { v: 0, handle: 0 } };
  assert.deepEqual(nextAction(run, { touch: false }).parts, [{ b: 'Doors closed' }, 'The train is about to leave.']);
});

test('at the first station the line asks to close the doors first, and in automatic for nothing', () => {
  const first = { operation: 'semi', mode: 'auto', phase: 'dwell', held: true, doors: 'open', canCloseDoors: true, train: { v: 0, handle: 0 } };
  assert.equal(words(nextAction(first, at())), 'Close the doors [X] Then the train leaves for Powell St.');
  assert.equal(words(nextAction({ ...first, operation: 'manual' }, at())), 'Close the doors [X] Then take power.');
  assert.equal(nextAction({ ...first, operation: 'auto' }, at()).tone, 'info');
});

test('with a gamepad the lines name its buttons, the same ones Controls lists', () => {
  assert.equal(words(nextAction(run(), at({ pad: true }))), 'Power away [RT] Powell St is next.');
  const actions = { power: 'powerUp', brake: 'brakeUp', open: 'openDoors', close: 'closeDoors' };
  for (const [control, action] of Object.entries(actions)) {
    const { padNames, keyNames } = BINDINGS.find((binding) => binding.action === action);
    assert.equal(keyCap(control, false, true).key, padNames[0]);
    assert.ok(keyNames.includes(keyCap(control, false).key), control);
  }
});

test('a note about who drives goes after a few seconds and comes back with the next mode, and what the player must do stays', () => {
  const passing = createPassingNotes();
  const stays = (run, more) => {
    const action = nextAction(run, at(more));
    for (let t = 0; t < 7; t += 0.5) assert.equal(passing(action, run, 0.5), action, words(action));
    for (let t = 0; t < 2; t += 0.5) passing(action, run, 0.5);
    return passing(action, run, 0.5) !== null;
  };
  const semi = run({ operation: 'semi', mode: 'auto', train: { v: 20 } });
  assert.equal(stays(semi), false);
  assert.equal(passing(nextAction(semi, at({ stationName: 'Ashby' })), semi, 0.5), null, 'nor for the next station');
  assert.equal(stays(run({ operation: 'auto', mode: 'auto', train: { v: 20 } })), false);
  assert.equal(stays(run({ train: { v: 48 * MPH } })), false, 'the limit, which is under the speed too');
  assert.equal(stays(run({ train: { v: 17 } })), false, 'Power available');
  assert.equal(stays(run()), true, 'Power away');
  assert.equal(stays(run({ train: { v: 56 * MPH } })), true, 'Slow down');
  assert.equal(stays(run({ train: { v: 10, handle: -2 } }), { toStopM: 92 }), true, 'Hold the brake');
  assert.equal(stays(run({ phase: 'dwell', doors: 'open', phaseTime: 20 })), true, 'Station dwell');
});

test('on a touch screen the line says power and brake in words alone, as the lever beside it is marked', () => {
  const touch = (train, more) => words(nextAction(run({ train }), at({ touch: true, ...more })));
  assert.equal(touch({}), 'Power away Powell St is next.');
  assert.equal(touch({ v: 10 }, { toStopM: 88 }), 'Brake to Brake 3.');
  assert.equal(touch({ handle: -1 }, { toStopM: 1 }), 'Nudge forward to Power 1, then to Brake 1.');
  assert.equal(words(nextAction(run({ overspeed: true, train: { v: 30 } }), at({ touch: true }))), 'Slow down now to Brake 3. The limit is 50.');
});

test('on a touch screen the opposite request waits a moment too', () => {
  const steadyLine = createSteadyLine();
  const brake = turn({ b: 'Brake' }, keyCap('brake', true));
  steadyLine(brake, 0.1);
  assert.equal(steadyLine(turn({ b: 'Ease off the brake' }, keyCap('power', true)), 0.1), brake);
  const harder = turn({ b: 'Brake now' }, keyCap('brake', true));
  assert.equal(steadyLine(harder, 0.1), harder);
});

test('a new request waits a moment, and that it is done shows at once', () => {
  const steadyLine = createSteadyLine();
  const hold = info({ b: 'Hold the brake' });
  const brake = turn({ b: 'Brake' }, { key: 'S' });
  const ease = turn({ b: 'Ease off the brake' }, { key: 'W' });
  assert.equal(steadyLine(hold, 0.1), hold);
  assert.equal(steadyLine(brake, 0.1), hold, 'not yet');
  assert.equal(steadyLine(hold, 0.1), hold);
  assert.equal(steadyLine(brake, 0.2), hold, 'the wait starts again');
  assert.equal(steadyLine(brake, 0.3), brake);
  assert.equal(steadyLine(ease, 0.1), brake, 'the opposite key waits too');
  assert.equal(steadyLine(hold, 0.01), hold, 'done is never late');
  const alarm = { tone: 'alarm', parts: [{ b: 'Slow down now' }, { key: 'S' }] };
  assert.equal(steadyLine(alarm, 0.01), alarm);
});

test('power is not offered where this driver, taking it and letting it off, would meet a lower limit over it', () => {
  // Into West Oakland southbound: coasting at 27 mph, 131 m before 36 mph, downhill.
  const coasting = nextAction(run({ train: { v: 27 * MPH, a: -0.03 } }), at({ lower: { words: '36', limit: 36 * MPH, s0: 131 }, slowingMps2: -0.3 }));
  assert.equal(words(coasting), 'Limit 50 mph Powell St is next.');
});

test('power is not offered in between the asks for the brake ahead of a lower limit', () => {
  // Into Richmond: 61 mph under 70, with 36 from 0.9 to 1.3 km on. It asked for Brake 1 and for power by turns.
  for (let s0 = 900; s0 <= 1300; s0 += 50) {
    const said = [1, 0, -1].map((handle) => words(nextAction(run({ speedCommand: 70 * MPH, clock: 10, train: { v: 61 * MPH, handle } }), at({ toStopM: 2500, lower: { words: '36', limit: 36 * MPH, s0 } }))));
    if (said.some((line) => line.startsWith('Brake'))) assert.ok(!said.some((line) => line.startsWith('Power available')), `${s0} m: ${said.join(' / ')}`);
  }
});

test('a firmer notch asked for a lower limit stays asked while the driver answers it', () => {
  // Into 12th St on Brake 2: Brake 3 was asked for one frame, then withdrawn by its own ask's 3 s gap.
  const braking = run({ speedCommand: 36 * MPH, clock: 10, train: { v: 12.4, a: -0.21, handle: -2, effort: -0.4 } });
  const lineAt = (clock, s) => {
    Object.assign(braking, { clock });
    Object.assign(braking.train, { s });
    return words(nextAction(braking, at({ lower: { words: '18', limit: 18 * MPH, s0: 100 }, toStopM: 900 })));
  };
  assert.equal(lineAt(10, 0), 'Brake [S] to Brake 3. The limit drops to 18.');
  assert.equal(lineAt(10.1, 1.2), 'Brake [S] to Brake 3. The limit drops to 18.');
  assert.equal(lineAt(10.3, 3.7), 'Brake [S] to Brake 3. The limit drops to 18.');
});

test('Power off keeps its words while the driver answers it, as the limit passes', () => {
  // Into Daly City: the reason changed as the 36 limit began, and a newcomer read the line again from the start.
  const powering = run({ train: { v: 31.5 * MPH, a: 0.64, handle: 3 } });
  const first = words(nextAction(powering, at({ lower: { words: '36', limit: 36 * MPH, s0: 7 }, toStopM: 1394, slowingMps2: -0.05 })));
  assert.equal(first, 'Power off [S] to Coast. The limit drops to 36.');
  Object.assign(powering, { clock: 0.5, speedCommand: 36 * MPH });
  Object.assign(powering.train, { v: 32.2 * MPH, s: 7 });
  assert.equal(words(nextAction(powering, at({ toStopM: 1387, slowingMps2: -0.05 }))), first);
});

test('a lower limit near the platform does not raise the brake the stop asked for while that answer is coming', () => {
  // Southbound into Daly City: the stop asked for the brake, and a second later, still
  // unanswered, the 27 mph limit asked for more. Braking from the answer on, the notch asked meets the limit.
  const need = (v, toLowerM) => (v ** 2 - 12.083 ** 2) / (2 * (toLowerM - v * 1.5)); // as the HUD gives it
  const driving = run({ speedCommand: 36 * MPH, train: { v: 33.4 * MPH, lever: 0, effort: 0 } });
  const lower = { words: '27', limit: 12.083, s0: 77.1 };
  assert.equal(words(nextAction(driving, at({ toStopM: 175, lower, brakeNeeded: need(33.4 * MPH, 77.1) }))), 'Brake [S] to Brake 4.');
  Object.assign(driving, { clock: 1 });
  Object.assign(driving.train, { s: 15 });
  // The same notch, so the words being answered stay.
  assert.equal(words(nextAction(driving, at({ toStopM: 160, lower, brakeNeeded: need(33.4 * MPH, 62.1) }))), 'Brake [S] to Brake 4.');
  // Answered, the brake still building: it meets the limit from here, so not Brake 5 half a second later either.
  Object.assign(driving, { clock: 2.4 });
  Object.assign(driving.train, { s: 36, v: 33.2 * MPH, handle: -4, lever: -4, effort: -0.5 });
  assert.equal(words(nextAction(driving, at({ toStopM: 139, lower, brakeNeeded: need(33.2 * MPH, 41.1) }))), 'Keep braking to 27.');
});

test('a notch asked and answered is no longer asked when the driver moves on', () => {
  // Uphill into Daly City: Coast asked from Brake 1 and answered, then power taken as offered. The answered ask came
  // back as "Release the brake" under power, and the newcomer coasted to a stand 300 m short.
  const uphill = run({ speedCommand: 27 * MPH, train: { v: 20 * MPH, a: -0.5, handle: -1, effort: -0.2 } });
  const lineAt = (clock, more) => {
    Object.assign(uphill, { clock });
    Object.assign(uphill.train, more);
    return words(nextAction(uphill, at({ toStopM: 450, slowingMps2: 0.26 })));
  };
  assert.match(lineAt(0, {}), /^Release the brake/);
  lineAt(1, { handle: 0, effort: 0, v: 19.5 * MPH, a: -0.26 });
  assert.doesNotMatch(lineAt(2.9, { handle: 3, v: 18 * MPH, a: 0 }), /^Release the brake/);
});

test('uphill, where coasting would stand short of the platform, power is asked for and stays asked', () => {
  // Colma to Daly City northbound: 'Power available' was a passing note, used up by then, and the train stood 700 m short.
  const coasting = nextAction(run({ speedCommand: 27 * MPH, train: { v: 17.5 * MPH, a: -0.26 } }), at({ toStopM: 424, slowingMps2: 0.26 }));
  assert.equal(coasting.tone, 'do');
  assert.ok(!coasting.passing);
  assert.equal(words(coasting), 'Power available [W] Coasting stops short of the platform.');
  // On the level, coasting carries the train a long way: the offer stays a passing note.
  const level = nextAction(run({ speedCommand: 27 * MPH, train: { v: 17.5 * MPH, a: -0.03 } }), at({ toStopM: 2400, slowingMps2: 0.03 }));
  assert.equal(level.passing, true);
});

test('well under the limit, power is asked for by its notch and stays asked until that is on', () => {
  const lineAt = (train, more) => nextAction(run({ speedCommand: 36 * MPH, train }), at({ toStopM: 1000, slowingMps2: 0.2, ...more }));
  const crawling = lineAt({ v: 8 * MPH });
  assert.equal(words(crawling), 'Power available [W] to Power 3. The limit is 36.');
  assert.ok(!crawling.passing, 'it does not go away once read');
  assert.equal(words(lineAt({ v: 8 * MPH, handle: 1 })), words(crawling), 'Power 1 loses speed uphill');
  assert.match(words(lineAt({ v: 8 * MPH, handle: 3 })), /^Limit 36/);
  assert.match(words(lineAt({ v: 8 * MPH }, { slowingMps2: 0.02 })), /to Power 2\./, 'on the level less is enough');
  const lower = { words: '18', limit: 18 * MPH, s0: 300 };
  assert.match(words(lineAt({ v: 12 * MPH }, { lower })), /^Power available .* The limit drops to 18\.$/);
  assert.doesNotMatch(words(lineAt({ v: 12 * MPH }, { lower: { ...lower, s0: 80 } })), /^Power available/, 'too near for power');
});

test('just after Power off, the power still fading out is not taken for a downhill', () => {
  // Uphill at 31.9 mph under 36, power off a moment ago: the leftover push read as gaining speed asked for Brake 1.
  const off = nextAction(run({ speedCommand: 36 * MPH, train: { v: 31.9 * MPH, a: 0.77, handle: 0, lever: 2.6, effort: 0.6 } }), at({ toStopM: 2317, slowingMps2: 0.15 }));
  assert.doesNotMatch(words(off), /Brake/);
});

test('Coast asked again after the last Coast was answered is a new ask, and keeps its words while answered', () => {
  // Into Embarcadero southbound: Power off timed from a Coast answered long before flipped to Brake 1 half a second later.
  const fast = run({ speedCommand: 70 * MPH, train: { v: 60 * MPH, a: 0.6, handle: 3, effort: 0.6 } });
  const lineAt = (clock, more) => {
    Object.assign(fast, { clock });
    Object.assign(fast.train, more);
    return words(nextAction(fast, at({ toStopM: 8000, slowingMps2: -0.07 })));
  };
  assert.equal(lineAt(0, { v: 65 * MPH }), 'Power off [S] to Coast. The limit is 70.');
  lineAt(2, { handle: 0, effort: 0, a: 0.1 });
  lineAt(20, { handle: 3, effort: 0.6, v: 60 * MPH, a: 0.6 });
  assert.equal(lineAt(40, { v: 65 * MPH }), 'Power off [S] to Coast. The limit is 70.');
  assert.equal(lineAt(40.5, { v: 65.7 * MPH }), 'Power off [S] to Coast. The limit is 70.');
});

test('a request to slow stays until it is answered or plainly over', () => {
  // Powell St to Montgomery St by hand: 33 mph, 27 ahead, the power let off a notch at a time. Each notch lowered the
  // speed to come, so the line went to "Limit 50 mph" half answered and asked again a second later.
  const lower = { words: '27', limit: 27 * MPH, s0: 260 };
  const driving = run({ clock: 10, train: { v: 32.8 * MPH, handle: 3, effort: 0.6, a: 0.8 } });
  const lineAt = (clock, train, more) => {
    Object.assign(driving, { clock, ...more });
    Object.assign(driving.train, train);
    return words(nextAction(driving, at({ lower: more?.speedCommand ? null : lower })));
  };
  const asked = 'Brake [S] to Brake 1. The limit drops to 27.';
  assert.equal(lineAt(10, {}), asked);
  assert.equal(lineAt(10.8, { v: 33.4 * MPH, handle: 1, effort: 0.2, a: 0.02 }), asked);
  assert.equal(lineAt(11.2, { handle: 0, effort: 0, a: -0.01 }), asked);
  // The lower limit is gone: nothing to slow for, and two seconds later the line says so.
  const open = { speedCommand: 50 * MPH };
  assert.equal(lineAt(11.4, {}, open), asked);
  assert.match(lineAt(13.5, {}, open), /^Power available/);
  // And it is forgotten: power taken later does not bring it back.
  assert.match(lineAt(20, { handle: 3, effort: 0.6, a: 0.6 }, open), /^Limit 50 mph/);
});

test('a request that stays never hides a more urgent line', () => {
  const driving = run({ clock: 10, train: { v: 49.5 * MPH, handle: 3, effort: 0.6, a: 0.6 } });
  assert.match(words(nextAction(driving, at())), /^Power off/);
  Object.assign(driving, { clock: 10.5, speedCommand: 36 * MPH });
  assert.match(words(nextAction(driving, at())), /^Slow down/);
  Object.assign(driving.train, { penalty: true });
  assert.equal(nextAction(driving, at()).tone, 'alarm');
});

test('with the brake already slowing the train, a firmer notch is let go at once', () => {
  const driving = run({ clock: 10, train: { v: 49.8 * MPH, handle: -1, effort: -0.2, a: 0.15 } });
  assert.match(words(nextAction(driving, at())), /to Brake 2/);
  Object.assign(driving, { clock: 10.6 });
  Object.assign(driving.train, { v: 49.7 * MPH, a: -0.1 });
  assert.match(words(nextAction(driving, at())), /^Limit 50 mph/);
});

test('the brake is not let off for the platform while the train is over a limit before it', () => {
  // Powell St to Montgomery St: let go at 28.5 mph with 27 ahead, and asked for Brake 1 again 5.7 s later.
  const onBrake1 = (mph) => words(nextAction(run({ train: { v: mph * MPH, handle: -1, effort: -0.2, a: -0.26 } }),
    at({ toStopM: 393, lower: { words: '27', limit: 27 * MPH, s0: 130 } })));
  assert.equal(onBrake1(28.5), 'Keep braking to 27.');
  assert.equal(onBrake1(26.5), 'Keep braking to 27.');
  assert.equal(onBrake1(25.5), 'Release the brake [W] to Coast. Platform ahead.');
});

test('Coast asked from power stays asked while power still gains on the limit', () => {
  // MacArthur toward Ashby, legacy train: one notch let off, the line went blank, and asked again 11 s later.
  const driving = run({ train: { v: 21.02, handle: 2, effort: 0.4, a: 0.3 } });
  const lineAt = (clock, train, more) => {
    Object.assign(driving, { clock, ...more });
    Object.assign(driving.train, train);
    return words(nextAction(driving, at({ stationName: 'Ashby', toStopM: 3000 })));
  };
  const asked = 'Power off [S] to Coast. The limit is 50.';
  assert.equal(lineAt(0, {}), asked);
  assert.equal(lineAt(1.6, { handle: 1, effort: 0.2, a: 0.02 }), asked);
  assert.equal(lineAt(3.7, {}), asked);
  // Live, on Power 1 a rise slowed the train for 8 s, to 20.72 m/s, and then it gained again: no reason gone.
  assert.equal(lineAt(5, { v: 21.03, a: -0.084 }), asked);
  assert.equal(lineAt(8, { v: 20.82, a: -0.066 }), asked);
  assert.equal(lineAt(11, { v: 20.72, a: -0.002 }), asked);
  assert.equal(lineAt(14, { v: 21.07, a: 0.142 }), asked);
  assert.doesNotMatch(lineAt(15, { handle: 0, effort: 0, a: -0.02 }), /^Power off/);
});

test('Coast asked for a limit keeps its words as the platform comes near', () => {
  // Embarcadero toward Montgomery St: "The limit is 36." became "Platform ahead." two notches into the answer.
  const driving = run({ speedCommand: 36 * MPH, train: { v: 13.61, handle: 3, effort: 0.6, a: 0.8 } });
  const lineAt = (clock, train, toStopM) => {
    Object.assign(driving, { clock });
    Object.assign(driving.train, train);
    return words(nextAction(driving, at({ stationName: 'Montgomery St', toStopM })));
  };
  const asked = 'Power off [S] to Coast. The limit is 36.';
  assert.equal(lineAt(0, {}, 420), asked);
  assert.equal(lineAt(1.6, { handle: 2, effort: 0.4, a: 0.5 }, 400), asked);
  assert.equal(lineAt(4.6, { handle: 1, effort: 0.2, a: 0.2, v: 15.5 }, 350), asked);
  assert.equal(lineAt(6.7, { v: 16.03 }, 300), asked);
});

test('Coast asked again after the line moved on names the limit there is now', () => {
  // Out of SFO: one notch let off for 18, the limit went up to 36 and power was asked for; near 36 the line still said 18.
  const driving = run({ speedCommand: 18 * MPH, train: { v: 13.2 * MPH, handle: 2, effort: 0.4, a: 0.5 } });
  const lineAt = (clock, train, more) => {
    Object.assign(driving, { clock, ...more });
    Object.assign(driving.train, train);
    return words(nextAction(driving, at({ stationName: 'San Bruno', toStopM: 3000 })));
  };
  assert.equal(lineAt(0, { v: 16 * MPH }), 'Power off [S] to Coast. The limit is 18.');
  assert.match(lineAt(2.1, { v: 15.5 * MPH, handle: 1, effort: 0.2, a: 0.2 }, { speedCommand: 36 * MPH }), /^Power available/);
  lineAt(3.6, { v: 16.4 * MPH, handle: 2, effort: 0.4, a: 0.5 });
  const again = 'Power off [S] to Coast. The limit is 36.';
  assert.equal(lineAt(15.7, { v: 34.5 * MPH }), again);
  assert.equal(lineAt(15.8, {}), again);
  assert.equal(lineAt(20.5, { handle: 1, effort: 0.2, a: 0.1 }), again);
});

test('Coast asked from power is let go once its reason has gone', () => {
  const lineAt = (driving, clock, train, more) => {
    Object.assign(driving, { clock, ...more });
    Object.assign(driving.train, train);
    return words(nextAction(driving, at({ toStopM: 3000 })));
  };
  // Uphill on Power 1 the train slows to where the line would offer power: the line moves on.
  const uphill = run({ train: { v: 21.02, handle: 2, effort: 0.4, a: 0.3 } });
  assert.match(lineAt(uphill, 0, {}), /^Power off/);
  lineAt(uphill, 1.6, { handle: 1, effort: 0.2, a: -0.1 });
  assert.match(lineAt(uphill, 20, { v: 20.8 }), /^Power off/);
  lineAt(uphill, 30, { v: 18.2 });
  assert.doesNotMatch(lineAt(uphill, 32.5, { v: 18.1 }), /^Power off/);
  // The limit goes up to 70: far under it, nothing to coast for.
  const raised = run({ train: { v: 21.02, handle: 2, effort: 0.4, a: 0.3 } });
  assert.match(lineAt(raised, 0, {}), /^Power off/);
  lineAt(raised, 1.6, { handle: 1, effort: 0.2, a: 0.02 }, { speedCommand: 70 * MPH });
  assert.doesNotMatch(lineAt(raised, 4, {}), /^Power off/);
});

test('coasting the last metres slowly the line holds still, and a limit that asks for something still shows', () => {
  // Let go of the brake 2 m short at SFO, where the track ends and the limit falls with every metre: it said Limit 4 mph, 3, 2.
  const coasting = (toStopM, v, limitMph, more) => words(nextAction(run({ speedCommand: limitMph * MPH, train: { v } }), at({ toStopM, ...more })));
  for (const [toStopM, limitMph] of [[2.3, 4], [2, 3], [1.8, 2]]) assert.equal(coasting(toStopM, 0.45, limitMph), 'Roll up to the mark Prepare to brake.');
  assert.equal(coasting(40, 2.5, 18), 'Roll up to the mark Prepare to brake.');
  assert.doesNotMatch(coasting(60, 2.5, 18), /^Roll up/); // further off the line is as before
  assert.match(coasting(30, 3, 4), /limit is 4|to 4/i); // over it: slow down
  assert.match(coasting(35, 2, 4), /^Limit 4 mph/); // a little over it, not yet asked to slow: the limit keeps its name
  const atTheEnd = run({ speedCommand: 2 * MPH, endInForce: true, train: { v: 0.95 } });
  assert.equal(words(nextAction(atTheEnd, at({ toStopM: 12 }))), 'Roll up to the mark Prepare to brake.');
  assert.match(coasting(30, 3, 18, { lower: { words: '4 mph', limit: 4 * MPH, s0: 4 }, brakeNeeded: 1.2 }), /^Brake/);
});

test('a request to slow that the train took over does not come back when the player drives the next leg', () => {
  const lower = { words: '36', limit: 36 * MPH, s0: 1300 };
  const semi = run({ operation: 'semi', mode: 'manual', clock: 10, train: { v: 50 * MPH, handle: 3, a: 0.5 } });
  assert.match(words(nextAction(semi, at({ lower, brakeNeeded: 1 }))), /^Brake now/);
  semi.mode = 'auto';
  semi.clock = 60;
  nextAction(semi, at({}));
  Object.assign(semi, { mode: 'manual', clock: 61, speedCommand: 36 * MPH });
  semi.train.v = 22 * MPH;
  semi.train.handle = 4;
  semi.train.a = 1.3; // pulling away
  assert.match(words(nextAction(semi, at({}))), /^You drive/);
});
