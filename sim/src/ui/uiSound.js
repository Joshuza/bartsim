// The click of the menu buttons. Pressing a button plays a real switch going down, and
// letting go plays it coming back up, so a button has a little travel to it instead of
// snapping. Moving through a menu with the keys or a gamepad plays the release click softly.
//
// The recording is "*clickick* Switch" by stephan, public domain, from Wikimedia Commons
// (https://commons.wikimedia.org/wiki/File:Clickick_switch.ogg). It holds the switch's two
// clicks; assets/ui/menu_click.wav is that recording trimmed to the two clicks (press at the
// start, release from RELEASE_AT_S), mixed to mono and raised 9 dB. Nothing else was changed.
//
// The clicks follow the volume and mute settings. Browsers allow sound only after the
// player's first click or key press, so the player starts then; the file is fetched and decoded as the page opens,
// so the first click is heard too. If it does not load, the menus stay silent and say so once in the console.
import { assetUrl } from '../assetUrl.js';
import { CLICK_BUFFER_S } from '../audio/firstClick.js';

const CLICK_URL = '/ui/menu_click.wav';
const RELEASE_AT_S = 0.15; // the second click in the trimmed file
const CLICK_S = 0.15;
const GAIN = { press: 0.45, release: 0.3, move: 0.12 };
const KEY_RELEASE_DELAY_MS = 70; // a key press plays both clicks, this far apart
const SAME_CLICK_MS = 40; // a label's click reaches its input too; count those as one
// A label round a radio is a choice's button, and one round a check box is a switch. #next is the next-stop sign, which opens the
// timetable; #trip-from is the start station, pressed from the keys or a gamepad.
const PRESSABLE = 'button:not(:disabled), summary, #next, #trip-from, label:has(> input[type="checkbox"]), label:has(> input[type="radio"])';

let context = null;
let buffer = null;
let settings = () => ({ volume: 1, muted: false });
let pointerDownAt = -Infinity;
let lastClickAt = -Infinity;

function load() {
  if (context) return;
  // A small buffer of its own (audio/firstClick.js), so a click comes about 77 ms after the press. Between clicks this
  // player has nothing to run dry on.
  try {
    context = new AudioContext({ latencyHint: CLICK_BUFFER_S });
  } catch (error) {
    console.warn('This browser gives the page no sound, so the menus are silent.', error);
    return;
  }
  fetch(assetUrl(CLICK_URL))
    .then((response) => {
      if (!response.ok) throw new Error(`${CLICK_URL} answered ${response.status}`);
      return response.arrayBuffer();
    })
    .then((bytes) => context.decodeAudioData(bytes))
    .then((decoded) => (buffer = decoded))
    .catch((error) => console.warn('The menu click did not load, so the menus are silent.', error));
}

function play(part) {
  const { volume, muted } = settings();
  if (!buffer || muted || volume <= 0) return;
  if (context.state === 'suspended') context.resume();
  const gain = context.createGain();
  gain.gain.value = GAIN[part] * volume;
  const source = context.createBufferSource();
  source.buffer = buffer;
  source.connect(gain).connect(context.destination);
  source.start(0, part === 'press' ? 0 : RELEASE_AT_S, CLICK_S);
}

/** The switch going down and coming back up, for a press the page's buttons do not see: a station's name on the Play map (playMap.js). */
export const playPressClick = () => play('press');
export const playReleaseClick = () => play('release');

/** The whole switch, for a press with no pointer. Esc plays it as the Back button does, once if it is the button that goes back. */
export function playKeyClick() {
  const now = performance.now();
  if (now - lastClickAt < SAME_CLICK_MS) return;
  lastClickAt = now;
  play('press');
  setTimeout(() => play('release'), KEY_RELEASE_DELAY_MS);
}

/** A soft click for moving through a menu with the keys or a gamepad (ui/input.js). */
export const playMoveClick = () => play('move');

/** Start listening for presses. getSettings returns the current {volume, muted}. */
export function installUiSound(getSettings) {
  settings = getSettings;
  load(); // the player waits, suspended, for the first click or key, which resumes it (play)
  document.addEventListener('keydown', () => context?.state === 'suspended' && context.resume(), { capture: true });
  document.addEventListener(
    'pointerdown',
    (event) => {
      if (context?.state === 'suspended') context.resume();
      if (!event.target.closest?.(PRESSABLE)) return;
      pointerDownAt = performance.now();
      play('press');
    },
    { capture: true },
  );
  document.addEventListener(
    'click',
    (event) => {
      if (!event.target.closest?.(PRESSABLE)) return;
      const now = performance.now();
      // From the keyboard or a gamepad, whose clicks count 0 (UIEvent.detail,
      // https://developer.mozilla.org/en-US/docs/Web/API/UIEvent/detail): no pointer went down, so play the whole switch.
      if (!(event.detail > 0 && now - pointerDownAt < 1000)) return playKeyClick();
      if (now - lastClickAt < SAME_CLICK_MS) return;
      lastClickAt = now;
      play('release');
    },
    { capture: true },
  );
}
