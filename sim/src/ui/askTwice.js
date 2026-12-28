// A key that throws the ride away asks first: the first press shows a note, and only a second one within a few seconds
// does it (R to restart). The note slides in and out by hudButtons.css, and shows with the HUD off too.
export const ASK_MS = 4000;

/**
 * @param {HTMLElement} note the words, in index.html
 * @param {() => void} act what the second press does
 * @returns {() => void} to call at each press
 */
export function createAskTwice(note, act) {
  let asking = 0; // the timer that takes the note down again
  const stop = () => {
    clearTimeout(asking);
    asking = 0;
    note.hidden = true;
  };
  return () => {
    if (asking) {
      stop();
      return act();
    }
    note.hidden = false;
    asking = setTimeout(stop, ASK_MS);
  };
}
