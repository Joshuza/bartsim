// Checks for the prompts of a first drive (ui/firstDrive.js). Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HANDLE_TRAVEL } from '../src/config.js';
import { limitAhead } from '../src/hud.js';
import { setOperation } from '../src/operation.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack, loadChained, withPlatformCodes } from '../src/track.js';
import { createPassingNotes, createSteadyLine, nextAction, slowingOf } from '../src/ui/coach.js';
import { createFirstDrive } from '../src/ui/firstDrive.js';

const DT = 0.1;
const run = (more = {}) => ({ operation: 'semi', mode: 'auto', phase: 'running', doors: 'closed', atMark: false, canOpenDoors: false, results: [], ...more, train: { v: 10, effort: 0.6, handle: 0, ...more.train } });
const driven = (handle, more = {}) => run({ mode: 'manual', ...more, train: { handle, ...more.train } });
const manual = (handle, more) => driven(handle, { operation: 'manual', ...more });
/** The key a prompt names, or null when there is none. */
const keysOf = (prompt) => (prompt?.parts ?? []).filter((part) => part.key).map((part) => part.key);
const keyOf = (prompt) => prompt?.parts.find((part) => part.key)?.key ?? null;
const SEEN = { free: true, looked: true, view: 'cab' };
const prompts = () => {
  const firstDrive = createFirstDrive();
  firstDrive(run(), 0, (control) => ({ key: control }), SEEN);
  return (state, dt = DT) => keysOf(firstDrive(state, dt, (control) => ({ key: control }))).at(-1) ?? null; // the last is the driving one
};
const atStop = (more) => run({ atMark: true, canOpenDoors: true, ...more, train: { v: 0, effort: -1 } });
// At the first station, the doors open, and as they close.
const first = { phase: 'dwell', held: true, doors: 'open', canCloseDoors: true };
const closing = { phase: 'dwell', held: true, doors: 'closing', canCloseDoors: false };

test('each prompt goes the moment its key is used: the doors, power, and the doors at the stop', () => {
  const prompt = prompts();
  assert.equal(prompt(manual(0, { ...first, train: { v: 0 } })), 'close', 'the doors first');
  assert.equal(prompt(manual(0, { ...closing, train: { v: 0 } })), null, 'no power while they close');
  assert.equal(prompt(manual(0, { train: { v: 0 } })), 'power', 'they are shut: power');
  assert.equal(prompt(manual(3)), null, 'power was given: the action line takes over, brake and all');
  assert.equal(prompt(atStop()), 'open');
  assert.equal(prompt(run({ phase: 'dwell', results: [{}], train: { v: 0 } })), null);
  assert.equal(prompt(atStop()), null, 'the second stop has none');
});

test('in semi-automatic the train drives itself, so only the doors have a prompt', () => {
  const prompt = prompts();
  assert.equal(prompt(run({ ...first, train: { v: 0 } })), 'close');
  assert.equal(prompt(run({ ...closing, train: { v: 0 } })), null);
  assert.equal(prompt(run()), null);
  assert.equal(prompt(atStop()), 'open');
});

test('driving on without it skips the power prompt', () => {
  const prompt = prompts();
  const shown = [];
  for (let t = 0; t < 15; t += DT) shown.push(prompt(manual(0)));
  assert.deepEqual([...new Set(shown)], ['power', null]);
  assert.equal(prompt(atStop()), 'open', 'the doors still have theirs');
});

test('a train at a stand waits for power, in manual', () => {
  const prompt = prompts();
  for (let t = 0; t < 30; t += DT) assert.equal(prompt(driven(0, { operation: 'manual', train: { v: 0, effort: 0 } })), 'power');
  assert.equal(prompt(driven(1, { operation: 'manual', train: { v: 0, effort: 0 } })), null, 'and is not told to brake before it moves');
});

test('power given before the train is under way needs no prompt', () => {
  const prompt = prompts();
  assert.equal(prompt(driven(0, { operation: 'manual', ...first, train: { v: 0, effort: 0 } })), 'close');
  assert.equal(prompt(driven(5, { operation: 'manual', train: { v: 0, effort: 0 } })), null);
});

test('the handle toward brake is not taken for power', () => {
  const prompt = prompts();
  assert.equal(prompt(run()), null);
  assert.equal(prompt(manual(2)), 'power', 'the train had notch 3');
});

test('automatic operation has nothing to prompt, and a missed first stop ends it', () => {
  assert.equal(prompts()(run({ operation: 'auto' })), null);
  const prompt = prompts();
  assert.equal(prompt(run({ results: [{ status: 'ran_through' }] })), null);
  assert.equal(prompt(atStop()), null);
});

test('while the doors stand open the first ride invites the player to look round, change the view and close them when ready', () => {
  for (const operation of ['semi', 'manual']) {
    const firstDrive = createFirstDrive();
    const at = (seen, more) => keysOf(firstDrive(run({ ...first, operation, train: { v: 0 }, ...more }), DT, (control) => ({ key: control }), { free: false, looked: false, view: 'cab', ...seen }));
    for (let t = 0; t < 120; t += DT) assert.deepEqual(at(), ['look', 'nextView', 'close'], 'it waits for the player');
    assert.deepEqual(at({ looked: true }), ['nextView', 'close'], 'done: its row goes');
    assert.deepEqual(at({ looked: true, view: 'outside' }), ['close']);
    assert.deepEqual(at({ looked: true }), ['close'], 'and stays gone, back in the first view');
    assert.deepEqual(at({}, closing), [], 'the doors are closing');
  }
});

test('in automatic the train leaves by itself, so no key is asked for that', () => {
  const line = createFirstDrive()(run({ ...first, operation: 'auto', canCloseDoors: false, train: { v: 0 } }), DT, (control) => ({ key: control }), { free: true, looked: false, view: 'cab' });
  assert.deepEqual(keysOf(line), ['look', 'nextView']);
  assert.equal(line.parts.at(-1), 'The train leaves on its own.');
});

test('in every operation the free line then points out the horn and the menu', () => {
  const firstDrive = createFirstDrive();
  const step = (more) => keyOf(firstDrive(run({ operation: 'auto' }), DT, (control) => ({ key: control }), { ...SEEN, ...more }));
  const during = (seconds, more) => new Set(Array.from({ length: Math.round(seconds / DT) }, () => step(more)));

  assert.deepEqual([...during(2)], [null], 'not at once');
  assert.ok(during(3).has('horn'));
  assert.equal(step({ free: false }), null, 'it gives way to what the drive asks');
  assert.deepEqual([...during(60)], ['horn', null, 'pause'], 'each once, then never again');
});

test('a standing train and a first stop get no invitation', () => {
  const firstDrive = createFirstDrive();
  const at = (state) => firstDrive(state, 1, (control) => ({ key: control }), { free: true, looked: false, view: 'cab' });
  for (let t = 0; t < 20; t++) assert.equal(at(run({ operation: 'auto', phase: 'dwell', train: { v: 0 } })), null);
});

// Embarcadero toward Millbrae by hand, from the doors shut: a player who reads each new line, then presses its key.
test('after the power prompt the line asks for power in one wording until the train is under way', async () => {
  const read = async (url) => JSON.parse(readFileSync(new URL(`../../assets${url}`, import.meta.url), 'utf8'));
  const track = createTrack(withPlatformCodes(await loadChained('/sf/centerline_red_toward_millbrae.json', read)));
  const target = track.stations.findIndex((st) => st.name === 'Montgomery Street');
  const step = 1 / 30;
  for (const reactS of [0.5, 0.8, 1.2, 1.5, 1.8, 2.2, 2.6, 3]) {
    const state = createRun(track, {});
    setOperation(state, 'manual');
    const { train } = state;
    Object.assign(state, { phase: 'running', doors: 'closed', target, held: false });
    Object.assign(train, { leverNotchS: HANDLE_TRAVEL.notchS, s: track.stopPoint(track.stations[target - 1]), v: 0, handle: 0, lever: 0, effort: 0 });
    const [firstDrive, steady, passing] = [createFirstDrive(), createSteadyLine(), createPassingNotes()];
    const asked = [];
    let wait = 0;
    let shown = '';
    for (let t = 0; t < 60 && train.v < 4; t += step) {
      stepRun(state, track, step);
      const toStopM = track.stopPoint(track.stations[target]) - train.s;
      const at = { units: 'imperial', touch: false, toStopM, stationName: 'Montgomery St', slowingMps2: slowingOf(track, train, toStopM), ...limitAhead(track, state, 'imperial') };
      const next = steady(nextAction(state, at), step);
      const line = firstDrive(state, step, (control) => ({ key: control }), { ...SEEN, free: next.tone === 'info' }) ?? passing(next, state, step);
      const words = line ? line.parts[0].b ?? '' : '';
      if (words !== shown) {
        wait = reactS;
        assert.ok(keyOf(line) !== 'brake' && keyOf(line) !== 'S', `${reactS} s: told to brake at ${train.v.toFixed(1)} m/s, on its way out of the station`);
        if (words.startsWith('Power ')) asked.push(words);
      }
      shown = words;
      wait -= step;
      const key = keyOf(line);
      if (wait > 0 || !['W', 'S', 'power', 'brake'].includes(key)) continue;
      train.handle += key === 'W' || key === 'power' ? 1 : -1;
      wait = 0.4;
    }
    assert.ok(train.v >= 4, `${reactS} s: it never got under way`);
    assert.ok(asked.length <= 2 && asked.lastIndexOf('Power away') <= 0, `${reactS} s: ${asked.join(', ')}`);
  }
});
