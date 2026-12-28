// A HUD canvas reads its box off the page only after the box changed (src/ui/hudCanvas.js sharpCanvas): a read at each
// drawing made the browser lay the page out again in the middle of a frame, 38 to 66 ms at times.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { sharpCanvas } from '../src/ui/hudCanvas.js';

/** A canvas whose box reads are counted, and a ResizeObserver the test fires by hand. */
function fakePage(box) {
  const observers = [];
  globalThis.ResizeObserver = class {
    constructor(callback) { this.callback = callback; observers.push(this); }
    observe() {}
  };
  globalThis.window = { devicePixelRatio: 2 };
  let reads = 0;
  const ctx = { setTransform() {}, clearRect() {} };
  const canvas = {
    width: 0, height: 0, getContext: () => ctx,
    getBoundingClientRect() { reads += 1; return { width: box.width * box.zoom, height: box.height * box.zoom }; },
    get clientWidth() { reads += 1; return box.width; },
    get clientHeight() { reads += 1; return box.height; },
  };
  const resize = (width, height) => {
    Object.assign(box, { width, height });
    for (const o of observers) o.callback([{ contentRect: { width, height } }]);
  };
  return { canvas, reads: () => reads, resize };
}

test('a HUD canvas reads its box once, and again only after the box changes', () => {
  const page = fakePage({ width: 420, height: 300, zoom: 1.5 });
  const sharp = sharpCanvas(page.canvas);
  page.resize(420, 300); // the observer's first call, as a browser makes it on observe()
  assert.deepEqual(sharp.fit(), { width: 420, height: 300, ratio: 3 });
  const afterFirst = page.reads();
  for (let i = 0; i < 10; i++) sharp.fit();
  assert.equal(page.reads(), afterFirst, 'no box reads while nothing changed');
  page.resize(400, 280);
  assert.deepEqual(sharp.fit(), { width: 400, height: 280, ratio: 3 });
  assert.equal(page.canvas.width, 1200);
});

test('a HUD canvas knows it is hidden from its observer, without asking the page', () => {
  const page = fakePage({ width: 420, height: 300, zoom: 1 });
  const sharp = sharpCanvas(page.canvas);
  page.resize(420, 300);
  assert.equal(sharp.shown(), true);
  page.resize(0, 0); // display: none on it or the HUD
  assert.equal(sharp.shown(), false);
  assert.equal(page.reads(), 0);
});

test('where the browser has no device-pixel box and throws, as Safari does, the canvas still draws and follows its size', (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] });
  const box = { width: 420, height: 300, zoom: 1 };
  const page = fakePage(box);
  const boxes = [];
  globalThis.ResizeObserver.prototype.observe = (canvas, options) => {
    if (options) throw new TypeError('Type error');
    boxes.push(canvas);
  };
  const sharp = sharpCanvas(page.canvas);
  assert.equal(boxes.length, 1);
  assert.equal(sharp.fit().ratio, 2);
  box.zoom = 1.5; // the HUD's zoom, which the plain box does not tell of
  t.mock.timers.tick(1000);
  assert.equal(sharp.fit().ratio, 3);
});
