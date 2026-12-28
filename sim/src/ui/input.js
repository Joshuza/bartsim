// Keyboard and gamepad. BINDINGS is the one list of controls: input.js acts on it
// and the Controls screen (ui/controlsScreen.js) prints it, so the two can never disagree.
//
// Gamepads use the browser's Gamepad API with the "standard" layout (Xbox and
// PlayStation pads in Chrome, Edge, Firefox and Safari). They are polled once per
// animation frame. While driving, buttons drive the train and the right stick looks
// around; in the menus the d-pad and the arrow keys work alike: up and down move between the
// controls, left and right change the one in focus, A presses and B goes back. Each step through a menu clicks softly (uiSound.js).
import { playMoveClick } from './uiSound.js';

// Standard gamepad button numbers (https://w3c.github.io/gamepad/#remapping).
const PAD = { A: 0, B: 1, X: 2, Y: 3, LB: 4, RB: 5, LT: 6, RT: 7, BACK: 8, START: 9, LS: 10, RS: 11, UP: 12, DOWN: 13, LEFT: 14, RIGHT: 15 };
const STICK_DEADZONE = 0.18;
const KEY_LOOK_PX = 60; // an arrow key turns the view like a drag of this many pixels
const SCROLL_PX = 120; // one press of up or down on a screen of text...
const HELD_SCROLL_PX = 40; // ...and each repeat of a key held down
const TABS = '.settings-tabs input';
const TAKES_ACROSS = new Set(['radio', 'range', 'text', 'search', 'select-one']); // fields that use left and right themselves
const NEARLY_LEVEL_PX = 8; // two controls this little out of line still count as side by side
const SAME_LINE_PX = 48; // a heading and the one right under it count as one stop
const SCROLLING_MS = 1000; // a browser's smooth scroll is over by then
const LAST_USED = 'bartsim.input'; // kept for as long as the tab is open: 'keys' or 'pad'
const PAD_ZOOM = 1.8; // RB or LB held: a power of e each second, so the same at any frame rate
const WALK_AFTER_S = 0.35; // a handle key held this long starts to walk the handle...
const WALK_EVERY_S = 0.14; // ...one notch at a time, this far apart
const STICK_LOOK_PX = 840; // a stick held fully over turns the view like a drag of this many pixels a second
const LONGEST_FRAME_S = 0.1; // after a pause the view goes on from where it was

/**
 * Every control. `action` names a function in the actions object given to
 * createInput; `walk` repeats it while the key or button is held, at one speed on every computer
 * (the handle notches); `hold` calls it with true as the key goes down and false as it comes up (the horn);
 * `shifted` is the action of the same key with Shift; `repeat` lets the keyboard's own repeat through (looking round). `group` and `cap` are for the
 * Controls screen (ui/controlsScreen.js): where it is listed, and the word on its key in
 * the picture. The keys for testing have no word, so the picture leaves them out.
 */
export const BINDINGS = [
  { action: 'powerUp', group: 'drive', cap: 'Power', what: 'Handle one notch toward power', keys: ['KeyW', 'ArrowUp'], keyNames: ['W', '↑'], pad: [PAD.RT, PAD.UP], padNames: ['RT', 'D-pad up'], walk: true },
  { action: 'brakeUp', group: 'drive', cap: 'Brake', what: 'Handle one notch toward brake', keys: ['KeyS', 'ArrowDown'], keyNames: ['S', '↓'], pad: [PAD.LT, PAD.DOWN], padNames: ['LT', 'D-pad down'], walk: true },
  { action: 'toggleMode', group: 'drive', cap: 'Mode', what: 'Who drives: Manual, Semi or Auto', keys: ['KeyT'], keyNames: ['T'], pad: [PAD.A], padNames: ['A'] },
  { action: 'openDoors', group: 'doors', cap: 'Open', what: 'Open the doors, stopped on the mark', keys: ['KeyO'], keyNames: ['O'], pad: [PAD.LEFT], padNames: ['D-pad left'] },
  { action: 'closeDoors', group: 'doors', cap: 'Close', what: 'Close the doors', keys: ['KeyX'], keyNames: ['X'], pad: [PAD.RIGHT], padNames: ['D-pad right'] },
  { action: 'emergency', group: 'drive', cap: 'Emergency brake', what: 'Emergency brake', keys: ['Space'], keyNames: ['Space'], pad: [PAD.Y], padNames: ['Y'] },
  { action: 'horn', group: 'drive', cap: 'Horn', what: 'Horn, the electronic one: sounds while the key is held', keys: ['KeyQ'], keyNames: ['Q'], pad: [PAD.X], padNames: ['X'], hold: true },
  { action: 'airHorn', group: 'drive', cap: 'Air horn', what: 'Air horn, louder than the electronic one: sounds while the key is held', keys: ['KeyA'], keyNames: ['A'], pad: [], padNames: [], hold: true },
  { action: 'look', group: 'look', cap: 'Look', what: 'Look around, in every view', keys: ['ArrowLeft', 'ArrowRight'], repeat: true, keyNames: ['Mouse drag', '←', '→'], pad: [], padNames: ['Right stick'] },
  { action: 'zoomView', group: 'look', cap: 'Zoom', what: 'Zoom in and out', keys: [], keyNames: ['Mouse wheel'], pad: [], padNames: ['RB', 'LB'] }, // read below and in wheelZoom.js
  { action: 'recentre', group: 'look', cap: 'Recenter', what: 'The view back to how it started', keys: ['KeyC'], keyNames: ['C'], pad: [PAD.RS], padNames: ['Right stick click'] },
  { action: 'nextView', group: 'look', cap: 'Next view', what: 'The next view: Cab, Outside, Passenger, Trackside', keys: ['KeyV'], shifted: 'previousView', keyNames: ['V'], pad: [PAD.B], padNames: ['B'] },
  { action: 'previousView', group: 'look', cap: 'Previous view', what: 'The view before', keys: [], keyNames: ['Shift+V'], pad: [], padNames: [] },
  { action: 'nextSpot', group: 'look', cap: 'Next spot', what: 'The next spot in the view: the other end of the train, the next seat, the next angle beside the line. North up from high over the city', keys: ['KeyE'], keyNames: ['E'], pad: [PAD.LS], padNames: ['Left stick click'] },
  { action: 'toggleLineMap', group: 'maps', cap: 'Line map', what: 'Line map: the stations and trains on your line', keys: ['KeyB'], keyNames: ['B'], pad: [], padNames: [] },
  { action: 'toggleNetworkMap', group: 'maps', cap: 'BART map', what: 'BART system map: drag to move, scroll to zoom, Esc to close', keys: ['KeyN'], keyNames: ['N'], pad: [], padNames: [] },
  { action: 'toggleFps', group: 'test', what: 'Frame rate counter', keys: ['KeyF'], keyNames: ['F'], pad: [], padNames: [] },
  { action: 'toggleHud', group: 'screen', cap: 'HUD', what: 'HUD: full, off or none', keys: ['KeyH'], keyNames: ['H'], pad: [PAD.BACK], padNames: ['View / Back'] },
  { action: 'toggleLegend', group: 'maps', cap: 'Help', what: 'The controls at a glance', keys: ['Slash'], keyNames: ['?'], pad: [], padNames: [] },
  { action: 'pause', group: 'menu', cap: 'Pause', what: 'Pause menu', keys: ['Escape', 'KeyP'], keyNames: ['Esc', 'P'], pad: [PAD.START], padNames: ['Menu / Start'] },
  { action: 'toggleMute', group: 'screen', cap: 'Mute', what: 'Mute sound', keys: ['KeyM'], keyNames: ['M'], pad: [], padNames: [] },
  { action: 'toggleGrade', group: 'screen', cap: 'Film grade', what: 'Film color grade on or off', keys: ['KeyL'], keyNames: ['L'], pad: [], padNames: [] },
  { action: 'credits', group: 'menu', cap: 'Credits', what: 'Credits', keys: ['KeyK'], keyNames: ['K'], pad: [], padNames: [] },
  { action: 'restart', group: 'menu', cap: 'Restart', what: 'Restart the trip', keys: ['KeyR'], keyNames: ['R'], pad: [], padNames: [] },
];

/**
 * What is held down now, by key code or gamepad button. A `walk` control's action comes again and
 * again while it is down, with true to say so, and a `hold` control's once more, with false, as it ends.
 * @param {Record<string, (held?: boolean) => void>} actions
 */
export function createHeld(actions) {
  const down = new Map(); // which key or button -> {binding, nextS}
  const isHeld = ({ action }) => [...down.values()].some(({ binding }) => binding.action === action);
  return {
    press(id, binding, nowS) {
      if (!binding.hold || !isHeld(binding)) actions[binding.action](Boolean(binding.hold)); // a second key on the horn does not start it over
      if (binding.hold || binding.walk) down.set(id, { binding, nextS: nowS + WALK_AFTER_S });
    },
    release(id) {
      const { binding } = down.get(id) ?? {};
      down.delete(id);
      if (binding?.hold && !isHeld(binding)) actions[binding.action](false);
    },
    /** Let go of everything, or of what one gamepad holds (its ids start alike). */
    releaseAll(start = '') {
      for (const id of [...down.keys()]) if (id.startsWith(start)) this.release(id);
    },
    /** Let go of the keys only: a gamepad's button let go here would stay up until pressed again, as it is read by presses. */
    releaseKeys() {
      for (const id of [...down.keys()]) if (!id.startsWith('pad ')) this.release(id);
    },
    /** Once per frame. */
    step(nowS) {
      for (const entry of down.values()) {
        if (!entry.binding.walk || nowS < entry.nextS) continue;
        entry.nextS = nowS + WALK_EVERY_S;
        actions[entry.binding.action](true);
      }
    },
  };
}

/**
 * The key pressed, as a key code: a letter key by the letter printed on it, as Controls names it, so W is W on a French
 * keyboard too, where that key lies elsewhere. Any other key goes by its place.
 */
export function codeOf({ key, code }) {
  if (key === '?') return 'Slash';
  return /^[a-z]$/i.test(key ?? '') ? `Key${key.toUpperCase()}` : code;
}

const byKey = new Map(BINDINGS.flatMap((b) => b.keys.map((code) => [code, b])));

/**
 * Keep a key press from doing anything more: no other listener hears it, and it does not press the button in focus, which
 * Enter does as it goes down and Space as it comes up.
 */
export function swallowKey(event, page = window) {
  const { code } = event;
  event.stopImmediatePropagation();
  event.preventDefault();
  const onUp = (up) => {
    if (up.code !== code) return;
    up.preventDefault();
    page.removeEventListener('keyup', onUp, { capture: true });
  };
  page.addEventListener('keyup', onUp, { capture: true });
}

let padsRefused = false;
/** The gamepads the game can read: plugged in, with the standard layout. None where the browser refuses to say (a page in a frame). */
export function usablePads() {
  try {
    return [...(navigator.getGamepads?.() ?? [])].filter((pad) => pad?.mapping === 'standard' && pad.connected !== false);
  } catch (error) {
    if (!padsRefused) console.warn('The browser does not let this page read gamepads', error);
    padsRefused = true;
    return [];
  }
}

/** The radio buttons of one choice, in order. */
const choicesOf = (radio) => [...document.getElementsByName(radio.name)];

/**
 * Whether the keys and a gamepad can stop at a control: one the Tab key passes over (tabindex -1), they pass over too.
 * The groups of Settings that are not chosen keep their room and are only invisible, and cannot take the focus: Down from
 * any tab but Driving went to Driving's first setting, and so nowhere.
 */
export const isStop = (el) => !el.disabled && el.tabIndex >= 0 && el.offsetParent !== null && getComputedStyle(el).visibility === 'visible';

/** The part of a menu screen that scrolls, if it has one. */
const sheetOf = (root) => root.querySelector('.sign.scroll');

/** Whether up or down scrolls a screen before it moves between its controls: one to read (Controls, the results), with more of it that way. */
export function scrollsFirst(stops, step, sheet) {
  if (!sheet || stops > 2) return false;
  return step > 0 ? sheet.scrollTop + sheet.clientHeight < sheet.scrollHeight - 1 : sheet.scrollTop > 0;
}

/**
 * The buttons and fields the keys and a gamepad move between on the visible screen. A choice of
 * several (the lines, a segmented setting) is one stop, at the option that is chosen.
 */
function focusables(root) {
  const passedOver = (el) => el.type === 'radio' && !el.checked && choicesOf(el).some((radio) => radio.checked);
  return [...root.querySelectorAll('button, input, a[href], [tabindex="0"]')].filter((el) => isStop(el) && !el.closest('[inert]') && !passedOver(el));
}

// Keys a dropdown reached with Tab needs for itself: open it, move in it, pick. After a click it has no focus ring, and
// these stay the train's (the arrows are power and brake, Space the emergency brake).
const SELECT_KEYS = new Set(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space', 'Enter', 'Home', 'End']);

// A button the keys have reached is pressed with Space, as everywhere on the web. One clicked with the mouse has no focus
// ring, and Space stays the emergency brake.
const PRESSED_BY_SPACE = 'button:focus-visible, summary:focus-visible, input:focus-visible, a:focus-visible';

/** Whether a gamepad was the last thing used before the page loaded again. */
function usedPadBefore() {
  try {
    return sessionStorage.getItem(LAST_USED) === 'pad';
  } catch {
    return false; // storage is blocked
  }
}

/**
 * @param {Record<string, () => void> & {look(dx: number, dy: number): void}} actions
 * @param {{driving(): boolean, menu(): HTMLElement | null, back(): void, covered?(): boolean}} mode
 *   driving: the train takes input; menu: the open screen, if any; back: what B does in a menu;
 *   covered: the system map lies over the drive, so a gamepad works the map (the keys it does not use still drive)
 */
export function createInput(actions, mode) {
  // What the player used last, for the lines that name a key or a button (ui/coach.js keyCap).
  // A restart loads the page again, and a gamepad stays the last thing used through it.
  const using = (what) => {
    if (document.documentElement.dataset.input === what) return;
    document.documentElement.dataset.input = what;
    try {
      sessionStorage.setItem(LAST_USED, what);
    } catch {
      // storage is blocked: the hints name the keys until a button is pressed
    }
  };
  if (usedPadBefore()) document.documentElement.dataset.input = 'pad';
  const holding = createHeld(actions);
  const nowS = () => performance.now() / 1000;
  window.addEventListener('keyup', (event) => holding.release(event.code));
  window.addEventListener('blur', () => holding.releaseAll()); // the key may come up where the page cannot see it
  window.addEventListener('keydown', (event) => {
    if (event.isTrusted !== false) using('keys'); // not one the gamepad sends on (navigateMenu)
    if (event.key === 'Meta') holding.releaseKeys(); // a Mac browser never says that a key came up while Cmd is down
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    // In a menu the up and down arrows move between its controls, as the d-pad does; left and right
    // change the one in focus.
    const vertical = event.code === 'ArrowUp' ? -1 : event.code === 'ArrowDown' ? 1 : 0;
    if (vertical && !mode.driving() && mode.menu()) {
      event.preventDefault();
      moveFocus(mode.menu(), vertical, event.repeat);
      return;
    }
    const across = event.code === 'ArrowLeft' ? -1 : event.code === 'ArrowRight' ? 1 : 0;
    if (across && !mode.driving() && mode.menu() && !event.defaultPrevented) {
      const type = event.target?.type;
      const moved = type === 'radio' ? leaveChoices(mode.menu(), event.target, across) : !TAKES_ACROSS.has(type) && moveAcross(mode.menu(), across, event.repeat);
      if (moved) event.preventDefault();
      if (moved || !TAKES_ACROSS.has(type)) return;
    }
    if (SELECT_KEYS.has(event.code) && event.target?.matches?.('select:focus-visible')) return; // the View dropdown, reached by keys, opens and moves with them
    if (event.code === 'Space' && event.target?.matches?.(PRESSED_BY_SPACE)) return;
    const binding = byKey.get(codeOf(event)) ?? byKey.get(event.code); // a letter with no control goes by its place: Z on a French keyboard is where W is
    if (!binding) return;
    // Esc always reaches the menus, and ? closes the controls list it opened; everything else
    // only while driving, so typing into a menu (or Space on a focused button) never moves the train.
    const reachesMenus = binding.action === 'pause' || (binding.action === 'toggleLegend' && mode.menu()?.id === 'legend');
    if (!reachesMenus && !mode.driving()) return;
    if (event.repeat && !binding.repeat) return;
    event.preventDefault();
    // Left and right turn the view, for a player with no mouse. A drag to the right turns it left.
    if (binding.action === 'look') actions.look(event.code === 'ArrowLeft' ? KEY_LOOK_PX : -KEY_LOOK_PX, 0);
    else if (event.shiftKey && binding.shifted) actions[binding.shifted]();
    else holding.press(event.code, binding, nowS());
  });

  const held = new Map(); // gamepad index -> buttons pressed last frame
  // A gamepad that loses its battery or cable never says its buttons came up.
  const letGo = (index) => {
    holding.releaseAll(`pad ${index} `);
    held.delete(index);
  };
  window.addEventListener('gamepaddisconnected', ({ gamepad }) => letGo(gamepad.index));
  let lastMs = null; // the last frame
  function pollGamepads(ms) {
    requestAnimationFrame(pollGamepads); // first, so nothing that goes wrong below ends it
    const dt = lastMs === null ? 0 : Math.min((ms - lastMs) / 1000, LONGEST_FRAME_S);
    lastMs = ms;
    if (mode.driving()) holding.step(nowS());
    else holding.releaseAll();
    const padDrives = mode.driving() && !mode.covered?.();
    if (!padDrives) holding.releaseAll('pad ');
    const pads = usablePads();
    for (const index of held.keys()) if (!pads.some((pad) => pad.index === index)) letGo(index); // one can vanish without the event
    for (const pad of pads) {
      const was = held.get(pad.index) ?? [];
      const now = pad.buttons.map((b) => b.pressed);
      const pressed = (i) => now[i] && !was[i];
      const used = now.some((down, i) => down && !was[i]);
      if (used) using('pad');
      if (padDrives) {
        for (const binding of BINDINGS) {
          for (const button of binding.pad) {
            const id = `pad ${pad.index} ${button}`;
            if (pressed(button)) holding.press(id, binding, nowS());
            else if (!now[button]) holding.release(id);
          }
        }
        const [, , x = 0, y = 0] = pad.axes;
        const dx = Math.abs(x) > STICK_DEADZONE ? x : 0;
        const dy = Math.abs(y) > STICK_DEADZONE ? y : 0;
        if (dx || dy) actions.look(-dx * STICK_LOOK_PX * dt, -dy * STICK_LOOK_PX * dt); // the stick points where to look, a drag pulls the picture along
        const zoom = Number(now[PAD.LB] ?? false) - Number(now[PAD.RB] ?? false);
        if (zoom) actions.zoomView(Math.exp(zoom * PAD_ZOOM * dt));
      } else {
        navigateMenu(mode.menu(), pressed);
        if (used) using('pad'); // the keys it sends a control below are not the keyboard's
        if (pressed(PAD.B) || pressed(PAD.START)) mode.back();
      }
      held.set(pad.index, now);
    }
  }
  requestAnimationFrame(pollGamepads);
}

const FOLLOWING = 4; // Node.DOCUMENT_POSITION_FOLLOWING

/** The control one step on from what is in focus, or back from it, wrapping round. That may be no control itself, as the question of a step on Play. */
export function controlFrom(items, focused, step) {
  const at = items.indexOf(focused);
  if (at >= 0) return items[(at + step + items.length) % items.length];
  const after = items.findIndex((item) => focused.compareDocumentPosition(item) & FOLLOWING);
  return items.at((after < 0 ? 0 : after) + (step > 0 ? 0 : -1));
}

/** The choice of a group right under (step 1) or over (-1) this one, where they are stacked as the trains on the Play screen are, or undefined. */
export function stackedChoice(choices, radio, step) {
  const next = choices[choices.indexOf(radio) + step];
  if (!next || !isStop(next)) return undefined;
  const [here, there] = [boxOf(radio), boxOf(next)];
  return Math.abs(there.left - here.left) < 1 && (there.top - here.top) * step > 0 ? next : undefined;
}

/**
 * Which of the boxes lies beside this one, to the right (step 1) or left (-1): the one most level with it, then the nearest,
 * then the one whose top is nearest. -1 where nothing lies that way. `level`: only one that shares its row will do.
 */
export function besideOf(here, boxes, step, level = false) {
  const placed = boxes.flatMap((box, k) => {
    const away = step > 0 ? box.left - here.right : here.left - box.right;
    const off = Math.max(box.top - here.bottom, here.top - box.bottom);
    if (away < -1 || (level && off >= 0)) return [];
    return [{ k, off: off > NEARLY_LEVEL_PX ? off : 0, away: Math.max(0, away), top: Math.abs(box.top - here.top) }];
  });
  placed.sort((a, b) => a.off - b.off || a.away - b.away || a.top - b.top);
  return placed[0]?.k ?? -1;
}

const boxOf = (el) => (el.closest('label') ?? el).getBoundingClientRect();

/** Move the focus to the control beside the one in focus. False where there is none that way. */
function moveBeside(root, at, step, level = false) {
  const others = focusables(root).filter((el) => el !== at && !(at.type === 'radio' && el.name === at.name));
  const next = others[besideOf(boxOf(at), others.map(boxOf), step, level)];
  if (!next) return false;
  next.focus();
  playMoveClick();
  return true;
}

/** Left and right out of a choice, past its last option that way or where its options are stacked, to what stands beside it. */
function leaveChoices(root, radio, step) {
  if (root.querySelectorAll(TABS).length) return false; // Settings: one row under the other, with nothing beside a choice
  const [here, more] = [boxOf(radio), choicesOf(radio).filter(isStop).map(boxOf)];
  return besideOf(here, more, step, true) < 0 && moveBeside(root, radio, step, true);
}

/** Move the focus one step through a menu's buttons and fields, wrapping round; a screen that is there to be read scrolls first. */
function moveFocus(root, step, held = false) {
  const items = focusables(root);
  if (!items.length) return;
  const sheet = sheetOf(root);
  if (scrollsFirst(items.length, step, sheet)) return sheet.scrollBy({ top: step * (held ? HELD_SCROLL_PX : SCROLL_PX), behavior: held ? 'instant' : 'smooth' }); // a smooth one starts over at each repeat
  const at = document.activeElement;
  const choice = at?.type === 'radio' ? stackedChoice(choicesOf(at), at, step) : undefined;
  (choice ?? controlFrom(items, at, step)).focus();
  if (choice) choice.click(); // Down and Up pick, as Left and Right do
  playMoveClick();
}

/** The part of a text to go to from a line across the sheet: the next heading under it, or the last over it. -1 where there is none. */
export function headingFrom(tops, line, step) {
  if (step > 0) return tops.findIndex((top) => top > line + SAME_LINE_PX);
  const last = tops.findLastIndex((top) => top < line - SAME_LINE_PX);
  return last > 0 && tops[last] - tops[last - 1] <= SAME_LINE_PX ? last - 1 : last; // the first of two that count as one
}

let goingTo = null; // the heading the Credits last went to, null for the top of the text, and when: { heading, atMs }
/**
 * Left and right where the control in focus has no use for them: the next group in Settings, the next heading of the
 * Credits, and on any other screen the control beside it.
 */
function moveAcross(root, step, held) {
  if (changeTab(root, step)) return true;
  const sheet = root.id === 'credits' ? sheetOf(root) : null;
  if (!sheet) {
    const at = document.activeElement;
    return !root.querySelectorAll(TABS).length && focusables(root).includes(at) && moveBeside(root, at, step);
  }
  const headings = [...sheet.querySelectorAll('#credits-list :is(h3, strong)')];
  const box = sheet.getBoundingClientRect();
  const line = box.top + parseFloat(getComputedStyle(sheet).scrollPaddingTop) * (box.height / sheet.offsetHeight); // where scrollIntoView stops
  // A quick press counts from the heading the text is still on its way to. A held key does not, or it would run to the end at once.
  const onTheWay = !held && goingTo && performance.now() - goingTo.atMs < SCROLLING_MS;
  const from = onTheWay ? (goingTo.heading?.getBoundingClientRect().top ?? -Infinity) : line;
  const heading = headings[headingFrom(headings.map((h) => h.getBoundingClientRect().top), from, step)];
  if (heading || step < 0) goingTo = { heading, atMs: performance.now() };
  if (heading) heading.scrollIntoView({ block: 'start', behavior: 'smooth' });
  else if (step < 0) sheet.scrollTo({ top: 0, behavior: 'smooth' });
  return true;
}

/** One group on (1) or back (-1) in Settings. False where there is none that way, or the screen has no groups. */
function changeTab(root, step) {
  const tabs = [...root.querySelectorAll(TABS)].filter(isStop);
  const tab = step && tabs[tabs.findIndex((t) => t.checked) + step];
  if (!tab) return false;
  tab.click();
  tab.focus();
  return true;
}

/** D-pad and A in a menu: move focus, change the control in focus, press buttons. */
function navigateMenu(root, pressed) {
  if (!root) return;
  const items = focusables(root);
  if (!items.length) return;
  const at = items.indexOf(document.activeElement);
  if (pressed(PAD.DOWN) || pressed(PAD.UP)) {
    // Offered to the screen first: on the Play screen's first step up and down step along the line (tripPicker.js).
    const free = (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent('keydown', { key: pressed(PAD.DOWN) ? 'ArrowDown' : 'ArrowUp', bubbles: true, cancelable: true }));
    if (free) moveFocus(root, pressed(PAD.DOWN) ? 1 : -1);
    return;
  }
  // LB and RB go from tab to tab, wherever the focus is on the screen.
  if (changeTab(root, Number(pressed(PAD.RB)) - Number(pressed(PAD.LB)))) return;
  const field = document.activeElement;
  const sideways = pressed(PAD.RIGHT) ? 1 : pressed(PAD.LEFT) ? -1 : 0;
  if (sideways && field instanceof HTMLInputElement && field.type === 'range') {
    if (sideways > 0) field.stepUp();
    else field.stepDown();
    // Only 'input': the volume slider drops focus on 'change' (audio/sound.js), which would lose the pad's place.
    field.dispatchEvent(new Event('input', { bubbles: true }));
  } else if (sideways && field instanceof HTMLInputElement && field.type === 'radio') {
    const choices = choicesOf(field);
    const next = choices[choices.indexOf(field) + sideways];
    if (!leaveChoices(root, field, sideways)) {
      next?.focus();
      next?.click();
    }
  } else if (sideways) {
    // The steppers and the line's strip listen for the arrow keys (menus.js, tripPicker.js).
    const free = field.dispatchEvent(new KeyboardEvent('keydown', { key: sideways > 0 ? 'ArrowRight' : 'ArrowLeft', bubbles: true, cancelable: true }));
    if (free) moveAcross(root, sideways, false);
  }
  if (pressed(PAD.A)) {
    if (at === -1) controlFrom(items, field, 1).focus();
    else {
      field.click();
      if (field.type === 'radio') field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); // on to the next question of the first ride (qualityScreen.js)
    }
  }
}
