// Two taps of one finger near the same place. A finger that moves is a drag, and one with a second finger beside it
// is part of a pinch: neither counts, and either forgets the tap before it (touch.js, test/doubleTap.test.js).
export const MOVED_PX = 10; // a finger that moved less than this tapped
const APART_PX = 40; // the two taps are this near each other
const WITHIN_MS = 350; // a tap takes less than this, and so does the time between the two

const near = (a, b, px) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) < px;

/** Give it every touch on the picture. up() returns whether that finger finished two taps. */
export function createDoubleTap() {
  const fingers = new Set(); // on the screen
  let down = null; // where and when the only finger came down
  let last = null; // the tap before

  return {
    down(event) {
      fingers.add(event.pointerId);
      down = fingers.size === 1 ? event : null;
      if (!down) last = null;
    },
    up(event) {
      fingers.delete(event.pointerId);
      const first = last;
      last = down && near(down, event, MOVED_PX) && event.timeStamp - down.timeStamp < WITHIN_MS ? event : null;
      const second = Boolean(last && first && near(first, down, APART_PX) && down.timeStamp - first.timeStamp < WITHIN_MS);
      down = null;
      if (second) last = null; // a third tap starts over
      return second;
    },
    /** The system took the finger away. */
    cancel(event) {
      fingers.delete(event.pointerId);
      down = null;
      last = null;
    },
  };
}
