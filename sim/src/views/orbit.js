// An angle round the train: which way, how steeply and from how far. Outside keeps one (outside.js).
// A drag turns it as three.js OrbitControls does, a whole turn for a drag as long as the window is high. Looking down
// steeply the picture is a map, which goes round its middle with the pointer.
// Far off it tilts over by itself until it looks down, and back on the way in, unless the player tilts it there.
import { smoothstep } from '../outsideView.js';

const TILT_PX = 24; // from high up a turn may shake this much up or down before it counts as a tilt
const STEEP = 1; // radians over level from which the picture is a map
const SOFT = Math.log(1.3); // a zoom slows down over the last 1.3 times before the end of its range

const clamp = (x, lo, hi) => Math.min(Math.max(x, lo), hi);

/** A distance after a zoom of `times`, kept in its range. It comes to rest at either end and never hits it. */
export function softZoom(m, times, [nearest, farthest]) {
  const step = Math.abs(Math.log(times));
  const left = Math.abs(Math.log((times > 1 ? farthest : nearest) / m)); // to the end it goes toward
  const free = Math.max(left - SOFT, 0);
  const after = step <= free ? left - step : Math.min(left, SOFT) * Math.exp((free - step) / SOFT);
  return clamp(times > 1 ? farthest * Math.exp(-after) : nearest * Math.exp(after), nearest, farthest);
}

/**
 * @param {{far: [number, number], tilt: [number, number], over: {from: number, to: number, tilt: number}}} limits
 *   metres from the centre, and radians over level; over: it tilts over between these distances, to this tilt
 * @returns an orbit whose points are [a, l, h] from its centre: metres ahead, to the left and up
 */
export function createOrbit({ far: range, tilt: [lowest, highest], over }) {
  let turn = 0; // from straight ahead toward the left
  let tilt = 0; // the player's own
  let far = range[0];
  let byHand = false; // tilted by the player up there
  let shaken = 0; // pixels up or down since the last tilt or zoom
  const rise = () => smoothstep(over.from, over.to, far);
  /**
   * The turn for a pixel to the side in a drag held `y` pixels under the middle. On a map, a drag above the middle turns it
   * the other way, and one far from the middle turns it less, so the map keeps up with the pointer, as in MapLibre's mouse rotation
   * (https://github.com/maplibre/maplibre-gl-js/blob/main/src/ui/handler/mouse.ts).
   */
  function turnPerPixel(y, perPixel) {
    if (shown() < STEEP) return perPixel;
    return Math.sign(y || 1) * Math.min(1 / Math.abs(y || 1), perPixel);
  }
  const shown = () => (byHand ? tilt : tilt + (Math.max(over.tilt, tilt) - tilt) * rise());

  return {
    get far() {
      return far;
    },
    /** How far over it is, 0 to 1. */
    get rise() {
      return rise();
    },
    /** Look from the point [a, l, h]. */
    from([a, l, h]) {
      turn = Math.atan2(l, a);
      tilt = Math.atan2(h, Math.hypot(a, l));
      far = Math.hypot(a, l, h);
      byHand = far > over.from;
    },
    /** Look from this way round: radians from straight ahead toward the left. */
    turnTo(radians) {
      turn = radians;
    },
    /** The point it looks from. */
    point() {
      const flat = far * Math.cos(shown());
      return [flat * Math.cos(turn), flat * Math.sin(turn), far * Math.sin(shown())];
    },
    /** How far it looks from ahead of the train: 1 straight ahead, 0 beside it, -1 behind. */
    get ahead() {
      return Math.cos(turn);
    },
    /** @param {{y: number, perPixel?: number}} held one for each drag (hand.js), so that a drag never changes its way halfway */
    drag(dx, dy, heightPx, held) {
      const perPixel = (2 * Math.PI) / heightPx;
      held.perPixel ??= turnPerPixel(held.y, perPixel);
      turn -= dx * held.perPixel;
      if (rise() > 0 && !byHand) {
        shaken += dy;
        if (Math.abs(shaken) < TILT_PX) return;
        tilt = shown();
        byHand = true;
      }
      tilt = clamp(tilt + dy * perPixel, lowest, highest);
    },
    /** @param {number} [nearest] as near as the place it is at allows, if that is not the whole range */
    zoom(times, nearest = range[0]) {
      far = softZoom(far, times, [Math.min(nearest, far), range[1]]);
      shaken = 0;
      if (far <= over.from) byHand = false;
    },
  };
}
