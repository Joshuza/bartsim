// The calm music of the main menu and the screens opened from it. It fades out when a trip starts to load, so the
// cab has only the train's own sounds. Its quiet opening plays once and the rest loops. It follows the volume and mute settings and keeps playing in a hidden tab.
//
// Browsers allow sound only after the player's first click or key press, so the file (1.4 MB) is fetched then.
// Composed with ElevenLabs for this project; pipeline/audio/menu_music_loop.py cuts it and prints LOOP_FROM_S and LOOP_S.
import { assetUrl } from '../assetUrl.js';
import { quietOnLeaving } from '../audio/firstClick.js';

const MUSIC_URL = '/ui/menu_music.m4a';
export const LOOP_S = 79.997979;
const LOOP_FROM_S = 16.2; // the end of the loop is inside the half second of extra music at the end of the file
const GAIN = 0.5; // of the volume setting, under the buttons' clicks
const FADE_S = 0.6; // a fade is 95% done after three of these
const FADED_MS = 4000;
const BUFFER_S = 0.2; // asked for, the browser gives what it can: nobody waits for a note, and a busy computer does not break the music up

/**
 * @param {() => {volume: number, muted: boolean}} getSettings
 * @param {(tell: () => void) => void} [whenAllowed] tells when the browser lets the page play sound (audio/firstClick.js)
 * @returns {{show(on: boolean): void, update(): void}} show says whether the menu is up; update follows a changed setting
 */
export function createMenuMusic(getSettings, whenAllowed = () => {}) {
  let shown = false;
  let pressed = false; // the browser allows sound now
  let playing = null; // {context, gain, download} from the first note until it has faded out
  let closing = 0;

  async function start() {
    const context = new AudioContext({ latencyHint: BUFFER_S });
    const gain = context.createGain();
    gain.gain.value = 0;
    quietOnLeaving(context, gain.gain);
    const download = new AbortController();
    playing = { context, gain, download };
    const response = await fetch(assetUrl(MUSIC_URL), { signal: download.signal });
    if (!response.ok) throw new Error(`${MUSIC_URL} answered ${response.status}`);
    const bytes = await response.arrayBuffer();
    if (playing?.context !== context) return; // a trip was chosen meanwhile
    playing.download = null; // all in
    const buffer = await context.decodeAudioData(bytes);
    const source = context.createBufferSource();
    Object.assign(source, { buffer, loop: true, loopStart: LOOP_FROM_S, loopEnd: LOOP_FROM_S + LOOP_S });
    source.connect(gain).connect(context.destination);
    source.start();
  }

  function update() {
    const { volume, muted } = getSettings();
    const level = shown && !muted ? GAIN * volume : 0;
    if (level && pressed && !playing) {
      const asked = start();
      const mine = playing;
      asked.catch((error) => {
        if (error.name === 'AbortError') return;
        console.warn('The menu music did not load.', error);
        if (playing !== mine) return;
        clearTimeout(closing);
        playing = null; // asked for again at the next screen of the menu
        mine?.context.close();
      });
    }
    if (!playing) return;
    const { context, gain, download } = playing;
    if (!shown && download) { // not all in when the trip starts: the trip's files get the line, and the next menu fetches it again
      playing = null;
      download.abort();
      context.close();
      return;
    }
    if (level && context.state === 'suspended') context.resume();
    gain.gain.setTargetAtTime(level, context.currentTime, FADE_S);
    clearTimeout(closing);
    if (shown) return;
    closing = setTimeout(() => {
      playing = null;
      context.close(); // the decoded music takes about 30 MB
    }, FADED_MS);
  }

  const press = () => {
    if (pressed && playing?.context.state !== 'suspended') return;
    pressed = true;
    update();
  };
  for (const name of ['pointerdown', 'pointerup', 'keydown']) document.addEventListener(name, press, { capture: true });
  whenAllowed(press); // back on the menu after a drive, a browser that remembers the click needs no other
  document.addEventListener('visibilitychange', update);

  return {
    show(on) {
      shown = on;
      update();
    },
    update,
  };
}
