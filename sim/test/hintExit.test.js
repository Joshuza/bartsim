// How a first ride's hints leave the action line once the player has used them (ui/hintExit.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createFirstDrive } from '../src/ui/firstDrive.js';
import { DONE_MS, LEAVE_MS, whatLeaves } from '../src/ui/hintExit.js';

const key = (control) => ({ key: control });
const run = (more = {}) => ({ operation: 'semi', mode: 'auto', phase: 'running', doors: 'closed', atMark: false, canOpenDoors: false, results: [], ...more, train: { v: 10, effort: 0.6, handle: 0, ...more.train } });
const standing = (more) => run({ phase: 'dwell', held: true, doors: 'open', canCloseDoors: true, ...more, train: { v: 0 } });
const fresh = { free: true, looked: false, view: 'cab' };
/** What leaves as a first ride goes from one moment to the next. */
function ride() {
  const firstDrive = createFirstDrive();
  let shown = null;
  return Object.assign((state, seen = {}, dt = 0.1) => {
    const line = firstDrive(state, dt, key, { ...fresh, ...seen });
    const gone = whatLeaves(shown, line, firstDrive.done);
    shown = line;
    return gone;
  }, { used: firstDrive.used });
}

test('a hint the player has used is marked done and leaves alone; the others stay', () => {
  const step = ride();
  assert.equal(step(standing()), null, 'they arrive');
  assert.equal(step(standing()), null, 'nothing done yet');
  assert.deepEqual(step(standing(), { looked: true }), { whole: false, gone: [{ control: 'look', done: true }] });
  assert.deepEqual(step(standing(), { looked: true, view: 'outside' }), { whole: false, gone: [{ control: 'nextView', done: true }] });
});

test('closing the doors sends all the hints out together, and only the used one is marked', () => {
  const step = ride();
  step(standing());
  assert.deepEqual(step(standing({ doors: 'closing', canCloseDoors: false })), {
    whole: true,
    gone: [{ control: 'look', done: false }, { control: 'nextView', done: false }, { control: 'close', done: true }],
  });
});

test('power is marked done when it is given, and just leaves when its time is up', () => {
  const manual = (handle, v) => run({ operation: 'manual', mode: 'manual', train: { handle, v } });
  const given = ride();
  given(manual(0, 0));
  assert.deepEqual(given(manual(2, 0)), { whole: true, gone: [{ control: 'power', done: true }] });
  const waited = ride();
  waited(manual(0, 5));
  assert.deepEqual(waited(manual(0, 5), {}, 8), { whole: true, gone: [{ control: 'power', done: false }] });
});

test('the horn and the menu hints leave when used, and never show once used before', () => {
  const step = ride();
  for (let t = 0; t < 4; t += 0.1) step(run({ operation: 'auto' }));
  step.used('horn');
  assert.deepEqual(step(run({ operation: 'auto' })), { whole: true, gone: [{ control: 'horn', done: true }] });
  const early = createFirstDrive();
  early.used('horn');
  const asked = new Set();
  for (let t = 0; t < 30; t += 0.1) asked.add(early(run({ operation: 'auto' }), 0.1, key, fresh)?.parts[0].key);
  assert.deepEqual([...asked], [undefined, 'pause']);
});

test('the way out takes 0.3 to 0.4 s after a short sign, moves only transform and opacity, and follows Interface animation', () => {
  assert.ok(LEAVE_MS >= 300 && LEAVE_MS <= 400 && DONE_MS <= 250);
  const source = readFileSync(new URL('../src/ui/hintExit.js', import.meta.url), 'utf8');
  const moved = [...source.matchAll(/\{ (\w+): [^}]*\}(?=, \{|\])/g)].map((m) => m[1]);
  for (const property of moved) assert.ok(['transform', 'opacity', 'scale'].includes(property), property);
  assert.match(source, /still-ui/);
});

test('the strip behind the line has a class of its own, and rows are measured before any is taken out', () => {
  const read = (file) => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
  const source = read('ui/hintExit.js');
  const others = ['ui/loading.css', 'ui/play.css', 'ui/screens.css', 'ui/base.css', 'ui/mainMenu.css', 'ui/hudHelp.css', 'ui/touch.css'].map(read).join('\n');
  for (const [, name] of source.matchAll(/element\('\w+', '([\w-]+)'\)/g)) assert.ok(!others.includes(`.${name}`), `.${name} is styled elsewhere (.strip was the loading screen's)`);
  const hud = read('hud.js');
  assert.ok(hud.indexOf('actionLine.show(action') < hud.indexOf("setData($('message'), 'tone', action.tone)"), 'the bold line is measured before its tone goes, or its words wrap on the way out');
  assert.ok(source.indexOf('[node, seenAt(node)]') > 0 && source.indexOf('[node, seenAt(node)]') < source.indexOf('node.remove();'));
});

test('the last hint is measured before its line is hidden, so it leaves at its own size', () => {
  const hud = readFileSync(new URL('../src/hud.js', import.meta.url), 'utf8');
  assert.ok(hud.indexOf('actionLine.show(') < hud.indexOf("setHidden($('action')"));
});

test('every other line that asked for something slides away once answered, or when its time is up', () => {
  const asks = { tone: 'do', parts: [{ b: 'Close the doors' }, { key: 'X', control: 'close' }] };
  const tells = { tone: 'info', parts: [{ b: 'Doors closing' }] };
  assert.deepEqual(whatLeaves(asks, tells, new Set(['close'])), { whole: true, gone: [{ control: 'close', done: true }] });
  assert.deepEqual(whatLeaves(asks, null, new Set()), { whole: true, gone: [{ control: 'close', done: false }] });
  assert.deepEqual(whatLeaves(tells, null, new Set()), { whole: true, gone: [{ control: null, done: false }] }, 'read, and gone');
  assert.equal(whatLeaves(tells, asks, new Set()), null, 'a request does not wait');
  assert.equal(whatLeaves(asks, { ...asks, parts: [{ b: 'Brake' }] }, new Set()), null, 'nor one after another');
  assert.equal(whatLeaves({ tone: 'alarm', parts: [] }, tells, new Set()), null);
});
