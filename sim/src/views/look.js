// Turning the head in a view that stands or sits still: the cab, a passenger's seat and the trackside.
// The view's own direction is straight ahead; a drag turns away from it and a scroll magnifies.

// Up and down nearly to straight overhead and underfoot: the cab, a seat and the trackside spot look nearly level to start with.
const MAX_PITCH = 1.45;
const CLOSEST = 4; // times the view magnifies at most, enough to read the cab's displays
const clamp = (x, lo, hi) => Math.min(Math.max(x, lo), hi);

/** @param {{maxYaw?: number, zoom?: number}} [options] how far it turns each way, and the magnification it starts at */
export function createLook({ maxYaw = Infinity, zoom: home = 1 } = {}) {
  let yaw = 0;
  let pitch = 0;
  let zoom = home;

  return {
    get zoom() {
      return zoom;
    },
    /**
     * Turn as far as the picture moves under the pointer: a pixel at the middle of a picture `heightPx` high spans
     * 2 tan(fov / 2) / heightPx radians, and magnified as many times less. A fixed 0.003 went 1.6 to 3.7 times too fast.
     * @param {number} fovRad the Settings' vertical field of view, before this view's own zoom
     */
    drag(dx, dy, heightPx, fovRad) {
      const turn = (2 * Math.tan(fovRad / 2)) / heightPx / zoom;
      yaw = clamp(yaw + dx * turn, -maxYaw, maxYaw);
      pitch = clamp(pitch + dy * turn, -MAX_PITCH, MAX_PITCH);
    },
    /** @param {number} times what a view from outside would multiply its distance by */
    zoomBy(times) {
      zoom = clamp(zoom / times, 1, CLOSEST);
    },
    /** Ease back toward straight ahead, leaving this share of the turn. */
    keep(share) {
      yaw *= share;
      pitch *= share;
    },
    reset() {
      yaw = 0;
      pitch = 0;
      zoom = home;
    },
    /** Turn a camera that looks straight ahead. */
    turn(camera, up) {
      camera.rotateOnWorldAxis(up, yaw);
      camera.rotateX(pitch);
    },
  };
}
