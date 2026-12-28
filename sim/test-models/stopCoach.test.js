// Checks that the action line (ui/coach.js) gets a newcomer onto the stopping mark in manual
// driving. A made-up player reads the line, takes a moment to react, and presses only what it says,
// over the last 520 m to every mark on the Red line, both ways. Run with `npm test` in sim/.
// The reaction times are a guess at a quick player and a slow one, not measured on people.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HANDLE_NOTCHES, HANDLE_TRAVEL } from '../src/config.js';
import { limitAhead } from '../src/hud.js';
import { setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, withFilmLimits, withPlatformCodes } from '../src/track.js';
import { createSteadyLine, nextAction, slowingOf, stopsInM } from '../src/ui/coach.js';

const asset = (name) => JSON.parse(readFileSync(new URL(`../../assets/sf/${name}`, import.meta.url), 'utf8'));
const TRACKS = [
  createTrack(withPlatformCodes(withFilmLimits(asset('centerline_red.json'), asset('speed_profile.json')))),
  createTrack(withPlatformCodes(asset('centerline_red_toward_millbrae.json'))),
];
const DT = 1 / 20;
const PRESS_S = 0.4; // between two presses of a key
const GIVE_UP_S = 300;
const MAY_MISS = 0.05; // of the stops; the line this one replaced missed a third

/** The keys a line asks for, in order. Most name one; "Nudge forward" names power and then brake. */
const keysOf = ({ parts }) => parts.filter((part) => part.key).map((part) => part.key);

/** A player who answers a new line after reactS, then presses its key until the line changes. */
function createPlayer(train, reactS) {
  let shown = '';
  let wait = 0;
  let nudging = false; // power is on, and the brake comes straight after it
  const notch = (by) => (train.handle = Math.max(-HANDLE_NOTCHES, Math.min(HANDLE_NOTCHES, train.handle + by)));
  return (action) => {
    const keys = keysOf(action);
    const line = action.parts[0].b + keys;
    if (line !== shown) wait = reactS;
    shown = line;
    wait -= DT;
    if (nudging) wait = Math.min(wait, PRESS_S); // the second half of the move was read with the first
    if (wait > 0) return;
    wait = PRESS_S;
    if (nudging || (keys.length === 2 && train.handle > 0)) {
      notch(-1);
      nudging = train.handle > -1;
    } else if (keys[0]) notch(keys[0] === 'W' ? 1 : -1);
  };
}

const TAKE_BACK_S = 5; // a line that says the opposite this soon after was wrong

/**
 * Drive up to station i. Returns how the stop went: 'ok', or the run's word for a miss.
 * @param {number} [fromM] how far before the mark it begins
 * @param {string[]} [takenBack] gets a note each time the line lets the brake off and then wants it for a lower limit
 * @param {boolean} [limits] with speed protection on, where a penalty brake is a miss
 */
function driveUp(track, i, speed, reactS, takenBack = [], fromM = 520, limits = false) {
  const run = createRun(track, { limits });
  setOperation(run, 'manual');
  const { train } = run;
  const mark = track.stopPoint(track.stations[i]);
  Object.assign(run, { phase: 'running', doors: 'closed', target: i });
  Object.assign(train, { leverNotchS: HANDLE_TRAVEL.notchS, s: mark - fromM, v: speed, handle: 0, lever: 0, effort: 0 });
  const player = createPlayer(train, reactS);
  const steadyLine = createSteadyLine();
  let easedAt = -Infinity;
  for (let t = 0; t < GIVE_UP_S; t += DT) {
    stepRun(run, track, DT);
    if (run.atMark) return 'ok';
    if (train.penalty) return 'penalty brake';
    if (run.results.length) return run.results[0].status;
    const action = nextAction(run, { units: 'imperial', touch: false, toStopM: mark - train.s, stationName: '', slowingMps2: slowingOf(track, train, mark - train.s), ...limitAhead(track, run, 'imperial') });
    const line = steadyLine(action, DT);
    if (line.parts[0].b === 'Ease off the brake') easedAt = t;
    if (line.parts[0].b === 'Brake now' && t - easedAt < TAKE_BACK_S) {
      takenBack.push(`${track.stations[i].name} at ${speed} m/s, ${(mark - train.s).toFixed(0)} m before the mark`);
      easedAt = -Infinity;
    }
    player(line);
  }
  return 'never stopped';
}

for (const reactS of [0.5, 1.5, 2.2]) {
  test(`a player who does what the line says ${reactS} s later stops on the mark at nearly every station`, () => {
    const missed = [];
    let stops = 0;
    for (const track of TRACKS) {
      for (let i = 1; i < track.stations.length; i++) {
        if (track.stations[i].reverse) continue; // SFO is left the other way, after a change of ends
        for (const speed of [13, 21]) {
          stops += 1;
          const went = driveUp(track, i, speed, reactS);
          if (went !== 'ok') missed.push(`${track.stations[i].name} at ${speed} m/s: ${went}`);
        }
      }
    }
    assert.ok(missed.length <= stops * MAY_MISS, `${missed.length} of ${stops}: ${missed.join(', ')}`);
  });
}

const NEWCOMER_S = 1; // the newcomer acts a second after a line appears
const LEAST_GAP_S = 3; // the asked notch changes no sooner than this after the last change
const GAP_FROM_M = 400; // counted over the run in to the mark

/** The notch a line asks for: -n for Brake n, 0 for Coast, null when it names none. */
function askedOf({ tone, parts }) {
  if (tone !== 'do') return null;
  const words = parts.map((part) => (typeof part === 'string' ? part : part.b ?? '')).join(' ');
  if (/Nudge/.test(words)) return null;
  const brake = words.match(/to Brake (\d)/);
  if (brake) return -Number(brake[1]);
  return /to Coast/.test(words) ? 0 : null;
}

/** A player who reads a new line, waits reactS and then puts the lever straight where it says. */
function createNewcomer(train, reactS) {
  let seen = '';
  let since = 0;
  let done = false;
  return ({ tone, parts }, t) => {
    const words = parts.map((part) => (typeof part === 'string' ? part : part.b ?? '')).join(' ');
    if (words !== seen) [seen, since, done] = [words, t, false];
    if (done || t - since < reactS || (tone !== 'do' && !/^Power available/.test(words))) return;
    const notch = words.match(/to (Brake|Power) (\d)/);
    if (/Nudge forward/.test(words)) train.handle = 1;
    else if (notch) train.handle = (notch[1] === 'Brake' ? -1 : 1) * Number(notch[2]);
    else if (/to Coast/.test(words)) train.handle = 0;
    else if (/^(Power away|Power available|Pull forward)/.test(words)) train.handle = 3;
    else if (/^Brake\b/.test(words)) train.handle = Math.min(train.handle, 0) - 1;
    done = true;
  };
}

/**
 * A whole trip to station i from a stand at the one before, or fromM short of its mark: how the stop went, the nudges
 * and the quickest change.
 */
function driveTrip(track, i, reactS, fromM = null) {
  const run = createRun(track, { limits: false });
  setOperation(run, 'manual');
  const { train } = run;
  const mark = track.stopPoint(track.stations[i]);
  Object.assign(run, { phase: 'running', doors: 'closed', target: i });
  Object.assign(train, { leverNotchS: HANDLE_TRAVEL.notchS, s: fromM === null ? track.stopPoint(track.stations[i - 1]) : mark - fromM, v: 0, handle: 0, lever: 0, effort: 0 });
  const newcomer = createNewcomer(train, reactS);
  const steadyLine = createSteadyLine();
  let [asked, askedAt, quickest, nudges, last] = [null, 0, Infinity, 0, ''];
  for (let t = 0; t < 3 * GIVE_UP_S; t += DT) {
    stepRun(run, track, DT);
    if (run.atMark || run.results.length) return { went: run.atMark ? 'ok' : run.results[0].status, nudges, quickest };
    const toStopM = mark - train.s;
    const line = steadyLine(nextAction(run, { units: 'imperial', touch: false, toStopM, stationName: '', slowingMps2: slowingOf(track, train, toStopM), ...limitAhead(track, run, 'imperial') }), DT);
    if (line.parts[0].b !== last && /^(Nudge forward|Pull forward)/.test(line.parts[0].b) && toStopM < GAP_FROM_M) nudges += 1;
    last = line.parts[0].b;
    const notch = askedOf(line);
    if (notch !== null && notch !== asked) {
      if (asked !== null && toStopM < GAP_FROM_M) quickest = Math.min(quickest, t - askedAt);
      [asked, askedAt] = [notch, t];
    }
    newcomer(line, t);
  }
  return { went: 'never stopped', nudges, quickest };
}

test('a newcomer who does what the line says a second later stops on the mark everywhere, with no nudge and no quick change of notch', () => {
  const wrong = [];
  for (const track of TRACKS) {
    for (let i = 1; i < track.stations.length; i++) {
      if (track.stations[i].reverse) continue;
      const { went, nudges, quickest } = driveTrip(track, i, NEWCOMER_S);
      if (went !== 'ok' || nudges > 0) wrong.push(`${track.stations[i].name}: ${went}, ${nudges} nudges`);
      else if (quickest < LEAST_GAP_S - DT) wrong.push(`${track.stations[i].name}: notch changed ${quickest.toFixed(1)} s after the last`);
    }
  }
  assert.ok(wrong.length <= 1, wrong.join('; '));
});

test('rolling in slowly uphill, the newcomer keeps the Brake 1 the line asked for and stops on the mark', () => {
  // Into Daly City northbound the train coasts in at about 10 mph up a rise, as after stalling on the hill short of it.
  // The line asked for Brake 1 with 5 m to spare, took it back 3 s later and asked again 1.5 s after that.
  const north = TRACKS[0];
  const i = north.stations.findIndex((station) => station.name === 'Daly City');
  const { went, nudges, quickest } = driveTrip(north, i, NEWCOMER_S, 517);
  assert.equal(went, 'ok');
  assert.equal(nudges, 0);
  assert.ok(quickest >= LEAST_GAP_S - DT, `notch changed ${quickest.toFixed(1)} s after the last`);
});

test('coming to a stand at the next platform in semi-automatic, the line never says to power away from it', () => {
  const wrong = [];
  for (const track of TRACKS) {
    for (const [i, { name: stationName }] of track.stations.entries()) {
      if (i === 0) continue;
      const mark = track.stopPoint(track.stations[i]);
      const run = createRun(track, { operation: 'semi', startS: mark - 200 });
      const { train } = run;
      Object.assign(run, { target: i });
      Object.assign(train, { leverNotchS: HANDLE_TRAVEL.notchS, s: mark - 200, v: 15, effort: 0 });
      for (let t = 0; t < 120 && !run.atMark && !run.results.length; t += DT) {
        stepRun(run, track, DT);
        if (run.results.length) break;
        const { tone, parts } = nextAction(run, { units: 'imperial', touch: false, toStopM: mark - train.s, stationName, slowingMps2: 0, ...limitAhead(track, run, 'imperial') });
        const asksForPower = tone === 'do' && parts[0].b === 'Power away';
        const creeping = train.v > 0 && train.v < 0.5 && parts[0].b !== `Station stop at ${stationName}` && !run.atMark;
        if (asksForPower || creeping) {
          wrong.push(`${stationName}, ${(mark - train.s).toFixed(1)} m to go: ${parts[0].b}`);
          break;
        }
      }
    }
  }
  assert.deepEqual(wrong, []);
});

test('the line never lets the brake off just before a lower limit needs it', () => {
  const takenBack = [];
  for (const track of TRACKS) {
    for (let i = 1; i < track.stations.length; i++) {
      if (track.stations[i].reverse) continue;
      for (const speed of [13, 17, 21, 25]) for (const fromM of [520, 700, 900]) driveUp(track, i, speed, 1.5, takenBack, fromM);
    }
  }
  assert.deepEqual(takenBack, []);
});

test('at the limit from 1500 m out, the lower limit at the platform brings no penalty brake', () => {
  const braked = [];
  for (const track of TRACKS) {
    for (let i = 1; i < track.stations.length; i++) {
      if (track.stations[i].reverse) continue;
      const mark = track.stopPoint(track.stations[i]);
      const fromM = Math.min(1500, mark - track.stopPoint(track.stations[i - 1]) - 250);
      if (driveUp(track, i, track.speedCommandAt(mark - fromM) - 1, 2.2, [], fromM, true) === 'penalty brake') braked.push(track.stations[i].name);
    }
  }
  assert.deepEqual(braked, []);
});

test('the outline on the stop gauge stands where the train then stops', () => {
  const track = TRACKS[0];
  const run = createRun(track, { startS: track.stopPoint(track.stations[0]) + 900, operation: 'manual' });
  const { train } = run;
  Object.assign(train, { v: 14, handle: -3, lever: -3, effort: -3 / HANDLE_NOTCHES });
  const said = train.s + stopsInM(train, slowingOf(track, train));
  for (let t = 0; t < 60 && train.v > 0; t += DT) stepRun(run, track, DT);
  assert.ok(Math.abs(train.s - said) < 8, `said ${said.toFixed(1)}, stopped at ${train.s.toFixed(1)}`);
  assert.equal(stopsInM({ v: 14, effort: 0.2 }, 0), Infinity);
});
