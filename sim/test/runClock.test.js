// The time the run is driven through: real time while driving, none while paused or while the picture is lost (src/runClock.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createRunClock } from '../src/runClock.js';

const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');

test('the run keeps to real time, over a gap too, up to the longest it catches up on', () => {
  const clock = createRunClock(0, 600);
  assert.equal(clock.advance(100, 0), 0.1);
  assert.equal(clock.advance(60_100, 0), 60);
  assert.equal(clock.advance(60_090, 0), 0, 'a frame timed before the last tick');
  assert.equal(clock.advance(10_000_000, 0), 600);
});

test('time spent paused is never driven, even when the computer slept and Resume came before the first new tick', () => {
  const clock = createRunClock(0, 600);
  clock.advance(1000, 0);
  // Paused at 1.1 s with no tick after it, asleep for five minutes, resumed at 301 s: the next tick sees only "driving".
  assert.equal(clock.advance(301_016, 301_000), 0.016);
  assert.equal(clock.advance(302_000, null), 0, 'paused');
  assert.equal(clock.advance(303_000, 302_500), 0.5);
});

test('the train stands still from the loss of the picture until the scenery is back, whatever the player presses meanwhile', () => {
  const clock = createRunClock(0, 600);
  clock.advance(1000, 0);
  clock.hold();
  assert.equal(clock.advance(2000, 0), 0);
  assert.equal(clock.advance(3000, 2500), 0, 'Pause and Resume pressed while the picture is black');
  clock.release(9000); // asleep in between: no tick since 3 s
  assert.equal(clock.advance(9016, 2500), 0.016);
});

test('game.js holds the run from the loss of the picture and lets it go once the scenery is back', () => {
  const game = read('game.js');
  const lost = game.slice(game.indexOf("'webglcontextlost'"));
  assert.match(lost, /runClock\.hold\(\)/);
  const again = game.slice(game.indexOf('models.fetchAgain('), game.indexOf('environment.restore()'));
  assert.match(again, /runClock\.release\(performance\.now\(\)\)/);
  assert.match(again, /runClock\.hold\(\)[\s\S]*LINE_STUCK_WORDS[\s\S]*models\.tryNow\(\)/, 'and holds it, with Try again, while line it needs is missing');
  assert.match(read('ui/menus.js'), /get drivingSince\(\)/);
});

test('a start that fails after the loading screen is told to the player too', () => {
  assert.match(read('game.js'), /return menus\.begin\(/);
});
