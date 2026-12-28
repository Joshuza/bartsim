// One class, still-ui, stills everything in the menus and the HUD: Settings > Interface animation off sets it, and a
// system that asks for less motion does. Windows asks for it with "Animation effects" off, which is no wish of the
// player about this game (src/ui/lessMotion.js).
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { lessMotion } from '../src/ui/lessMotion.js';

const SRC = new URL('../src/', import.meta.url);
const UI = new URL('ui/', SRC);
const read = (name) => readFileSync(new URL(name, UI), 'utf8');

const BROWSERS = {
  windows: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0',
  mac: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36',
};

test('less motion follows the system, but for Windows, where it only means that animation effects are off', () => {
  const asks = (userAgent, matches) => {
    globalThis.window = { matchMedia: () => ({ matches }) };
    Object.defineProperty(globalThis, 'navigator', { value: { userAgent }, configurable: true });
    return lessMotion();
  };
  assert.equal(asks(BROWSERS.mac, true), true);
  assert.equal(asks(BROWSERS.mac, false), false);
  assert.equal(asks(BROWSERS.windows, true), false);
  assert.equal(asks(BROWSERS.windows, false), false);
});

test('nothing asks the system by itself: scripts go through lessMotion.js, and styles by the class', () => {
  for (const name of readdirSync(SRC, { recursive: true }).filter((file) => /\.(css|js)$/.test(file) && !file.endsWith('lessMotion.js'))) {
    assert.doesNotMatch(readFileSync(new URL(name, SRC), 'utf8'), /prefers-reduced-motion/, name);
  }
  assert.match(read('menus.js'), /toggle\('still-ui', !settings\.uiMotion \|\| lessMotion\(\)\)/);
});

test('a pick or card shrinks under the pointer at once with less motion, as a button goes down', () => {
  for (const name of readdirSync(UI).filter((file) => file.endsWith('.css'))) {
    for (const line of read(name).split('\n')) {
      if (!/^\s*transition\s*:/.test(line) || !/\bscale\b/.test(line)) continue;
      assert.match(line, /scale (var\(--|min\(\d+ms, var\(--press\)\))/, `${name}: ${line.trim()} keeps its time with Interface animation off`);
    }
  }
});
