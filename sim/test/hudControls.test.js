// The driving screen's controls: the line map's on/off in Settings, the BART map on the line map's
// corner, the view as a dropdown, the HUD's lever set by a click, and the whole next-stop sign opening the timetable.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HANDLE_NOTCHES } from '../src/config.js';
import { notchAtPoint } from '../src/ui/lever.js';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../src/hud.css', import.meta.url), 'utf8');
const hudSource = readFileSync(new URL('../src/hud.js', import.meta.url), 'utf8');

test('the line map is turned on and off in Settings only; its button has left the bar', () => {
  assert.ok(!page.includes('id="bar-map"'));
  assert.ok(/<input type="checkbox" data-setting="showLineMap"/.test(page), 'the Settings choice, kept between visits');
  assert.ok(page.includes('id="map-corner"'), 'the corner of the line map the BART map button sits on');
  assert.ok(/map-corner/.test(hudSource) && /bar-network-map/.test(hudSource), 'hud.js moves the button there, and back to the bar without the map');
});

test('the view is a dropdown of the four views, the one dropdown on the page', () => {
  const selects = page.match(/<select\b[^>]*>/g) ?? [];
  assert.equal(selects.length, 1, 'no dropdowns elsewhere');
  assert.match(selects[0], /id="bar-view"/);
  const options = [...page.matchAll(/<option value="(\w+)">/g)].map((m) => m[1]);
  assert.deepEqual(options, ['cab', 'outside', 'passenger', 'trackside']);
});

test('a click on the HUD lever is the notch under it: Coast in the middle, Power 5 at the top, Brake 5 at the bottom', () => {
  const height = 72; // two halves of five 6 px notches and the grip
  assert.equal(notchAtPoint(36, height), 0);
  assert.equal(notchAtPoint(0, height), HANDLE_NOTCHES);
  assert.equal(notchAtPoint(72, height), -HANDLE_NOTCHES);
  assert.equal(notchAtPoint(36 - 6, height), 1);
  assert.equal(notchAtPoint(36 + 6 * 3, height), -3);
  assert.equal(notchAtPoint(-40, height), HANDLE_NOTCHES, 'a drag past the end stays at the end');
  assert.equal(notchAtPoint(200, height), -HANDLE_NOTCHES);
});

test('in km/h the speed has room for three digits from the start, so nothing moves at 100; mph keeps its column', () => {
  assert.match(hudSource, /toggle\('metric', units === 'metric'\)/);
  assert.match(css, /\n\.instruments \{[^}]*grid-template-columns: var\(--speed-width, 50px\) 100px auto;/);
  assert.match(css, /#cluster\.metric \{\s*--speed-width: 71px;/);
});

test('the whole next-stop sign takes a click, not only its second row', () => {
  assert.match(css, /#next\s*\{[^}]*pointer-events:\s*auto/);
});

test('a layer fading out (the veil behind a menu) takes no clicks, so the HUD under it answers at once', () => {
  const screens = readFileSync(new URL('../src/ui/screens.css', import.meta.url), 'utf8');
  assert.match(screens, /\.layer:not\(\.on\)\s*\{[^}]*pointer-events:\s*none/);
});

test('the BART map button lines up with the bar: under Help, right edges flush, the bar\'s own gap, and the line map a row lower', () => {
  const buttonsCss = readFileSync(new URL('../src/ui/hudButtons.css', import.meta.url), 'utf8');
  const rule = (text, selector) => [...text.matchAll(new RegExp(`^${selector} \\{([^}]*)\\}`, 'gm'))].map((m) => m[1]).join('\n'); // every block of it
  const value = (block, property) => block.match(new RegExp(`(?:^|\\s)${property}:\\s*([^;]+);`))?.[1].trim();
  const [bar, corner, map] = [rule(buttonsCss, '#hud-bar'), rule(css, '#map-corner'), rule(css, '#route-map')];
  assert.ok(corner, 'a #map-corner rule');
  assert.equal(value(corner, 'right'), value(bar, 'right'), 'right edge flush with Help\'s');
  assert.equal(value(corner, 'zoom'), 'var(--hud-scale)', 'drawn at the bar\'s size');
  assert.equal(value(corner, 'top'), value(bar, 'top').replace(/\)$/, ' + var(--bar-height) + var(--space-2))'), 'one bar gap under the bar');
  assert.match(value(map, 'top'), /2 \* \(var\(--space-2\) \+ var\(--bar-height\)\)/, 'the line map starts under the button, so no name or band goes under it');
});

test('the sign and the action line under it stay at least 4 px apart at any HUD size', () => {
  const block = css.match(/^#top-left \{([^}]*)\}/m)[1];
  // hud-measure.mjs GAP_PX: at a small window the HUD scale takes 4 px down to 3 (1366x768, HUD size 1).
  assert.match(block, /gap: max\(var\(--space-1\), calc\(var\(--space-1\) \* var\(--hud-scale\)\)\);/);
});
