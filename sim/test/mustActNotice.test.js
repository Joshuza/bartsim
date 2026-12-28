// A note the player must act on, such as Try again while the train waits for the line, shows at every HUD level.
// Ordinary HUD parts, and a note that only tells, stay hidden with the HUD off.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { afterEach, beforeEach, test } from 'node:test';
import { hideNotice, showNotice, showPassingNotice } from '../src/ui/notice.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const hud = read('../src/hud.js');
const css = read('../src/hud.css');
const realDocument = globalThis.document;
let notice;

beforeEach((t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  notice = { hidden: true, textContent: '', dataset: {}, buttons: [], append(button) { this.buttons.push(button); } };
  globalThis.document = { getElementById: () => notice, createElement: () => ({ addEventListener() {} }) };
});
afterEach(() => (globalThis.document = realDocument));

test('with the HUD off the notice stands outside it, and goes back with the HUD', () => {
  assert.match(hud, /const noticeHome = bare && begun \? document\.body : \$\('top-left'\);/);
  assert.match(css, /body > #notice \{/);
  assert.match(css, /body > #notice\[data-passing\][^{]*\{\s*display: none;/);
  assert.match(read('../src/ui/menus.js'), /for \(const id of \['hud', 'hud-bar', 'notice'\]\) \$\(id\)\.inert = Boolean\(top\);/);
});

test('a passing note goes by itself', (t) => {
  showPassingNotice('Live: Rain', 6000);
  assert.equal(notice.hidden, false);
  assert.ok('passing' in notice.dataset);
  t.mock.timers.tick(6000);
  assert.equal(notice.hidden, true);
});

test('a passing note never covers or takes down one the player must act on', (t) => {
  showPassingNotice('Live: Rain', 6000);
  showNotice('The train waits.', () => {});
  t.mock.timers.tick(6000);
  assert.deepEqual([notice.hidden, notice.textContent, 'passing' in notice.dataset], [false, 'The train waits.', false]);
  showPassingNotice('Live: Rain', 6000);
  assert.equal(notice.textContent, 'The train waits.');
  t.mock.timers.tick(6000);
  assert.equal(notice.hidden, false);
  hideNotice();
  assert.equal(notice.hidden, true);
});
