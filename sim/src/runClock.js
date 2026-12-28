// The time the run is driven through. It keeps to real time, over the gaps between a hidden tab's ticks too, and
// stands still while the player is not driving and while the picture is lost to a graphics card reset: the train ran on
// under power with the driver seeing only black. That hold is apart from the pause menu, so nothing the player
// presses meanwhile can send the train off blind, and a pause they chose stays.

/**
 * @param {number} startMs performance.now() at the start
 * @param {number} longestS the longest gap it catches up on
 */
export function createRunClock(startMs, longestS) {
  let atMs = startMs; // driven, or stood still, up to here
  let held = false;
  return {
    /** The picture is lost: stand still. */
    hold: () => void (held = true),
    /** It is back, with the scenery: go on from this moment. */
    release(nowMs) {
      held = false;
      atMs = Math.max(atMs, nowMs);
    },
    /**
     * The seconds to drive to come up to this moment.
     * @param {number} nowMs
     * @param {number | null} drivingSinceMs when the player last began or went on driving, null while they are not. Time
     *   before it was spent paused, though no tick came then to say so (a computer asleep)
     */
    advance(nowMs, drivingSinceMs) {
      if (nowMs <= atMs) return 0; // a frame's time can be just before the hidden tab's last tick
      const fromMs = Math.max(atMs, drivingSinceMs ?? nowMs);
      atMs = nowMs;
      return held ? 0 : Math.min(Math.max(nowMs - fromMs, 0) / 1000, longestS);
    },
  };
}
