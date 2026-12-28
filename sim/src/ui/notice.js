// The two plain messages outside the menus and the HUD: a note that stays on screen, and the
// page that says the simulator could not start. Both work before the game's code has loaded.
const $ = (id) => document.getElementById(id);
const PLAY_HASH = '#play'; // an address that opens the main menu on Play (menus.js)
const CARRIED = 'settings'; // the settings an address carries for a browser that keeps nothing (settings.js carryQuery)

/** Play on the main menu, with no trip in the address: a direct link would only start the same trip again. */
export function chooseTripAddress({ pathname, search }) {
  const kept = new URLSearchParams(search).get(CARRIED);
  return `${pathname}${kept ? `?${new URLSearchParams({ [CARRIED]: kept })}` : ''}${PLAY_HASH}`;
}

/** Whether this page was opened to choose another trip. */
export const asksForPlay = () => window.location.hash === PLAY_HASH;

/** Go to Play with the trip left out. An address that differs only by its hash would not load again by itself. */
export function chooseAnotherTrip() {
  const address = chooseTripAddress(window.location);
  if (address.split('#')[0] !== window.location.pathname + window.location.search) return window.location.assign(address);
  window.history.replaceState(null, '', address);
  return window.location.reload();
}

/** Take the note down again, once what it was about has been put right. */
export function hideNotice() {
  $('notice').hidden = true;
}

/**
 * A note that stays on screen, for example when the track model is missing.
 * @param {string} text
 * @param {() => void} [again] what its "Try again" button does; without it there is no button
 */
export function showNotice(text, again) {
  delete $('notice').dataset.passing;
  $('notice').hidden = false;
  $('notice').textContent = text;
  if (!again) return;
  const button = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Try again' });
  button.addEventListener('click', again);
  $('notice').append(button);
}

/** A note that only tells something, for a while: not with the HUD off (hud.css), nor over a note the player must act on. */
export function showPassingNotice(text, ms) {
  if (!$('notice').hidden) return;
  showNotice(text);
  $('notice').dataset.passing = '';
  setTimeout(() => 'passing' in $('notice').dataset && hideNotice(), ms);
}

/** Whether the browser gave no 3D drawing (three.js WebGLRenderer): no other trip would start either. */
const lacksGraphics = (error) => /WebGL context/i.test(error?.message ?? '');

/** Why the simulator could not start, in plain words: no 3D drawing, a file that did not come, or something else. */
export function cannotStartWords(error) {
  if (lacksGraphics(error)) return 'This browser has 3D graphics turned off. Turn on hardware acceleration in its settings or open the game in another browser.';
  return /did not load|answered|centerline|fetch|import/i.test(error?.message ?? '')
    ? 'The train or route could not load. Check your connection and try again.'
    : 'The game could not start. Try reloading the page or opening it in another browser.';
}

/** Say why the simulator could not start, with the error itself behind Show details. */
export function showCannotStart(error) {
  console.error(error);
  showFatal(cannotStartWords(error), String(error?.message ?? error), !lacksGraphics(error));
}

/** Replace everything with a plain message, Try again, and Choose another trip for a trip that keeps failing, where another could start. */
function showFatal(text, details, offerTrips) {
  const button = (textContent, onClick, className = '') => {
    const made = Object.assign(document.createElement('button'), { type: 'button', className, textContent });
    made.addEventListener('click', onClick);
    return made;
  };
  const again = button('Try again', () => window.location.reload(), 'primary');
  const more = document.createElement('details');
  more.append(Object.assign(document.createElement('summary'), { textContent: 'Show details' }), Object.assign(document.createElement('pre'), { textContent: details }));
  const ways = Object.assign(document.createElement('div'), { className: 'fatal-ways' });
  ways.append(again);
  if (offerTrips) ways.append(button('Choose another trip', chooseAnotherTrip));
  $('fatal').replaceChildren(Object.assign(document.createElement('p'), { textContent: text }), ways, more);
  $('fatal').hidden = false;
  again.focus();
}
