// What the keys and a gamepad move between in the menus (src/ui/input.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { besideOf, BINDINGS, controlFrom, createHeld, headingFrom, createInput, isStop, scrollsFirst, usablePads, stackedChoice } from '../src/ui/input.js';
import { creditElements } from '../src/ui/credits.js';

const control = { disabled: false, tabIndex: 0, offsetParent: {}, style: { visibility: 'visible' } };
globalThis.getComputedStyle ??= (el) => el.style;

test('left and right in the Credits go to the heading after or before the one at the line', () => {
  const tops = [-200, 96, 500];
  assert.equal(headingFrom(tops, 96, 1), 2);
  assert.equal(headingFrom(tops, 96, -1), 0);
  assert.equal(headingFrom(tops, 600, 1), -1); // nothing further on
  assert.equal(headingFrom([0, 30, 500], 500, -1), 0); // the part's own heading, not the one right under it
  assert.equal(headingFrom(tops, -200, -1), -1); // back to the top of the text
});

test('the keys and a gamepad stop at a control that is shown, can be pressed and is in the Tab order', () => {
  assert.equal(isStop(control), true);
  assert.equal(isStop({ ...control, disabled: true }), false);
  assert.equal(isStop({ ...control, offsetParent: null }), false, 'hidden');
  assert.equal(isStop({ ...control, style: { visibility: 'hidden' } }), false, 'a setting of a tab that is not chosen');
  assert.equal(isStop({ ...control, tabIndex: -1 }), false, 'the arrows beside the station name on Play');
});

test('a held handle key walks at one steady speed, and the horn sounds until its key comes up', () => {
  const calls = [];
  const held = createHeld({ powerUp: (walking) => calls.push(['power', walking]), horn: (down) => calls.push(['horn', down]) });
  held.press('KeyW', { action: 'powerUp', walk: true }, 0);
  held.step(0.2);
  assert.deepEqual(calls, [['power', false]], 'one notch for the press, none yet for holding it');
  for (let t = 0.2; t < 1; t += 1 / 60) held.step(t);
  const walked = calls.length - 1;
  assert.ok(walked >= 4 && walked <= 5, `${walked} more notches in the first second`);
  assert.ok(calls.slice(1).every(([, walking]) => walking === true));
  held.release('KeyW');
  held.step(5);
  assert.equal(calls.length, walked + 1, 'none after the key comes up');

  held.press('KeyQ', { action: 'horn', hold: true }, 6);
  held.step(9);
  held.releaseAll();
  held.releaseAll();
  assert.deepEqual(calls.slice(walked + 1), [['horn', true], ['horn', false]]);
});

test('a gamepad that goes away lets go of its own buttons and no others', () => {
  const calls = [];
  const held = createHeld({ powerUp: () => calls.push('power'), horn: (down) => calls.push(down) });
  held.press('pad 1 7', { action: 'powerUp', walk: true }, 0);
  held.press('pad 1 2', { action: 'horn', hold: true }, 0);
  held.press('pad 10 7', { action: 'powerUp', walk: true }, 0);
  held.releaseAll('pad 1 ');
  held.step(5);
  assert.deepEqual(calls, ['power', true, 'power', false, 'power'], 'the horn ends, and only the other pad walks the handle');
});

test('up and down scroll a screen that is there to be read, until there is no more of it that way', () => {
  const sheet = (scrollTop) => ({ scrollTop, clientHeight: 600, scrollHeight: 1800 });
  assert.equal(scrollsFirst(1, 1, sheet(0)), true, 'Controls: only Back to stop at');
  assert.equal(scrollsFirst(2, 1, sheet(1200)), false, 'the foot of the results: on to the next button');
  assert.equal(scrollsFirst(2, -1, sheet(1200)), true);
  assert.equal(scrollsFirst(1, -1, sheet(0)), false);
  assert.equal(scrollsFirst(30, 1, sheet(0)), false, 'Settings: the control in focus brings its row along');
  assert.equal(scrollsFirst(2, 1, null), false, 'a screen that does not scroll');
});

test('the down arrow goes on from a slider and leaves its value alone', () => {
  const page = { documentElement: { dataset: {} }, activeElement: null };
  const stop = (type, inert = false) => ({ ...control, type, focus() { page.activeElement = this; }, closest: () => (inert ? {} : null) });
  class Field {}
  const slider = Object.assign(new Field(), stop('range'));
  const next = stop('checkbox');
  const menu = { querySelectorAll: () => [slider, stop('button', true), next, stop('button')], querySelector: () => null };
  const fakes = { window: new EventTarget(), document: page, HTMLInputElement: Field, requestAnimationFrame: () => 0 };
  const before = Object.fromEntries(Object.keys(fakes).map((name) => [name, globalThis[name]]));
  Object.assign(globalThis, fakes);
  try {
    createInput({}, { driving: () => false, menu: () => menu, back() {} });
    slider.focus();
    const press = Object.assign(new Event('keydown', { cancelable: true }), { code: 'ArrowDown' });
    window.dispatchEvent(press);
    assert.equal(page.activeElement, next, 'past the button of a step that is put away');
    assert.equal(press.defaultPrevented, true, 'or the browser would lower the slider');
  } finally {
    Object.assign(globalThis, before);
  }
});

test('no number key does anything, and one key goes to the next spot', () => {
  assert.ok(!BINDINGS.some(({ keys }) => keys.some((key) => key.startsWith('Digit'))));
  assert.deepEqual(BINDINGS.find(({ action }) => action === 'nextSpot').keys, ['KeyE']);
});

test('from something that is no control the arrows go to the nearest one that way', () => {
  const [back, north, south] = ['Back', 'Richmond', 'Millbrae'];
  const items = [back, north, south];
  const standing = (place) => ({ compareDocumentPosition: (item) => (items.indexOf(item) >= place ? 4 : 2) });
  assert.equal(controlFrom(items, standing(1), 1), north, 'down from the question');
  assert.equal(controlFrom(items, standing(1), -1), back, 'and up from it');
  assert.equal(controlFrom(items, standing(0), 1), back, 'from the page itself: the first');
  assert.equal(controlFrom(items, standing(0), -1), south, 'or the last');
  assert.equal(controlFrom(items, standing(3), 1), back, 'below them all');
  assert.equal(controlFrom(items, standing(3), -1), south);
  assert.equal(controlFrom(items, south, 1), back, 'and from a control, round to the first');
  assert.equal(controlFrom(items, back, -1), south);
});

test('V is the next view and Shift+V the one before', () => {
  const calls = [];
  const fakes = { window: new EventTarget(), document: { documentElement: { dataset: {} } }, requestAnimationFrame: () => 0 };
  const before = Object.fromEntries(Object.keys(fakes).map((name) => [name, globalThis[name]]));
  Object.assign(globalThis, fakes);
  try {
    createInput({ nextView: () => calls.push('next'), previousView: () => calls.push('previous') }, { driving: () => true, menu: () => null, back() {} });
    for (const shiftKey of [false, true, false]) window.dispatchEvent(Object.assign(new Event('keydown', { cancelable: true }), { code: 'KeyV', shiftKey }));
    assert.deepEqual(calls, ['next', 'previous', 'next']);
  } finally {
    Object.assign(globalThis, before);
  }
});

test('the air horn has a key of its own, held like the horn, and its line in the controls says what it is', () => {
  const air = BINDINGS.find((b) => b.action === 'airHorn');
  assert.ok(air, 'an air horn control');
  assert.equal(air.hold, true, 'it sounds while the key is held');
  assert.match(air.what, /air horn/i);
  assert.equal(air.cap, 'Air horn');
  const shared = air.keys.filter((key) => BINDINGS.some((b) => b !== air && b.keys.includes(key)));
  assert.deepEqual(shared, [], 'no other control on its key');
  assert.ok(air.keys.length > 0);
});

/** createInput in a page of its own: its window, its frames one at a time, and its gamepads. */
function playing(actions, mode, run) {
  const frames = [];
  const page = { pads: () => [], window: new EventTarget() };
  const fakes = {
    window: page.window,
    document: { documentElement: { dataset: {} }, activeElement: null, getElementsByName: () => [] },
    requestAnimationFrame: (next) => frames.push(next),
    navigator: { getGamepads: () => page.pads() },
  };
  const before = Object.fromEntries(Object.keys(fakes).map((name) => [name, Object.getOwnPropertyDescriptor(globalThis, name)]));
  for (const [name, value] of Object.entries(fakes)) Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  page.frame = (ms) => frames.shift()?.(ms);
  page.key = (type, code, target) => {
    const event = Object.assign(new Event(type, { cancelable: true }), { code });
    if (target) Object.defineProperty(event, 'target', { value: target });
    page.window.dispatchEvent(event);
    return event;
  };
  try {
    createInput(actions, { driving: () => true, menu: () => null, back() {}, ...mode });
    run(page);
  } finally {
    for (const [name, was] of Object.entries(before)) {
      if (was) Object.defineProperty(globalThis, name, was);
      else delete globalThis[name];
    }
  }
}
const padHolding = (...buttons) => ({ index: 0, mapping: 'standard', connected: true, axes: [0, 0, 0, 0], buttons: Array.from({ length: 16 }, (_, i) => ({ pressed: buttons.includes(i) })) });

test('Space presses the control the keys have reached, and is the emergency brake everywhere else', () => {
  let brakes = 0;
  playing({ emergency: () => (brakes += 1) }, {}, ({ key }) => {
    const reached = (tag) => ({ matches: (selector) => selector.includes(':focus-visible') && selector.includes(tag) });
    for (const tag of ['button', 'summary', 'input']) {
      assert.equal(key('keydown', 'Space', reached(tag)).defaultPrevented, false, `${tag}: the browser presses it`);
      assert.equal(key('keyup', 'Space', reached(tag)).defaultPrevented, false);
    }
    assert.equal(brakes, 0);
    assert.equal(key('keydown', 'Space', { matches: () => false }).defaultPrevented, true, 'a button clicked with the mouse has no ring');
    assert.equal(brakes, 1);
  });
});

test('a gamepad in a menu stays what the hints name, and A on a radio goes on as Enter does', () => {
  const heard = [];
  let menu = null;
  const before = { field: globalThis.HTMLInputElement, key: globalThis.KeyboardEvent };
  globalThis.KeyboardEvent = class extends Event { constructor(type, { key }) { super(type); this.key = key; } };
  globalThis.HTMLInputElement = class {};
  try {
    playing({}, { driving: () => false, menu: () => menu }, (page) => {
      const field = { ...control, type: 'button', closest: () => null, click: () => heard.push('click'), dispatchEvent(event) { heard.push(event.key); page.key('keydown', ''); } };
      menu = { querySelectorAll: (what) => (what.includes('settings-tabs') ? [] : [field]), querySelector: () => null };
      document.activeElement = field;
      page.pads = () => [padHolding(15)];
      page.frame(0);
      assert.equal(document.documentElement.dataset.input, 'pad', 'the arrow key a gamepad sends is not the keyboard');
      page.pads = () => [padHolding()];
      page.frame(16);
      field.type = 'radio';
      page.pads = () => [padHolding(0)];
      page.frame(32);
      assert.deepEqual(heard, ['ArrowRight', 'click', 'Enter']);
    });
  } finally {
    globalThis.HTMLInputElement = before.field;
    globalThis.KeyboardEvent = before.key;
  }
});

test('a browser that refuses the gamepads leaves the keyboard its held keys', () => {
  let notches = 0;
  playing({ powerUp: () => (notches += 1) }, {}, (page) => {
    page.pads = () => { throw new Error('SecurityError'); };
    page.key('keydown', 'KeyW');
    const real = performance.now;
    try {
      const start = real.call(performance);
      for (let i = 1; i <= 60; i += 1) {
        performance.now = () => start + i * 16;
        page.frame(i * 16);
      }
    } finally {
      delete performance.now;
    }
    assert.ok(notches > 3, `${notches} notches in a second of holding W`);
  });
});

test('the horn sounds until the last thing holding it comes up', () => {
  const calls = [];
  const held = createHeld({ horn: (down) => calls.push(down) });
  const horn = { action: 'horn', hold: true };
  held.press('KeyQ', horn, 0);
  held.press('pad 0 2', horn, 1);
  held.release('KeyQ');
  assert.deepEqual(calls, [true], 'the pad holds it still, and it does not start over');
  held.releaseAll('pad 0 ');
  assert.deepEqual(calls, [true, false]);
});

test('with the system map open a gamepad works the map and not the train', () => {
  const calls = [];
  let open = false;
  const mode = { covered: () => open, back: () => calls.push('close') };
  playing({ toggleMode: () => calls.push('mode'), nextView: () => calls.push('view'), horn: (down) => calls.push(down) }, mode, (page) => {
    page.pads = () => [padHolding(2)]; // X, the horn
    page.frame(0);
    open = true;
    page.frame(16);
    assert.deepEqual(calls, [true, false], 'what the pad held is let go');
    page.pads = () => [padHolding(0)]; // A
    page.frame(32);
    page.pads = () => [padHolding(1)]; // B
    page.frame(48);
    assert.deepEqual(calls.slice(2), ['close']);
  });
});

test('a pad that vanishes without a word lets go of what it held, and the keys keep theirs', () => {
  const none = () => [];
  const refused = () => { throw new Error('SecurityError'); };
  for (const gone of [none, refused]) {
    const calls = [];
    playing({ horn: (down) => calls.push(['horn', down]), airHorn: (down) => calls.push(['air', down]) }, {}, (page) => {
      const button = BINDINGS.find(({ action }) => action === 'horn').pad[0];
      page.pads = () => [padHolding(button)];
      page.key('keydown', BINDINGS.find(({ action }) => action === 'airHorn').keys[0]);
      page.frame(16);
      page.pads = gone;
      page.frame(32);
      page.frame(48);
      assert.deepEqual(calls, [['air', true], ['horn', true], ['horn', false]]);
      page.pads = () => [padHolding(button)];
      page.frame(64);
      assert.deepEqual(calls.at(-1), ['horn', true], 'and works again when it is back');
    });
  }
});

test('a pad that is unplugged, or that the game cannot read, does not count as one', () => {
  playing({}, {}, (page) => {
    page.pads = () => [null, { ...padHolding(), mapping: '' }, { ...padHolding(), connected: false }];
    assert.deepEqual(usablePads(), []);
    page.pads = () => [padHolding()];
    assert.equal(usablePads().length, 1);
    page.pads = () => { throw new Error('SecurityError'); };
    assert.deepEqual(usablePads(), []);
  });
});

test('Down and Up go from one stacked choice to the next, and on from the last; side by side they do not', () => {
  const radio = (left, top) => ({ ...control, closest: () => ({ getBoundingClientRect: () => ({ left, top }) }) });
  const [a, b] = [radio(10, 0), radio(10, 200)];
  assert.equal(stackedChoice([a, b], a, 1), b);
  assert.equal(stackedChoice([a, b], b, -1), a);
  assert.equal(stackedChoice([a, b], b, 1), undefined, 'on to Continue');
  const [c, d] = [radio(10, 0), radio(200, 0)];
  assert.equal(stackedChoice([c, d], c, 1), undefined);
});

test('Left and Right go to the control beside the one in focus', () => {
  const box = (left, top, right, bottom) => ({ left, top, right, bottom });
  // The main menu: Play on the left, Settings, Controls and Credits on the right, the maker's link over them.
  const [maker, play, settings, controls, credits] = [box(1196, 60, 1444, 108), box(68, 691, 488, 784), box(1244, 640, 1444, 688), box(1244, 688, 1444, 736), box(1244, 736, 1444, 784)];
  assert.equal(besideOf(play, [maker, settings, controls, credits], 1), 2, 'into the group on the right');
  for (const from of [maker, settings, controls, credits]) assert.equal(besideOf(from, [play], -1), 0, 'and back to Play');
  assert.equal(besideOf(play, [maker, settings], -1), -1, 'nothing lies left of Play');
  assert.equal(besideOf(settings, [maker, controls, credits], 1), -1, 'one under the other is not beside');
  const row = [box(0, 0, 90, 40), box(100, 0, 190, 40), box(200, 0, 290, 40)];
  assert.equal(besideOf(row[0], [row[1], row[2]], 1), 0, 'the nearest in a row');
  assert.equal(besideOf(row[0], [box(100, 80, 190, 120)], 1, true), -1, 'out of a choice only along its own row');
});

test('the Mac\'s Cmd key lets go of the held keys, as their keyup never comes while it is down', () => {
  const calls = [];
  const fakes = { window: new EventTarget(), document: { documentElement: { dataset: {} } }, requestAnimationFrame: () => 0 };
  const before = Object.fromEntries(Object.keys(fakes).map((name) => [name, globalThis[name]]));
  Object.assign(globalThis, fakes);
  try {
    createInput({ horn: (down) => calls.push(down) }, { driving: () => true, menu: () => null, back() {} });
    const press = (keys) => fakes.window.dispatchEvent(Object.assign(new Event('keydown', { cancelable: true }), keys));
    press({ code: 'KeyQ', key: 'q' });
    assert.deepEqual(calls, [true]);
    press({ code: 'MetaLeft', key: 'Meta', metaKey: true });
    assert.deepEqual(calls, [true, false]);
  } finally {
    Object.assign(globalThis, before);
  }
});

test('a letter key is the letter printed on it, on French and other keyboards too, and the place of W still gives power there', () => {
  const calls = [];
  const names = ['powerUp', 'horn', 'airHorn', 'toggleMute', 'toggleLegend', 'nextView'];
  playing(Object.fromEntries(names.map((name) => [name, () => calls.push(name)])), {}, (page) => {
    const press = (code, key) => {
      for (const type of ['keydown', 'keyup']) page.window.dispatchEvent(Object.assign(new Event(type, { cancelable: true }), { code, key }));
      return calls.splice(0)[0]; // a horn is heard once more as it ends
    };
    // AZERTY: the letters W, A, Q and M lie on the US keys Z, Q, A and semicolon, and ? on the US key M.
    assert.equal(press('KeyZ', 'w'), 'powerUp');
    assert.equal(press('KeyW', 'z'), 'powerUp', 'no control on Z, so the place counts');
    assert.equal(press('KeyQ', 'a'), 'airHorn');
    assert.equal(press('KeyA', 'q'), 'horn');
    assert.equal(press('Semicolon', 'm'), 'toggleMute');
    assert.equal(press('KeyM', '?'), 'toggleLegend');
    assert.equal(press('KeyV', 'м'), 'nextView', 'a Russian keyboard goes by the place');
    assert.equal(press('KeyW', 'W'), 'powerUp', 'Caps Lock');
    assert.equal(press('Slash', '/'), 'toggleLegend', 'without Shift, as before');
  });
});

test('Cmd lets go of the held keys but not of what a gamepad holds, whose button would stay let go until pressed again', () => {
  const calls = [];
  playing({ horn: (down) => calls.push(['horn', down]), airHorn: (down) => calls.push(['air', down]) }, {}, (page) => {
    page.pads = () => [padHolding(BINDINGS.find(({ action }) => action === 'horn').pad[0])];
    page.frame(16);
    page.key('keydown', BINDINGS.find(({ action }) => action === 'airHorn').keys[0]);
    page.window.dispatchEvent(Object.assign(new Event('keydown', { cancelable: true }), { code: 'MetaLeft', key: 'Meta', metaKey: true }));
    page.frame(32);
    assert.deepEqual(calls, [['horn', true], ['air', true], ['air', false]], 'the key is let go, the pad button is still held');
    page.pads = () => [padHolding()];
    page.frame(48);
    assert.deepEqual(calls.at(-1), ['horn', false], 'until the button comes up');
  });
});

const arrow = (page, way, target = { type: 'button' }) => page.key('keydown', way > 0 ? 'ArrowRight' : 'ArrowLeft', target);

test('right and left go through the groups of the Settings page and stop at its ends', () => {
  const markup = readFileSync(new URL('../index.html', import.meta.url), 'utf8').match(/<div class="segmented settings-tabs"[^]*?<\/div>/)[0];
  const tabs = markup.split('<label').slice(1).map((label) => ({
    ...control, type: 'radio', value: label.match(/value="(\w+)"/)[1], checked: / checked/.test(label), offsetParent: / hidden>/.test(label) ? null : {},
    click() { for (const tab of tabs) tab.checked = tab === this; },
    focus() { document.activeElement = this; },
  }));
  const settings = { id: 'settings', querySelectorAll: (what) => (what === '.settings-tabs input' ? tabs : []), querySelector: () => null };
  playing({}, { driving: () => false, menu: () => settings }, (page) => {
    const open = () => tabs.find((tab) => tab.checked).value;
    const checkbox = { type: 'checkbox' };
    const seen = [open(), ...[1, 1, 1, 1, 1, -1].map((way) => (arrow(page, way, checkbox), open()))];
    assert.deepEqual(seen, ['driving', 'world', 'sound', 'look', 'performance', 'performance', 'look'], 'Privacy is hidden here');
    assert.equal(document.activeElement.value, 'look', 'the keys go on from the group that shows');
    arrow(page, 1, { type: 'range' });
    arrow(page, 1, { type: 'radio' });
    assert.equal(open(), 'look', 'a slider and a choice keep left and right for themselves');
  });
});

/** The Credits page with its real list, laid out a line at a time, in a sheet that scrolls smoothly: slide(part) is so much of the way there. */
function creditsPage() {
  const LINE = 30;
  const STOP = 96; // scroll-padding-top in screens.css
  let at = 0;
  let goal = 0;
  let y = 300; // under the page's first words
  const headings = [];
  const make = (tag) => ({ tag, parts: [], append(...parts) { this.parts.push(...parts); } });
  document.createElement = make;
  const lay = (node) => {
    if (node.tag === 'h3' || node.tag === 'strong') {
      const top = y;
      headings.push({ name: node.parts[0], getBoundingClientRect: () => ({ top: top - at }), scrollIntoView: () => (goal = top - STOP) });
    }
    for (const part of node.parts) if (typeof part === 'object') lay(part);
    if (node.tag === 'h3' || node.tag === 'li' || node.tag === 'p') y += LINE;
  };
  creditElements(JSON.parse(readFileSync(new URL('../credits.json', import.meta.url), 'utf8'))).forEach(lay);
  const sheet = {
    offsetHeight: 600,
    getBoundingClientRect: () => ({ top: 0, height: 600 }),
    querySelectorAll: () => headings,
    scrollTo: ({ top }) => (goal = top),
  };
  const root = { id: 'credits', querySelectorAll: () => [], querySelector: (what) => (what === '.sign.scroll' ? sheet : null) };
  const slide = (part) => (at += (goal - at) * part);
  return { root, slide, headings, goingTo: () => headings.find((h) => h.getBoundingClientRect().top + at === goal + STOP)?.name ?? 'the top' };
}

test('right and left go through the headings of the Credits page, and a quick press counts from the one it is still on its way to', () => {
  const before = { style: globalThis.getComputedStyle, now: performance.now };
  let ms = 10_000;
  globalThis.getComputedStyle = () => ({ scrollPaddingTop: '96px' });
  performance.now = () => ms;
  let credits;
  try {
    playing({}, { driving: () => false, menu: () => credits.root }, (page) => {
      credits = creditsPage();
      const press = (way, afterMs, slid) => {
        ms += afterMs;
        credits.slide(slid);
        arrow(page, way);
        return credits.goingTo();
      };
      // each part's heading and the one right under it are one stop
      const stops = credits.headings.filter((h, i, all) => !i || h.getBoundingClientRect().top - all[i - 1].getBoundingClientRect().top > 48).map((h) => h.name);
      assert.ok(stops.length > 4 && stops[0] === 'Data', stops.join());

      const slowly = stops.map(() => press(1, 3000, 1));
      assert.deepEqual(slowly, stops);
      assert.deepEqual([...stops].reverse().map(() => press(-1, 3000, 1)), [...stops.slice(0, -1).reverse(), 'the top']);

      ms += 3000;
      credits.slide(1);
      assert.deepEqual(stops.slice(0, 4).map(() => press(1, 120, 0.2)), stops.slice(0, 4), 'four quick presses go four headings on');
      assert.deepEqual([1, 2, 3, 4].map(() => press(-1, 120, 0.2)), [stops[2], stops[1], stops[0], 'the top']);
      assert.equal(press(1, 120, 0.2), stops[0], 'and on again from the top while it still goes up');
    });
  } finally {
    globalThis.getComputedStyle = before.style;
    delete performance.now;
  }
});
