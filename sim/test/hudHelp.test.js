// Checks for the HUD's explanations (ui/hudHelp.js): every item has words. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HELP } from '../src/ui/hudHelp.js';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');

test('every explained item is on the page and says what it is in a full sentence', () => {
  for (const { id, name, text } of HELP) {
    assert.ok(html.includes(`id="${id}"`) || id === 'bar-network-map', `${id} is not in index.html`); // ui/networkMap.js adds that one
    assert.ok(name && /^[A-Z].*\.$/.test(text), id);
  }
});

test('every button and panel of the HUD is explained', () => {
  const bar = html.slice(html.indexOf('<nav id="hud-bar"'), html.indexOf('</nav>', html.indexOf('<nav id="hud-bar"')));
  const ids = [...bar.matchAll(/<(?:button|label) id="([^"]+)"/g)].map((m) => m[1]); // the view's dropdown is in a label
  assert.ok(ids.length >= 3);
  for (const id of ids) assert.ok(HELP.some((item) => item.id === id), `${id} has no explanation`);
});
