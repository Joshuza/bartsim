// The frame rate in the bottom right corner (Settings, or the F key): frames a second, refreshed
// twice a second. Behind the pause menu or the help screen the view is drawn only 12 times a second on
// purpose (renderQuality.js), so there it says "paused" in place of a rate that reads as a fault.
//
// three.js counts draw calls per render() and resets the count at each one; the film grade
// draws the frame in several passes, so the count is kept across the frame (autoReset off)
// and reset once a frame here. The checks in sim/scripts read it.
const REFRESH_MS = 500;

/**
 * @param {HTMLElement} element #fps in index.html
 * @param {import('three').WebGLRenderer} renderer
 * @returns {(on: boolean, covered?: boolean) => void} call once a frame, after the frame is drawn; covered while a menu is over the view
 */
export function createFpsMeter(element, renderer) {
  renderer.info.autoReset = false;
  let frames = 0;
  let since = performance.now();
  let wasCovered = false;
  return function frameDrawn(on, covered = false) {
    renderer.info.reset();
    if (on && element.hidden) [frames, since] = [0, performance.now()]; // just switched on: the time it was off does not count
    element.hidden = !on;
    if (!on) return;
    if (covered) element.textContent = 'paused';
    if (covered || wasCovered) [frames, since] = [0, performance.now()]; // the slow frames behind the menu do not count after it
    wasCovered = covered;
    if (covered) return;
    frames += 1;
    const now = performance.now();
    if (now - since < REFRESH_MS) return;
    element.textContent = `${Math.round((1000 * frames) / (now - since))} fps`;
    frames = 0;
    since = now;
  };
}
