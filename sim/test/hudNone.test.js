// The HUD set to None leaves nothing of it on screen. H brings it back, and the
// choice is kept between visits like the other settings. Every press of H changes the picture.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SETTINGS, loadSettings, saveSettings } from '../src/ui/settings.js';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../src/hud.css', import.meta.url), 'utf8');
const hudSource = readFileSync(new URL('../src/hud.js', import.meta.url), 'utf8');

test('None is the last of the HUD choices, so H goes from it back to Full', () => {
  const { options } = SETTINGS.hudLevel;
  assert.deepEqual(options, ['full', 'off', 'none']);
  assert.equal(options[(options.indexOf('none') + 1) % options.length], 'full');
});

test('None is one more button of the same HUD choice in Settings, not a dropdown', () => {
  assert.match(page, /<label><input type="radio" name="hudLevel" value="none" data-setting="hudLevel" \/>None<\/label>/);
});

test('None hides the panels, the buttons and the caption for changing ends, and says how to get them back', () => {
  assert.match(hudSource, /setHidden\(\$\('hud-bar'\), level === 'none'\)/);
  assert.match(hudSource, /setHidden\(\$\('hud'\), bare \|\| !begun\)/);
  assert.match(css, /body:has\(#hud\[data-level='none'\]\) :is\(#change-ends, #caption\)\s*\{\s*display: none;/);
  assert.match(page, /<p id="hud-off" hidden><span id="hud-off-what">HUD off\.<\/span> <kbd>H<\/kbd> <span id="hud-off-next">/);
  assert.match(hudSource, /level === 'none' \? 'turns the HUD on\.' : 'hides the buttons too\.'/, 'the note says what the next press does');
});

test('None is kept between visits', () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) };
  saveSettings(storage, { ...loadSettings(storage), hudLevel: 'none' });
  assert.equal(loadSettings(storage).hudLevel, 'none');
});

test('every press of H changes what is seen: Full has the panels, Off only the buttons, None nothing', () => {
  // Simple hid only the door buttons and an open timetable. Between stations neither shows, so H went from Full to the same picture.
  const shown = (level) => `${level === 'full' ? 'panels' : ''} ${level === 'none' ? '' : 'buttons'}`; // hud.js updateLevel, as the test above reads it
  const { options } = SETTINGS.hudLevel;
  assert.equal(new Set(options.map(shown)).size, options.length);
  assert.ok(!/data-level='simple'/.test(css) && !/value="simple"/.test(page), 'Simple is gone from the styles and from Settings');
  assert.match(readFileSync(new URL('../src/ui/input.js', import.meta.url), 'utf8'), /what: 'HUD: full, off or none'/);
});

test('a player who had saved Simple gets the full HUD, and keeps the other settings', () => {
  const saved = { getItem: () => JSON.stringify({ answeredFirst: true, hudLevel: 'simple', units: 'metric' }) };
  assert.equal(loadSettings(saved).hudLevel, 'full');
  assert.equal(loadSettings(saved).units, 'metric');
});
