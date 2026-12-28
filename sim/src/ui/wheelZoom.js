// Zooming the outside camera with a mouse wheel or a trackpad.
//
// A wheel sends one event a notch. A trackpad sends a stream of small ones, often several in one
// frame and for a while after the fingers have left it, and browsers send a pinch as wheel events
// marked with ctrlKey. So the events are added up, each kind at its own rate, and the sum is worked
// off over the next few frames. The zoom multiplies the distance, so the same gesture gives the same
// zoom however many events it comes in, and zooming in undoes zooming out.
//
// Safari on a Mac sends a pinch as gesture events instead, with how far the fingers have spread. On a
// touch screen the fingers themselves are followed, and their own gesture events are left alone.

// How far one unit of scrolling zooms, as a power of two: the rates of d3-zoom, which browser maps use
// (https://d3js.org/d3-zoom#zoom_wheelDelta), with a pinch ten times a scroll.
const PER_PIXEL = 0.002; // a notch of a mouse wheel is about 100 pixels: 15 percent
const PER_LINE = 0.05; // Firefox with a mouse counts in lines, about 3 a notch
const PER_PAGE = 1;
const PINCH_GAIN = 10;
const MOST_PER_EVENT = 0.5; // no one event zooms more than this, about 1.4 times
const GLIDE_S = 0.058; // it covers 63 % of what is left to zoom in this time, at any frame rate
const DONE = 0.001; // the rest is too small to see, and goes in one step

/** How far one wheel event zooms, as a power of two: above 0 is farther off. */
function wheelZoom({ deltaY, deltaMode, ctrlKey }) {
  const rate = deltaMode === 1 ? PER_LINE : deltaMode === 2 ? PER_PAGE : PER_PIXEL;
  return Math.min(Math.max(deltaY * rate * (ctrlKey ? PINCH_GAIN : 1), -MOST_PER_EVENT), MOST_PER_EVENT);
}

/**
 * @param {HTMLElement} canvas
 * @returns {{next(dt: number): number, readonly pinching: boolean}} next: what to multiply the distance by this frame, which
 *   took dt seconds, 1 when there is nothing to zoom; pinching: two fingers are on the screen, so they are not turning the view
 */
export function createWheelZoom(canvas) {
  let left = 0; // still to zoom, as a power of two
  const on = (target, type, act) => target.addEventListener(type, act, { passive: false, capture: true });

  on(canvas, 'wheel', (event) => {
    event.preventDefault();
    left += wheelZoom(event);
  });
  // A pinch over a panel would zoom the page and leave the game half off the screen.
  on(window, 'wheel', (event) => event.ctrlKey && event.preventDefault());

  if (!globalThis.navigator?.maxTouchPoints) {
    let spread = 1;
    on(canvas, 'gesturestart', () => (spread = 1));
    on(canvas, 'gesturechange', ({ scale }) => {
      if (!(scale > 0)) return;
      left -= Math.log2(scale / spread);
      spread = scale;
    });
    for (const target of [canvas, window]) for (const type of ['gesturestart', 'gesturechange', 'gestureend']) on(target, type, (event) => event.preventDefault());
  }

  const fingers = new Map(); // on the screen: pointer id -> [x, y]
  const apart = () => {
    const [[x, y], [u, v]] = [...fingers.values()];
    return Math.hypot(x - u, y - v);
  };
  canvas.addEventListener('pointerdown', (event) => event.pointerType === 'touch' && fingers.set(event.pointerId, [event.clientX, event.clientY]));
  canvas.addEventListener('pointermove', (event) => {
    if (!fingers.has(event.pointerId)) return;
    const was = fingers.size === 2 ? apart() : 0;
    fingers.set(event.pointerId, [event.clientX, event.clientY]);
    if (was > 0 && apart() > 0) left -= Math.log2(apart() / was);
  });
  for (const type of ['pointerup', 'pointercancel']) canvas.addEventListener(type, (event) => fingers.delete(event.pointerId));

  return {
    get pinching() {
      return fingers.size > 1;
    },
    next(dt) {
      const step = Math.abs(left) < DONE ? left : left * (1 - Math.exp(-dt / GLIDE_S));
      left -= step;
      return 2 ** step;
    },
  };
}
