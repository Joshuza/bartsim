// The touch master controller's arithmetic: where the dragged lever sits and which
// handle notch that is. No DOM, so node tests it (test/touch.test.js); ui/touch.js
// draws the lever and feeds it finger movement.
//
// The lever is measured in "slots", one per notch, from the top:
//   slot 0 is Power 5, slot 5 is Coast, slot 10 is Brake 5 (with HANDLE_NOTCHES = 5),
//   and the emergency position sits EMERGENCY_PULL_SLOTS further down, past a gate.
// Between Brake 5 and the gate the lever stays on Brake 5, so emergency takes a
// deliberate extra pull beyond full service braking, as on a real master controller
// where emergency is a separate detent past the last brake notch.
import { HANDLE_NOTCHES } from '../config.js';

/** The slot of Brake 5, the last service notch. */
export const FULL_BRAKE_SLOT = 2 * HANDLE_NOTCHES;
/** How far past Brake 5 the lever must be pulled for the emergency brake, in slots. */
const EMERGENCY_PULL_SLOTS = 2;
/** The slot of the emergency position, the far end of the lever. */
export const EMERGENCY_SLOT = FULL_BRAKE_SLOT + EMERGENCY_PULL_SLOTS;
// A finger resting on the line between two notches would flicker between them (and buzz
// the phone each time), so the lever only leaves a notch once it is this far past halfway.
const HYSTERESIS_SLOTS = 0.15;

/** The slot a handle notch sits at: +5 (Power 5) is 0, 0 (Coast) is 5, -5 (Brake 5) is 10. */
export function slotOfHandle(handle) {
  return HANDLE_NOTCHES - handle;
}

/**
 * Which notch the lever is in, and whether it has been pulled through to emergency.
 * @param {number} slot where the lever is, in slots from the top (any number; it is clamped)
 * @param {number} lastHandle the notch it was in last, for the hysteresis
 * @returns {{handle: number, emergency: boolean}}
 */
export function leverReading(slot, lastHandle) {
  if (slot >= EMERGENCY_SLOT) return { handle: -HANDLE_NOTCHES, emergency: true };
  const held = Math.min(Math.max(slot, 0), FULL_BRAKE_SLOT);
  const lastSlot = slotOfHandle(lastHandle);
  // Stay in the last notch until the lever is clearly into the next one.
  if (Math.abs(held - lastSlot) < 0.5 + HYSTERESIS_SLOTS) return { handle: lastHandle, emergency: false };
  return { handle: HANDLE_NOTCHES - Math.round(held), emergency: false };
}

/** Where to draw the lever's knob for a slot: on the lever, at most at the emergency end. */
export function knobSlot(slot) {
  return Math.min(Math.max(slot, 0), EMERGENCY_SLOT);
}

/**
 * The notch under a click or a drag on the HUD's lever, which shows Power 5 at its top, Coast in its middle and
 * Brake 5 at its bottom, the notches evenly spaced over its height and the grip's half at each end.
 * @param {number} fromTopPx where the pointer is, down from the lever's top
 * @param {number} heightPx the lever's height
 */
export function notchAtPoint(fromTopPx, heightPx) {
  const pitch = heightPx / (2 * HANDLE_NOTCHES + 2); // each notch, and a grip's height over both ends
  const notch = Math.round((heightPx / 2 - fromTopPx) / pitch);
  return Math.min(Math.max(notch, -HANDLE_NOTCHES), HANDLE_NOTCHES);
}
