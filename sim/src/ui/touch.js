// Touch controls for phones and tablets: a master controller lever you drag, and dragging
// on the view to look around (the view drifts back to straight ahead after you let go).
// They show on touch screens, or when Settings > Touch controls says so. The operation
// selector, the door buttons and the View, HUD and Menu buttons are part of
// the HUD (hud.js) and work by touch as they are.
//
// The lever has the same notches as the keyboard handle, Power 5 at the top through
// Coast to Brake 5, and the emergency brake past a gate at the bottom (ui/lever.js does
// the arithmetic). It moves the handle through the same actions as the W and S keys, so
// moving it under way is manual here too. Phones that have the
// Vibration API tick on each notch.
//
// Reads the run (handle) and the menus' state each frame; builds the #touch
// elements itself and styles them in touch.css. Wired up by game.js once the sim has
// loaded. Checked in the browser by scripts/touch-screens.mjs.
import { HANDLE_NOTCHES } from '../config.js';
import { createDoubleTap, MOVED_PX } from './doubleTap.js';
import { EMERGENCY_SLOT, FULL_BRAKE_SLOT, knobSlot, leverReading, slotOfHandle } from './lever.js';
import './touch.css';

const NOTCH_BUZZ_MS = 8; // a short tick, like a detent
const EMERGENCY_BUZZ_MS = [40, 30, 90];
const RETURN_DELAY_S = 0.8; // after a look drag ends, the view waits this long...
const RETURN_TIME_S = 0.9; // ...then eases back to straight ahead with this time constant
const COARSE = window.matchMedia('(pointer: coarse)');

const element = (tag, props = {}, ...children) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...children);
  return el;
};
const buzz = (pattern) => {
  // Not every browser has it (Safari does not); a missing buzz is fine.
  if (typeof navigator.vibrate === 'function') navigator.vibrate(pattern);
};
const notchName = (handle) => (handle > 0 ? `Power ${handle}` : handle < 0 ? `Brake ${-handle}` : 'Coast');
/** Where a slot sits down the lever, as a CSS percentage. */
const leverTop = (slot) => `${((slot + 0.5) / (EMERGENCY_SLOT + 1)) * 100}%`;

function buildLever() {
  const notches = element('ol', { className: 'lever-notches', ariaHidden: 'true' });
  for (let handle = HANDLE_NOTCHES; handle >= -HANDLE_NOTCHES; handle--) {
    const kind = handle > 0 ? 'power' : handle < 0 ? 'brake' : 'coast';
    const label = handle > 0 ? `P${handle}` : handle < 0 ? `B${-handle}` : 'C';
    notches.append(element('li', { className: kind, textContent: label, style: `top: ${leverTop(slotOfHandle(handle))}` }));
  }
  notches.append(element('li', { className: 'emergency', textContent: 'EB', style: `top: ${leverTop(EMERGENCY_SLOT)}` }));
  const gate = element('span', { className: 'lever-gate', style: `top: ${leverTop((FULL_BRAKE_SLOT + EMERGENCY_SLOT) / 2)}` });
  const knob = element('span', { className: 'lever-knob' });
  const lever = element('div', { id: 'touch-lever', role: 'slider', ariaLabel: 'Master controller', tabIndex: -1 }, notches, gate, knob);
  lever.setAttribute('aria-valuemin', String(-HANDLE_NOTCHES));
  lever.setAttribute('aria-valuemax', String(HANDLE_NOTCHES));
  return { lever, knob };
}

/**
 * @param {{
 *   actions: Record<string, Function>,
 *   menus: {driving(): boolean, settings: {touchControls: string}, onChange(listener: Function): void},
 *   run: {held: boolean, mode: string, train: {handle: number, emergency: boolean}},
 *   cameras: {relax(dt: number, timeS: number): void},
 *   canvas: HTMLCanvasElement,
 * }} sim
 */
export function createTouchControls({ actions, menus, run, cameras, canvas }) {
  const { lever, knob } = buildLever();
  const rotate = element('p', { id: 'touch-rotate', textContent: 'Turn your phone sideways for a wider view of the line.' });
  const root = element('div', { id: 'touch', hidden: true }, lever, rotate);
  document.body.append(root);

  // --- The lever ---------------------------------------------------------------
  // Dragging is relative: putting a finger on the lever never moves it, only moving
  // the finger does, so a tap cannot throw the train into full power.
  let drag = null; // {id, startY, startSlot, handle, emergency, slot, leaving}

  /** Step the handle to a notch with the same actions as the keys. */
  function moveHandleTo(handle) {
    if (drag.leaving && run.mode === 'auto' && !run.held && handle >= 0) return; // the pull that let the train leave goes on (operation.js moveHandle)
    for (let step = 0; step <= 2 * HANDLE_NOTCHES + 1 && run.train.handle !== handle; step++) {
      actions[handle > run.train.handle ? 'powerUp' : 'brakeUp']();
    }
  }

  lever.addEventListener('pointerdown', (event) => {
    if (drag || !menus.driving()) return;
    event.preventDefault();
    lever.setPointerCapture(event.pointerId);
    const handle = run.train.handle;
    drag = { id: event.pointerId, startY: event.clientY, startSlot: slotOfHandle(handle), handle, emergency: false, slot: slotOfHandle(handle), leaving: run.held };
    lever.classList.add('held');
  });
  lever.addEventListener('pointermove', (event) => {
    if (drag?.id !== event.pointerId || !menus.driving()) return;
    const slotPx = lever.clientHeight / (EMERGENCY_SLOT + 1);
    drag.slot = drag.startSlot + (event.clientY - drag.startY) / slotPx;
    const reading = leverReading(drag.slot, drag.handle);
    if (reading.handle !== drag.handle) {
      drag.handle = reading.handle;
      moveHandleTo(reading.handle);
      buzz(NOTCH_BUZZ_MS);
    }
    if (reading.emergency && !drag.emergency) {
      actions.emergency();
      buzz(EMERGENCY_BUZZ_MS);
    }
    drag.emergency = reading.emergency;
  });
  const release = (event) => {
    if (drag?.id !== event.pointerId) return;
    drag = null; // the lever springs back from the emergency gate to Brake 5
    lever.classList.remove('held');
  };
  lever.addEventListener('pointerup', release);
  lever.addEventListener('pointercancel', release);
  lever.addEventListener('lostpointercapture', release);

  // --- Looking around ------------------------------------------------------------
  // One finger on the view turns it, like the mouse drag. Two pinch to zoom (ui/wheelZoom.js). Two taps go to the next spot, as E does.
  let look = null; // {id, x, y, turns}
  const taps = createDoubleTap();
  let lookedByTouch = false;
  let releasedAt = 0;
  canvas.addEventListener('pointerdown', (event) => {
    if (event.pointerType !== 'touch') {
      lookedByTouch = false; // the mouse looks without drifting back, as before
      return;
    }
    taps.down(event);
    if (!look) look = { id: event.pointerId, x: event.clientX, y: event.clientY };
  });
  canvas.addEventListener('pointermove', (event) => {
    if (look?.id !== event.pointerId) return;
    look.turns ||= Math.hypot(event.clientX - look.x, event.clientY - look.y) >= MOVED_PX;
    if (!look.turns) return; // it may be a tap
    if (menus.driving()) actions.look(event.clientX - look.x, event.clientY - look.y);
    look.x = event.clientX;
    look.y = event.clientY;
    lookedByTouch = true;
  });
  const endLook = (event) => {
    if (look?.id !== event.pointerId) return;
    look = null;
    releasedAt = performance.now();
  };
  canvas.addEventListener('pointerup', (event) => {
    if (event.pointerType === 'touch' && taps.up(event) && menus.driving()) actions.nextSpot();
    endLook(event);
  });
  canvas.addEventListener('pointercancel', (event) => event.pointerType === 'touch' && taps.cancel(event));
  canvas.addEventListener('pointercancel', endLook);

  // --- Showing them --------------------------------------------------------------
  function showIfWanted() {
    const choice = menus.settings.touchControls;
    const on = choice === 'on' || (choice === 'auto' && COARSE.matches);
    root.hidden = !on;
    document.documentElement.classList.toggle('touch', on);
  }
  menus.onChange(showIfWanted);
  COARSE.addEventListener('change', showIfWanted);
  showIfWanted();

  // --- Each frame ----------------------------------------------------------------
  let lastFrame = performance.now();
  function frame(now) {
    const dt = Math.min((now - lastFrame) / 1000, 0.1);
    lastFrame = now;
    requestAnimationFrame(frame);
    if (root.hidden) return;
    const { train } = run;
    // Off the finger, the knob shows the handle where it is on its travel (train.lever; automatic operation moves it too).
    const slot = drag ? knobSlot(drag.slot) : train.emergency ? EMERGENCY_SLOT : slotOfHandle(train.lever ?? train.handle);
    knob.style.top = leverTop(slot);
    knob.dataset.zone = train.emergency ? 'emergency' : slot > FULL_BRAKE_SLOT + 0.5 ? 'gate' : train.handle > 0 ? 'power' : train.handle < 0 ? 'brake' : 'coast';
    lever.setAttribute('aria-valuenow', String(train.handle));
    lever.setAttribute('aria-valuetext', train.emergency ? 'Emergency brake' : notchName(train.handle));
    if (lookedByTouch && !look && (now - releasedAt) / 1000 > RETURN_DELAY_S) cameras.relax(dt, RETURN_TIME_S);
  }
  requestAnimationFrame(frame);
}
