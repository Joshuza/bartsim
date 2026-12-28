// A stranger's first visit: every way of picking a start leads to a
// station the panel names, the name shown, spoken and taken is one, and a map that did not load leaves a list.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const page = read('../index.html');
const picker = read('../src/ui/tripPicker.js');

test('Enter with no station named names one first; it never takes a station nobody was shown', () => {
  const take = picker.match(/const take = \(\) => \{([\s\S]*?)\n  \};/)?.[1] ?? '';
  assert.match(take, /if \(shown === null\) return stepTo\(/, 'nothing named: show one, take nothing');
  assert.match(take, /act\(\{ start: shown \}\)/, 'takes the station named');
});

test('the station the pointer rests on becomes the one named, spoken and taken', () => {
  assert.ok(!picker.includes('rested ?? shown'), 'no preview apart from the station named');
  assert.match(picker, /restTimer = setTimeout\(\(\) => \{\s*if \(pointed !== null\) shown = pointed;/);
});

test('a map that did not load leaves a list of the stations and Reload map', () => {
  const failed = page.match(/<div id="play-map-failed"[\s\S]*?<\/div>/)?.[0] ?? '';
  assert.match(failed, /The map did not load\. Choose a station from the list\./);
  assert.match(failed, /<ol id="play-map-list"/);
  assert.match(failed, />Reload map</);
  assert.match(picker, /\$\('play-map-list'\)\.replaceChildren\(/, 'filled with the line\'s stations');
});

test('Start here confirms the station named with a mouse too when there is no map', () => {
  assert.match(picker, /\$\('trip-take'\)\.hidden = !\(now\.step === 'start' && station !== null && \(\$\('trip'\)\.classList\.contains\('by-touch'\) \|\| \$\('trip'\)\.dataset\.map === 'failed'\)\)/);
  assert.match(picker, /\$\('trip-take'\)\.textContent = `Start at \$\{/);
});

test('Choose another trip leads to Play with the trip taken out of the address, settings kept', async () => {
  const { chooseTripAddress } = await import('../src/ui/notice.js');
  assert.equal(chooseTripAddress({ pathname: '/bartsim/', search: '?play=1&line=red&from=Powell&settings=%7B%22cars%22%3A10%7D' }), '/bartsim/?settings=%7B%22cars%22%3A10%7D#play');
  assert.equal(chooseTripAddress({ pathname: '/bartsim/', search: '?s=900' }), '/bartsim/#play');
  assert.match(read('../src/ui/menus.js'), /if \(!skipTitle && asksForPlay\(\)\) stack\.push\('play'\);/, 'the address opens Play over the title, so Back reaches the title');
});

test('loading that stalls offers Reload page and Choose another trip, and says so aloud', () => {
  const slow = page.match(/<p id="loading-slow"[\s\S]*?<\/p>/)?.[0] ?? '';
  assert.match(slow, /Loading is taking longer than usual\. You can wait or reload the page\./);
  assert.match(slow, /data-reload>Reload page</);
  assert.match(slow, /data-choose>Choose another trip</);
  const loading = read('../src/ui/loading.js');
  assert.match(loading, /chooseAnotherTrip\(\)/);
  assert.match(loading, /say\('Loading is taking longer than usual\.'\)/);
});

test('a launch that fails says plainly what went wrong, keeps the details behind Show details, and leads elsewhere', async () => {
  const { cannotStartWords } = await import('../src/ui/notice.js');
  assert.equal(cannotStartWords(new Error('The line did not load.')), 'The train or route could not load. Check your connection and try again.');
  assert.equal(cannotStartWords(new TypeError('x is undefined')), 'The game could not start. Try reloading the page or opening it in another browser.');
  assert.match(cannotStartWords(new Error('THREE.WebGLRenderer: Error creating WebGL context.')), /Turn on hardware acceleration/);
  const notice = read('../src/ui/notice.js');
  assert.match(notice, /textContent: 'Show details'/);
  assert.match(notice, /button\('Choose another trip', chooseAnotherTrip\)/);
});

test('a part that did not load is still said once the loading is over', async () => {
  const elements = {};
  globalThis.document = { getElementById: (id) => (elements[id] ??= { textContent: '', style: { setProperty() {} }, classList: { add() {}, remove() {} } }) };
  const error = console.error;
  console.error = () => {};
  try {
    const { createLoading } = await import('../src/ui/loading.js');
    const loading = createLoading();
    loading.open();
    loading.task('the sounds').fail(new Error('gone'));
    loading.close();
    assert.equal(elements['loading-said'].textContent, 'Ready. The sounds did not load.');
  } finally {
    console.error = error;
    delete globalThis.document;
  }
});

test('the map says only the Red Line is playable, once, and Direction says the ride goes to the end of the line', () => {
  assert.match(page, /<p id="play-note" class="play-note">The Red Line is currently playable\. Remaining stations are under development\.<\/p>/);
  assert.ok(!page.includes('Only the Red Line is playable'), 'said once, on the map');
  const way = page.match(/<div class="trip-step" data-step="way"[\s\S]*?id="trip-ways"/)?.[0] ?? '';
  assert.match(way, /Your trip ends at the last station\./);
});

test('the main menu drives the last trip again and the picker uses the previous trip, each named for what it does', () => {
  assert.match(page, /id="last-trip-button" type="button" hidden><strong>Drive again<\/strong>/);
  assert.match(page, /id="trip-again-label">Use previous trip</);
});

test('the time step promises no real departure, and the crowd is an estimate', () => {
  assert.match(page, /id="trip-times-label">Preferred time</);
  assert.match(page, /<dt>Departure in the game<\/dt>/);
  assert.match(picker, /'Few or no passengers expected'/);
  assert.match(picker, /`Estimated crowd at the start: about \$\{count\} people`/);
  assert.match(read('../src/ui/hudHelp.js'), /Open it for the times at the next stations on this trip/);
});

test('Enter on a first ride choice moves on to the next question or to Start, and never starts by itself', () => {
  const screen = read('../src/ui/qualityScreen.js');
  assert.ok(!/event\.target\.type !== 'radio'\) return;\s*event\.preventDefault\(\);\s*start\.click\(\);/.test(screen), 'Enter on a choice no longer starts');
  assert.match(screen, /Use Up and Down to move between settings\. Use Left and Right to change a choice\./);
});

test('a slight move of the mouse does not take the focus from the keys', () => {
  assert.match(read('../src/ui/menus.js'), /movedSinceKey \+= Math\.abs\(event\.movementX\) \+ Math\.abs\(event\.movementY\)\) < HOVER_TAKES_FOCUS_PX/);
});

test('Help opens the controls at a glance, and Tab still explains the next stop panel', () => {
  assert.match(page, /<h2 id="legend-heading">Controls<\/h2>/);
  assert.ok(!read('../src/ui/input.js').includes('HUD guide') && !read('../src/ui/hudHelp.js').includes('HUD guide'));
  assert.doesNotMatch(read('../src/ui/input.js'), /legend: '/, 'the ? page lists the controls by group, not by a line of its own');
  assert.match(read('../src/ui/hudHelp.js'), /Click it, or reach it with Tab and press Enter\./);
});

test('a slow load shows one message about it: the line under the bar gives way to the offer to reload', () => {
  assert.match(read('../src/ui/loading.js'), /if \(busy && !busy\.share && lineSilent\(\) && slow\.hidden\) now\.textContent = 'The connection has stopped\. Trying again\.';/);
});

test('the first Semi ride says that the train starts by itself as the doors close', async () => {
  const { createFirstDrive } = await import('../src/ui/firstDrive.js');
  const run = { train: { handle: 0, effort: 0, v: 0 }, mode: 'semi', operation: 'semi', held: true, canCloseDoors: true, phase: 'stopped', results: [], doors: 'open' };
  const line = createFirstDrive()(run, 0.1, (control) => ({ key: control }));
  assert.deepEqual(line.parts, [{ key: 'look' }, 'to look around', { row: true }, { key: 'nextView' }, 'to change the view', { row: true }, { key: 'close' }, 'when you are ready to go']);
  const coach = read('../src/ui/coach.js');
  assert.match(coach, /'Wait for the train to start\.'/, 'while the doors close');
  assert.match(coach, /'The doors are open\. Close them when it is over\.'/, 'at later stops: advice, not a lock');
});
