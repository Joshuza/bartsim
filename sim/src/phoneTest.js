// The test version for phones. A phone gets the page that asks for a computer (index.html) unless it
// opens the game at ?phone=test, which nothing links to yet. The check at the top of index.html then stores that choice
// and puts the class "phone-test" on the page; everything here does nothing without it, so a computer runs as before.
//
// A phone gives a page about 1.5 GB, graphics included, and stops it without a word past that (WebKit bugs 277848,
// 268816). Nothing in the page can see that coming, so the check at the top of
// index.html marks the page as running while it is in view and looks for a mark left behind on the next load: a phone
// that ran out of memory then gets the phone page again and never reloads into the game by
// itself. A picture lost while in view is the same shortage seen sooner: here it stops the game with a plain message.
// This also pauses the drive when the phone goes to another app, puts large buttons by the left thumb, and marks the
// page as a test version.
export const PHONE_TEST = globalThis.document?.documentElement?.classList?.contains('phone-test') ?? false;

const KEYS = ['bartsim.phone', 'bartsim.phoneTest', 'bartsim.phoneRunning']; // as index.html names them
const OUT_OF_MEMORY = 'This phone ran out of graphics memory, so the game stopped. The test version may need a newer phone.';

const forget = (key) => {
  try {
    localStorage.removeItem(key);
  } catch (error) {
    console.warn('Storage refused: the choice to play on this phone stays', error);
  }
};

/** A plain message over everything, with the way back to the phone page. The choice to play here is forgotten. */
function stop(words) {
  for (const key of KEYS) forget(key);
  const box = document.createElement('div');
  box.id = 'phone-stop';
  box.setAttribute('role', 'alert');
  const text = Object.assign(document.createElement('p'), { textContent: words });
  const back = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Back to the phone page' });
  back.onclick = () => location.reload(); // the choice is gone, so this opens the phone page
  box.append(text, back);
  document.body.append(box);
}

/**
 * Large buttons for the thumb across from the lever (ui/touch.js): the doors, the horn, the view and the menu. The doors
 * button presses whichever of the HUD's own Open and Close the train allows, so it follows the same rules.
 * @param {Record<string, Function>} actions game.js
 * @param {{pause(): void}} menus
 */
function buildPad(actions, menus) {
  const button = (text, label) => Object.assign(document.createElement('button'), { type: 'button', textContent: text, ariaLabel: label });
  const doors = button('Doors', 'Open or close the doors');
  const horn = button('Horn', 'Horn, while held');
  const view = button('View', 'Next view');
  const menu = button('Menu', 'Menu');
  doors.addEventListener('click', () => {
    const open = document.getElementById('doors-open');
    (open.disabled ? document.getElementById('doors-close') : open).click();
  });
  let sounding = false;
  const hornOff = () => sounding && actions.horn((sounding = false));
  horn.addEventListener('pointerdown', (event) => {
    horn.setPointerCapture(event.pointerId);
    if (!sounding) actions.horn((sounding = true));
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) horn.addEventListener(name, hornOff);
  view.addEventListener('click', () => actions.nextView());
  menu.addEventListener('click', () => menus.pause());
  const pad = document.createElement('div');
  pad.id = 'phone-pad';
  pad.append(doors, horn, view, menu);
  return pad;
}

/**
 * @param {{canvas: HTMLCanvasElement, actions: Record<string, Function>, menus: {driving(): boolean, pause(): void}}} sim
 */
export function guardPhoneTest({ canvas, actions, menus }) {
  if (!PHONE_TEST) return;
  document.body.append(Object.assign(document.createElement('p'), { id: 'phone-test-mark', textContent: 'Test version' }));
  document.getElementById('touch')?.append(buildPad(actions, menus)); // shown and hidden with the lever
  document.addEventListener('visibilitychange', () => document.hidden && menus.driving() && menus.pause());
  canvas.addEventListener('webglcontextlost', () => {
    if (document.hidden) return; // put away: game.js lets it go and takes it back on return
    if (menus.driving()) menus.pause();
    stop(OUT_OF_MEMORY);
  });
}
