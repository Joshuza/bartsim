// Checks for the HUD fit (ui/hudFit.js): which panels are too close or off the window, and the bisection for the largest scale that fits. Run with `npm test` in sim/.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createHudFit, crowded, insideWindow, largestFitting, scaleForWidth } from '../src/ui/hudFit.js';
import { wantedHudScale } from '../src/ui/settings.js';

const box = (id, x0, y0, x1, y1) => ({ id, x0, y0, x1, y1 });

test('panels that overlap or come within the gap are crowded', () => {
  const next = box('next', 12, 12, 292, 248);
  assert.deepEqual(crowded([next, box('cluster', 12, 240, 292, 798)], 6), [['next', 'cluster']]);
  assert.deepEqual(crowded([next, box('cluster', 12, 252, 292, 798)], 6), [['next', 'cluster']]);
  assert.deepEqual(crowded([next, box('cluster', 12, 260, 292, 798)], 6), []);
  // Apart on one axis is enough: the route map beside the track-ahead strip.
  assert.deepEqual(crowded([box('track-ahead', 430, 12, 1010, 198), box('route-map', 1018, 72, 1428, 432)], 6), []);
});

test('the scale is the largest that fits, never above the wanted one', () => {
  assert.equal(largestFitting(1.2, 0.6, () => true), 1.2);
  const fit = largestFitting(1.5, 0.6, (s) => s <= 1.1);
  assert.ok(fit <= 1.1 && fit > 1.09 - 0.01, `got ${fit}`);
  assert.equal(largestFitting(1, 0.6, () => false), 0.6);
});

test('a panel past the window edge does not fit', () => {
  assert.equal(insideWindow(box('cluster', 12, 398, 292, 798), 1440, 810), true);
  assert.equal(insideWindow(box('cluster', 12, -4, 292, 798), 1440, 810), false);
  assert.equal(insideWindow(box('route-map', 1018, 72, 1450, 432), 1440, 810), false);
});

test('a large HUD size stops growing where the top band runs out of width', () => {
  assert.equal(scaleForWidth(1.5, 1280), 1);
  assert.equal(scaleForWidth(1.5, 1950), 1.5);
  assert.equal(scaleForWidth(0.889, 1280), 0.889);
  assert.equal(scaleForWidth(1.5, 844), 1.5); // a phone has its own layout
});

test('at the usual HUD size the smallest type, 12 px, is drawn at 11 px or more in every window', () => {
  for (const [width, height] of [[1440, 900], [1280, 720], [1024, 576], [960, 540], [720, 450]]) {
    const drawnPx = 12 * scaleForWidth(wantedHudScale(1, width, height), width);
    assert.ok(drawnPx >= 11, `${width}x${height}: ${drawnPx.toFixed(1)} px`);
  }
});

test('the track-ahead panel is given only the room left of "Other end", which stands out of the buttons\' own box', () => {
  const set = {};
  const at = (left, right) => ({ hidden: false, dataset: {}, closest: () => null, setAttribute() {}, removeAttribute() {}, getBoundingClientRect: () => ({ left, right, top: 10, bottom: 40 }) });
  const page = { 'hud-bar': at(960, 1270), 'bar-spot': at(850, 950), 'route-map': { ...at(1030, 1270), getBoundingClientRect: () => ({ left: 1030, right: 1270, top: 90, bottom: 400 }) } };
  const watched = [];
  const before = { document: globalThis.document, window: globalThis.window, getComputedStyle: globalThis.getComputedStyle, ResizeObserver: globalThis.ResizeObserver };
  Object.assign(globalThis, {
    document: { documentElement: { style: { setProperty: (name, value) => (set[name] = value) }, classList: { contains: () => false } }, getElementById: (id) => page[id] ?? null },
    window: { innerWidth: 1280, innerHeight: 720 },
    getComputedStyle: () => ({ display: 'block', visibility: 'visible' }),
    ResizeObserver: class { observe(element) { watched.push(element); } },
  });
  try {
    createHudFit().update(1);
    assert.equal(set['--hud-scale'], '1'); // it belongs to the bar: being near it does not shrink the HUD
    assert.equal(set['--bar-room'], '430px');
    assert.ok(watched.includes(page['bar-spot']), 'it comes and goes with the view');
  } finally {
    Object.assign(globalThis, before);
  }
});
