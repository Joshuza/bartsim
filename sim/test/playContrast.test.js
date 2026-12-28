// The Play screen's text can be read: the Red Line's names on the map and the panel's words pass WCAG's 4.5:1
// against what they stand on. The colours are read from play.css, so a change there is checked.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const css = readFileSync(new URL('../src/ui/play.css', import.meta.url), 'utf8');
const LAND = '#1d232a'; // ui/playMap.js COLOURS
const WATER = '#12324a';

/** The colour a custom property or a rule's `color` is set to in play.css. */
function colourOf(what) {
  const pattern = what.startsWith('--') ? new RegExp(`${what}:\\s*(#[0-9a-f]{6})`) : new RegExp(`${what.replace(/\./g, '\\.')}\\s*\\{[^}]*?color:\\s*(#[0-9a-f]{6})`);
  const found = css.match(pattern);
  assert.ok(found, `no colour for ${what} in play.css`);
  return found[1];
}

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

test('the Red Line names pass 4.5:1 on the land and the bay, the ones the trip misses too', () => {
  for (const name of ['#ffffff', colourOf('.play-name.off')]) {
    for (const ground of [LAND, WATER]) assert.ok(contrast(name, ground) >= 4.5, `${name} on ${ground}: ${contrast(name, ground).toFixed(2)}`);
  }
});

test('the panel text passes 4.5:1 on the panel', () => {
  const sheet = colourOf('--sheet');
  for (const ink of [colourOf('--soft'), colourOf('--label'), colourOf('.trip-steps')]) {
    assert.ok(contrast(ink, sheet) >= 4.5, `${ink} on ${sheet}: ${contrast(ink, sheet).toFixed(2)}`);
  }
});

test('the other lines’ names, before a trip dims them, pass 4.5:1 on the land', () => {
  const other = colourOf('.play-name.other');
  assert.ok(contrast(other, LAND) >= 4.5, `${other}: ${contrast(other, LAND).toFixed(2)}`);
});

test('the names a lit trip dims can still be read on the land and the bay', () => {
  const dim = colourOf('.play-name.dim');
  for (const ground of [LAND, WATER]) assert.ok(contrast(dim, ground) >= 4.5, `${dim} on ${ground}: ${contrast(dim, ground).toFixed(2)}`);
  assert.ok(contrast(dim, LAND) < contrast(colourOf('.play-name.other'), LAND), 'and are dimmer than before the trip');
});
