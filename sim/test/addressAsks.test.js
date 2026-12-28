// A link gives the starting values, and what the player picks by hand wins over it, on this trip and the next (ui/addressAsks.js).
// Run with: npm test   (node --test)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { addressAsks, dropAsked } from '../src/ui/addressAsks.js';
import { addressSettings, defaultSettings, withSetting } from '../src/ui/settings.js';

const LINK = 'line=red&from=Ashby&train=legacy_c&cars=6&weather=rain&time=17:45&mode=auto&limits=1&people=0&grade=0.6';

test('a link starts Play with everything it asks for', () => {
  const asked = addressAsks(new URLSearchParams(LINK));
  assert.deepEqual(asked, { train: 'legacy', cars: '6', weather: 'rain', serviceTime: '17:30', operation: 'auto', limits: true, people: false, gradeStrength: 0.6, grade: true });
  const shown = addressSettings(asked).over(defaultSettings());
  for (const [key, value] of Object.entries(asked)) assert.equal(shown[key], value, `Play shows the link's ${key}`);
});

test('a value picked by hand is gone from the address, and the rest of the link still holds', () => {
  for (const [setting, value, part] of [['train', 'fotf', 'train'], ['cars', '10', 'cars'], ['weather', 'clear', 'weather'], ['serviceTime', '10:00', 'time'], ['operation', 'semi', 'mode'], ['limits', false, 'limits'], ['people', true, 'people'], ['grade', false, 'grade'], ['gradeStrength', 0.2, 'grade']]) {
    const params = new URLSearchParams(LINK);
    const address = addressSettings(addressAsks(params));
    address.playerPicked(setting);
    assert.equal(dropAsked(params, setting), true);
    assert.equal(address.over(withSetting(defaultSettings(), setting, value))[setting], value);
    const left = new URLSearchParams(LINK);
    left.delete(part);
    assert.equal(params.toString(), left.toString(), setting);
    assert.ok(!(setting in addressAsks(new URLSearchParams(params))), `${setting} does not come back when the page loads again`);
  }
});

test('an unknown value counts as not there, so the player keeps what they had saved', () => {
  const params = new URLSearchParams('from=Ashby&train=monorail&cars=99&weather=snow&time=late&mode=fast&phone=test&s=9500');
  const saved = { ...defaultSettings(), train: 'legacy', cars: '10', weather: 'fog' };
  assert.deepEqual(addressSettings(addressAsks(params)).over(saved), saved);
  assert.equal(params.toString(), 'from=Ashby&phone=test&s=9500', 'and the parts that are no settings stay');
  assert.deepEqual(addressAsks(new URLSearchParams('train=toString')), {});
});

test('changing a setting the address says nothing about leaves the address alone', () => {
  const params = new URLSearchParams('play=1&from=Ashby');
  assert.equal(dropAsked(params, 'units'), false);
  assert.equal(dropAsked(params, 'cars'), false);
  assert.equal(dropAsked(params, 'toString'), false);
  assert.equal(params.toString(), 'play=1&from=Ashby');
});

test('the menus tell the page every change made by hand', () => {
  const menus = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
  assert.match(menus, /address\.playerPicked\(key\);\n\s+playerPicked\(key\);/);
  assert.match(readFileSync(new URL('../src/main.js', import.meta.url), 'utf8'), /overrides: addressAsks\(params\), playerPicked/);
});
