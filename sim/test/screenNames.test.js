// What a screen reader is told: the name of each screen as it opens, and the messages a player has to know of.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { BINDINGS } from '../src/ui/input.js';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const tagOf = (id) => page.match(new RegExp(`<[a-z0-9]+ [^>]*id="${id}"[^>]*>`))?.[0] ?? '';

test('every screen with a heading is named by it', () => {
  for (const id of ['pause', 'settings', 'controls', 'credits', 'results']) {
    const heading = tagOf(id).match(/aria-labelledby="([^"]+)"/)?.[1];
    assert.ok(heading, `${id} has no name`);
    assert.ok(tagOf(heading), `${heading} is not on the page`);
  }
});

test('both ways back to the main menu have its name, and a trip is called a trip', () => {
  for (const id of ['quit-button', 'results-title-button']) assert.match(page, new RegExp(`id="${id}"[^>]*>Main menu<`), id);
  assert.match(page, /id="restart-button"[^>]*>Restart the trip</);
  assert.equal(BINDINGS.find(({ action }) => action === 'restart').what, 'Restart the trip');
  assert.doesNotMatch(page, />[^<]*(title screen|previous route|the run\b|your ride|ride again)[^<]*</i);
});

test('the note that stays on screen and the reason the game cannot start are read out', () => {
  for (const id of ['notice', 'fatal']) assert.match(tagOf(id), /role="alert"/, id);
});
