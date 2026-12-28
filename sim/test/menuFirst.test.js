// The menu comes first: it needs no three.js, nothing in 3D is fetched before Drive, and the loading bar
// only counts once the trip's sizes are known.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

test('nothing of the 3D world is fetched until the player presses Drive', () => {
  const main = readFileSync(new URL('../src/main.js', import.meta.url), 'utf8');
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  const beforeDrive = main.slice(main.indexOf('async function start()'), main.indexOf('await menus.waitForDrive()'));
  assert.ok(beforeDrive.includes('loadGame()'), 'the code comes in behind the menu');
  assert.doesNotMatch(beforeDrive, /\bloaded\.\w|startGame/, 'and none of it is asked to load anything');
  assert.deepEqual([...game.matchAll(/^export (?:async )?(?:function|const) (\w+)/gm)].map((m) => m[1]), ['startGame'], 'the game has one way in');
});

test('the menu does not wait for three.js', () => {
  const seen = new Set();
  const visit = (url) => {
    if (seen.has(url.href)) return;
    seen.add(url.href);
    for (const [, from] of readFileSync(url, 'utf8').matchAll(/^(?:import|export)[^'"\n]*?from '([^']+)'/gm)) {
      assert.ok(from.startsWith('.'), `${url.pathname.split('/src/')[1]} imports ${from}`);
      visit(new URL(from, url));
    }
  };
  visit(new URL('../src/main.js', import.meta.url));
  assert.ok(![...seen].some((href) => href.endsWith('/game.js')));
});

/** Just enough of a page for createLoading. */
function fakePage() {
  const elements = {};
  const element = () => ({ textContent: '', style: { setProperty() {} }, classList: { add() {}, remove() {} } });
  return { getElementById: (id) => (elements[id] ??= element()) };
}

test('the bar starts counting when it is opened, so parts already in cannot push it ahead', async () => {
  globalThis.document = fakePage();
  const { createLoading } = await import('../src/ui/loading.js');
  const loading = createLoading();
  const percent = () => globalThis.document.getElementById('loading-percent').textContent;
  const early = loading.task('the simulator');
  early.progress(10, 10);
  early.done(); // everything known so far is in: that is not 100 % of the trip
  assert.equal(percent(), '0%');
  const trip = loading.task('the tunnels');
  trip.progress(0, 90);
  loading.open();
  assert.equal(percent(), '10%');
  trip.progress(45, 90);
  assert.equal(percent(), '55%');
  trip.done();
  await loading.idle();
  assert.equal(percent(), '100%');
  loading.close(); // its facts stop changing
  delete globalThis.document;
});
