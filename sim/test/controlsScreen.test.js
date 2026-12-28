// Checks that every control has a place on the Controls screen. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { AT_A_GLANCE, GROUPS, glanceRow } from '../src/ui/controlsScreen.js';
import { BINDINGS } from '../src/ui/input.js';

test('every control is in one of the groups, with a word short enough for its key', () => {
  const ids = new Set(GROUPS.map((group) => group.id));
  for (const { action, group, cap } of BINDINGS) {
    assert.ok(ids.has(group), `${action} has no group`);
    if (group !== 'test') assert.ok(cap.length > 0 && cap.length <= 15, `${action}: "${cap}"`);
  }
});

test('the keys for testing are off the keyboard picture, and last in the list', () => {
  const testing = BINDINGS.filter(({ group }) => group === 'test');
  assert.deepEqual(testing.flatMap(({ keyNames }) => keyNames).sort(), ['F']);
  assert.ok(testing.every(({ cap }) => !cap));
  assert.equal(GROUPS.at(-1).id, 'test');
});

test('no key does two things', () => {
  const keys = BINDINGS.flatMap((binding) => binding.keys);
  assert.equal(new Set(keys).size, keys.length);
});

test('the ? page is the controls at a glance: four groups, each control with its keys and gamepad buttons, and nothing drawn over the picture', () => {
  assert.deepEqual(AT_A_GLANCE.map(({ name }) => name), ['Drive', 'Doors', 'Look', 'Maps and menus']);
  for (const { actions } of AT_A_GLANCE) {
    for (const action of actions) assert.ok(BINDINGS.find((binding) => binding.action === action)?.keyNames.length, action);
  }
  for (const needed of ['powerUp', 'brakeUp', 'emergency', 'toggleMode', 'openDoors', 'closeDoors', 'look', 'nextView', 'pause']) {
    assert.ok(AT_A_GLANCE.some(({ actions }) => actions.includes(needed)), needed);
  }
  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const page = html.slice(html.indexOf('<section id="legend"'), html.indexOf('</section>', html.indexOf('<section id="legend"')));
  assert.match(page, /aria-labelledby="legend-heading"/);
  assert.match(page, /<h2 id="legend-heading">Controls<\/h2>/);
  assert.match(page, /<div id="legend-groups" class="help-groups"><\/div>/);
  assert.doesNotMatch(page, /help-lines|help-labels/, 'no labels and no lines over the picture');
  const css = readFileSync(new URL('../src/ui/hudHelp.css', import.meta.url), 'utf8');
  assert.match(css, /body:has\(#legend:not\(\[hidden\]\)\) #menu-veil \{\s*backdrop-filter: none;/, 'no blur behind it');
});

test('the ? sheet names what each control does, keeps Look around short, and marks where the gamepad has no button', () => {
  assert.equal(glanceRow('toggleMode').label, 'Who drives');
  assert.equal(glanceRow('nextSpot').label, 'Next camera spot');
  assert.equal(glanceRow('toggleHud').label, 'Hide the display');
  assert.deepEqual(glanceRow('look').keys, [['Drag'], ['←', '→']]);
  assert.equal(glanceRow('toggleLineMap').pad, null);
  assert.equal(glanceRow('powerUp').pad, 'RT or D-pad up');
});

test('the Controls screen lists the zoom, on the wheel and on the gamepad', () => {
  const zoom = BINDINGS.find(({ action }) => action === 'zoomView');
  assert.deepEqual([zoom?.group, zoom?.keyNames, zoom?.padNames], ['look', ['Mouse wheel'], ['RB', 'LB']]);
  assert.deepEqual([zoom.keys, zoom.pad], [[], []], 'the wheel and the held buttons are read on their own');
});
