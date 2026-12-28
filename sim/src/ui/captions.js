// The words of the announcement being said, low on the screen, for players without sound or who cannot hear it
// (Settings, Sound; off unless picked). audio/speech.js knows what is being said; hud.css places the line.

/**
 * Call once a frame. The page is touched only when something changes.
 * @param {HTMLElement} box #caption in index.html
 * @param {string} words what is being said, or '' for nothing
 * @param {string} view the camera's view: in the cab the line keeps clear of the console
 */
export function showCaption(box, words, view) {
  if (box.hidden !== !words) box.hidden = !words;
  if (!words) return;
  if (box.dataset.view !== view) box.dataset.view = view;
  if (box.firstElementChild.textContent !== words) box.firstElementChild.textContent = words;
}
