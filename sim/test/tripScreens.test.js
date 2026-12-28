// The trip screens: no note of the line's hours on the time step, the
// picks click and show their press, and the first ride's two questions on one screen that a click only selects on.
// How they behave in a browser.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const page = read('../index.html');

test('the time step says nothing of the line\'s hours: every time can be picked', () => {
  assert.ok(!page.includes('trip-hours'));
  assert.ok(!read('../src/ui/tripPicker.js').includes('Extra trains'));
});

test('a pick of time, cars or weather clicks as the buttons do, and shows its press', () => {
  assert.match(read('../src/ui/uiSound.js'), /const PRESSABLE = '[^']*label:has\(> input\[type="radio"\]\)/, 'every choice drawn as a label round a radio');
  assert.match(read('../src/ui/uiSound.js'), /const PRESSABLE = '[^']*#trip-from, label:has\(> input\[type="checkbox"\]\)/, 'the start station from the keys, and the check boxes of the settings');
  assert.match(read('../src/ui/tripPicker.js'), /pressed = \(\) => \$\('trip-from'\)\.click\(\)/, 'Enter on the start station is a press like any other');
  assert.match(read('../src/ui/menus.js'), /querySelector\(`button\[data-step="\$\{by\}"\]`\)\.click\(\)/, 'the arrow keys press the stepper\'s own arrows');
  // A press from the keys is a click of detail 0 (UI Events), and plays the whole switch even just after a mouse press.
  assert.match(read('../src/ui/uiSound.js'), /event\.detail > 0 && now - pointerDownAt/, 'a key press is told from a mouse press by the click itself');
  const css = read('../src/ui/play.css');
  assert.match(css, /:is\(\.trip-times, \.trip-pick\) label:active[^{]*\{[^}]*scale:/, 'pressed');
  assert.match(css, /:is\(\.trip-times, \.trip-pick\) label:has\(input:checked\)[^{]*\{[^}]*animation:/, 'picked');
});

test('the first ride asks both questions on one screen, with Back and Start, and no second screen', () => {
  assert.ok(!page.includes('id="operation"'), 'who drives has no screen of its own');
  const screen = read('../src/ui/qualityScreen.js');
  assert.match(screen, /question\('first-quality', 'Graphics quality'/);
  assert.match(screen, /question\('first-operation', 'Who drives\?'/);
  assert.match(screen, /type: 'radio'/, 'a click selects; it does not go on');
  assert.match(screen, /textContent: 'Start'/);
  assert.match(screen, /'Back'/);
  const menus = read('../src/ui/menus.js');
  assert.ok(!/'operation'\]/.test(menus) && !menus.includes("open('operation')"), 'no second step');
});

test('the departure time step keeps Drive on screen in a window 720 px tall', () => {
  const sizes = read('../src/ui/screenSizes.css');
  const low = sizes.match(/@media \(max-height: 760px\) \{([\s\S]*?)\n\}/)?.[1] ?? '';
  assert.match(low, /\.trip\[data-asks='time'\][^{]*\{[^}]*--sky: 30px/, 'a lower time strip');
  assert.match(low, /\.trip\[data-asks='time'\] button\.drive \{[^}]*min-height: 56px/, 'Drive as in a low window');
  const lower = sizes.match(/@media \(max-height: 700px\) \{([\s\S]*?)\n\}/)?.[1] ?? '';
  assert.match(lower, /\.trip\[data-asks='time'\] \{[^}]*padding-block: 14px 16px/, 'under 700 px the panel keeps a low window\'s margins');
});

test('Enter on a train goes on, and on a time, the cars or the weather leads to Drive without starting', () => {
  const picker = read('../src/ui/tripPicker.js');
  assert.match(picker, /event\.key !== 'Enter' \|\| event\.target\.type !== 'radio'/, 'heard on every choice of the Play screen');
  assert.match(picker, /now\.step === 'train'\) answerControl\(\)\.click\(\);\s*else answerControl\(\)\.focus\(/);
});

test('the start step takes the arrows wherever the focus is on the Play screen, and the d-pad too', () => {
  const picker = read('../src/ui/tripPicker.js');
  const taken = picker.match(/window\.addEventListener\('keydown', \(event\) => \{\n    if \(!startTakesArrows\(event\)\) return;[\s\S]*?\}, true\);/)?.[0] ?? '';
  assert.ok(taken, 'one listener for the whole window, before the menus move the focus (input.js)');
  assert.match(taken, /arrowStep\(event\.key, at, \(k\) => map\.placeAt\(stops\[k\]\?\.code\), lastArrow\?\.at === at \? lastArrow : null\)/, 'pressed again where it went, a key walks on (trip.js arrowStep)');
  assert.match(taken, /if \(!by && !event\.key\.startsWith\('Arrow'\)\) return;/, 'an arrow that stops at a turn or an end is still taken, so the focus does not wander');
  assert.match(taken, /event\.stopPropagation\(\)/, 'so the focus stays where it was taken');
  assert.match(picker, /const startTakesArrows = \(event\) =>[^\n]*now\.step === 'start'/);
  const input = read('../src/ui/input.js');
  assert.match(input, /dispatchEvent\(new KeyboardEvent\('keydown', \{ key: pressed\(PAD\.DOWN\) \? 'ArrowDown' : 'ArrowUp', bubbles: true, cancelable: true \}\)\)/, 'the d-pad\'s up and down are offered to the screen first');
  assert.match(read('../src/ui/playMap.js'), /placeAt: \(code\) =>/, 'the map tells where a station is drawn');
});

test('the arrows pan the BART map while it is open over the Play screen, and leave the station behind it alone', () => {
  const picker = read('../src/ui/tripPicker.js');
  const source = picker.match(/const startTakesArrows = ([\s\S]*?);(?: \/\/[^\n]*)?\n/)[1];
  const body = {};
  const screens = { play: { hidden: false, contains: () => false }, trip: { dataset: { state: 'ready' } }, 'network-map': { hidden: true } };
  const takes = new Function('$', 'now', 'stops', 'document', `return ${source}`)((id) => screens[id] ?? null, { step: 'start' }, ['one'], { body });
  assert.equal(takes({ target: body }), true, 'the map closed');
  screens['network-map'].hidden = false;
  assert.equal(takes({ target: body }), false, 'the map open, after a click or a drag on it');
  delete screens['network-map'];
  assert.equal(takes({ target: body }), true, 'the map not made yet');
});

test('the other lines are drawn dark under the Red Line before any trip, and the note keeps clear of lines and names', () => {
  const map = read('../src/ui/playMap.js');
  assert.match(map, /const drawn = \[\.\.\.layout\.bands\.filter\(\(b\) => b\.line !== line\), \.\.\.layout\.bands\.filter\(\(b\) => b\.line === line\)\]/, 'the Red Line on top');
  assert.match(map, /lit \? \(ours \? FADED : DIM\) : ours \? 1 : OTHER/, 'the others dark at rest');
  assert.match(map, /element\.classList\.toggle\('dim', k === -1\)/, 'their names dim at rest');
  assert.match(map, /COLOURS\.tickDim\);/, 'their ticks dim at rest');
  assert.match(map, /function placeNote\(\)/);
  assert.match(map, /layout\.bands\.some\(\(band\) => band\.points\.some\(/, 'hidden where a line would run under it');
  assert.match(read('../src/ui/play.css'), /\.play-note\.placed \{\s*visibility: visible;/, 'unseen until placed');
});

test('a mouse lying still on the map points at nothing new when the map moves under it, so Enter takes the way the keys chose', () => {
  const map = read('../src/ui/playMap.js');
  const moved = map.match(/host\.addEventListener\('pointermove', \(event\) => \{\n([\s\S]*?)\n  \}\);/)?.[1] ?? '';
  assert.match(moved, /if \(!held\) return event\.pointerType === 'mouse' && \(event\.movementX \|\| event\.movementY\) && point\(under\(event\)\);/, 'only a mouse that moves points, as on the menus (menus.js HOVER_TAKES_FOCUS_PX)');
});

test('a way still loading can be chosen, and is taken once it comes, unless another is chosen first', () => {
  const picker = read('../src/ui/tripPicker.js');
  assert.ok(!/button\.disabled = missing/.test(picker), 'not disabled: the keys and the d-pad stop on it, so Enter is not left on the other way');
  assert.match(picker, /button\.setAttribute\('aria-disabled', String\(loading\)\)/);
  assert.match(picker, /if \(loading\) \{\n\s*waitingWay = direction\.id;/, 'a press on it waits for it');
  assert.match(picker, /if \(waitingWay && now\.step === 'way' && directions\.some\(\(\{ id \}\) => id === waitingWay\)\) act\(\{ way: waitingWay \}\);/, 'and takes it once it comes');
  assert.match(picker, /function act\(what\) \{\n    waitingWay = null; \/\/ the last press wins/, 'the last press wins');
});

test('a station that becomes pickable after the map is drawn is laid out again at its new size, so its name clears its mark', () => {
  const map = read('../src/ui/playMap.js');
  const load = map.match(/function load\(codes\) \{\n([\s\S]*?)\n  \}\n/)?.[1] ?? '';
  assert.match(load, /name\.classList\.toggle\('other', !stops\.includes\(code\)\);\n    \}\n    resize\(\);/, 'Richmond comes with the south line, often after the map: as a Red Line name it is larger, and was left where its smaller name went');
});
