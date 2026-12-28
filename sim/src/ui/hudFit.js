// Keeps the HUD's panels apart at any window size and HUD size.
//
// The panels are laid out for a 1440 x 810 window and zoomed by --hud-scale, which grows and
// shrinks with the window and Settings > HUD size (settings.js wantedHudScale). Zooming keeps
// each panel on its own edge of the window, so a big enough scale on a short or narrow window
// pushes panels from opposite edges into each other: the instrument cluster rising into the
// timetable, the route map into the track-ahead view. So the HUD uses the
// largest scale up to the wanted one at which no two panels come closer than GAP_PX.
//
// The fit is measured with the doors panel and the stop gauge unfolded (#hud[data-fitting],
// hud.css): between stations they fold away, and measuring them at their largest keeps the scale
// from changing as a station comes up. A panel that does change size (the next stop sign when a long name
// takes two lines, or a fold the player opens) is fitted again.
//
// The arithmetic is plain functions node tests (test/hudFit.test.js); createHudFit does the
// measuring in the page.

export const GAP_PX = 6; // the least room between two panels, in window pixels
const FLOOR = 0.6; // the HUD never shrinks below this, however crowded
// The least unzoomed width the desktop layout needs: narrower, and the action line runs under the
// line map. It changes with what it says, so it is not measured: a large HUD size stops growing
// here instead.
const LAYOUT_PX = 1300;
const PHONE_PX = 1000; // below this hudPhone.css lays the panels out another way
const STEPS = 8; // bisection steps: the scale lands within 1 % of the largest that fits

// The panels kept apart: those that sit on the edges of the window. The route map is a canvas
// with no panel behind it, but its names run to the left edge of its box, so the box counts.
const PANELS = ['next', 'cluster', 'doors-panel', 'route-map', 'track-ahead', 'hud-bar', 'touch-lever'];
// What stands at the right of the track-ahead panel. "Other end" (bar-spot) hangs out of the bar's own box, and is there in some views only.
const TOP_RIGHT = ['hud-bar', 'bar-spot', 'route-map'];

/**
 * Pairs of boxes that come closer than `gap` on both axes (so they overlap or nearly touch).
 * @param {{id: string, x0: number, y0: number, x1: number, y1: number}[]} boxes window pixels
 * @param {number} gap
 * @returns {[string, string][]}
 */
export function crowded(boxes, gap) {
  const pairs = [];
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i];
      const b = boxes[j];
      const apartX = Math.max(a.x0, b.x0) - Math.min(a.x1, b.x1);
      const apartY = Math.max(a.y0, b.y0) - Math.min(a.y1, b.y1);
      if (apartX < gap && apartY < gap) pairs.push([a.id, b.id]);
    }
  }
  return pairs;
}

/** True when a box lies wholly inside a window of this size. */
export function insideWindow(box, width, height) {
  return box.x0 >= 0 && box.y0 >= 0 && box.x1 <= width && box.y1 <= height;
}

/**
 * The largest scale from `floor` to `wanted` at which `fits(scale)` holds, by bisection
 * (fits is taken to hold below some scale and fail above it). `floor` when none fits.
 */
export function largestFitting(wanted, floor, fits, steps = STEPS) {
  if (fits(wanted)) return wanted;
  let lo = floor;
  let hi = wanted;
  for (let i = 0; i < steps; i++) {
    const mid = (lo + hi) / 2;
    if (fits(mid)) lo = mid;
    else hi = mid;
  }
  return lo;
}

/** The wanted scale, held to one the desktop layout has the width for. It never goes under 1 for this. */
export function scaleForWidth(wanted, width) {
  return width < PHONE_PX ? wanted : Math.min(wanted, Math.max(1, width / LAYOUT_PX));
}

/**
 * Sets --hud-scale each time the window, the HUD size setting or a panel's size changes.
 * Call update(wanted) every frame the HUD shows; it measures only when something changed.
 */
export function createHudFit() {
  const root = document.documentElement.style;
  let scale = 1;
  let fittedFor = '';

  const shown = (element) => {
    if (!element || element.closest('[hidden]')) return false;
    const style = getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden';
  };

  // A panel that changes size is fitted again (this fires once more after each fit, which then
  // lands on the same scale and changes nothing).
  const observer = new ResizeObserver(() => (fittedFor = ''));
  for (const id of [...PANELS, 'bar-spot']) {
    const element = document.getElementById(id);
    if (element) observer.observe(element);
  }

  function boxes() {
    return PANELS.map((id) => document.getElementById(id))
      .filter(shown)
      .map((element) => {
        const r = element.getBoundingClientRect();
        return { id: element.id, x0: r.left, y0: r.top, x1: r.right, y1: r.bottom };
      });
  }

  function fits(at) {
    root.setProperty('--hud-scale', String(at));
    // What the buttons and the line map take of the right side, for the track-ahead panel beside them (hud.css).
    const right = TOP_RIGHT.map((id) => document.getElementById(id)).filter(shown).map((el) => el.getBoundingClientRect().left);
    root.setProperty('--bar-room', `${(window.innerWidth - Math.min(window.innerWidth, ...right)) / at}px`);
    const all = boxes();
    return crowded(all, GAP_PX).length === 0 && all.every((b) => insideWindow(b, window.innerWidth, window.innerHeight));
  }

  return {
    /** @param {number} wanted the scale the window and the HUD size setting ask for */
    update(wanted) {
      // Panels that come and go change the key too: the HUD itself (H), the track-ahead strip,
      // which swaps with the route map on a small screen, and the touch lever.
      const hud = document.getElementById('hud');
      const strip = document.getElementById('track-ahead');
      const touch = document.documentElement.classList.contains('touch');
      const key = `${window.innerWidth}x${window.innerHeight}@${wanted} ${hud?.hidden} ${strip?.hidden} ${strip?.dataset.near} ${touch}`;
      if (key === fittedFor) return;
      fittedFor = key;
      hud?.setAttribute('data-fitting', '');
      scale = largestFitting(scaleForWidth(wanted, window.innerWidth), Math.min(FLOOR, wanted), fits);
      hud?.removeAttribute('data-fitting');
      root.setProperty('--hud-scale', String(scale));
    },
    get scale() {
      return scale;
    },
  };
}
