// Browsers keep a page silent until the player's first click or key press. This hears that press wherever it comes, on
// the menu as a rule, and unlocks the player the train's sound is made with later, so nobody has to click twice.
//
// A page that Restart or Quit has reloaded asks at once: a browser that remembers the click from before (Chrome does)
// lets it play without another. One that does not, waits for the next press.
import { PHONE_TEST } from '../phoneTest.js';

const PRESSES = ['pointerdown', 'pointerup', 'touchend', 'keydown']; // a finger coming down does not count, lifting it does: on an iPhone the touch's own end (WebKit bug 149367)

/**
 * @param {{target: EventTarget, makeContext: () => AudioContext, cameFromGame: boolean}} page
 *   cameFromGame: this page was opened from the game itself
 */
export function createFirstClick({ target, makeContext, cameFromGame }) {
  let context = null;
  let allowed = false;
  const waiting = [];

  function allow() {
    if (allowed) return;
    allowed = true;
    for (const name of PRESSES) target.removeEventListener(name, ask, { capture: true });
    for (const tell of waiting.splice(0)) tell();
  }
  function ask(event) {
    if (event?.repeat) return; // a key held down is one press
    try {
      context ??= makeContext();
    } catch (error) {
      console.warn('This browser gives the page no sound; the game runs silent', error);
      return; // the next press tries again
    }
    context.resume().then(allow, (error) => console.error('The sound could not start', error));
  }
  for (const name of PRESSES) target.addEventListener(name, ask, { capture: true });
  if (cameFromGame) ask();

  return {
    /** The player for the train's sound, the same one all through the visit. */
    context: () => (context ??= makeContext()),
    /** Calls tell once the browser lets the page play sound, at once if it already does. */
    whenAllowed(tell) {
      if (allowed) tell();
      else waiting.push(tell);
    },
  };
}

const LEAVING_FADE_S = 0.03; // the fade to silence (30 to 50 ms hides the cut and is not heard as a fade)
const LEAVING_MARGIN_S = 0.01; // one more render block or so, for the last of the fade to leave the player
const LEAVING_WAIT_MAX_S = 0.25; // the longest the page is held: the menu music's player has 0.17 s in hand
const STAYED_MS = 1000; // a beforeunload with no pagehide this long after it: the page stayed
const BACK_S = 0.05; // the sound comes back over this long

/**
 * A page that reloads or closes cuts its sound off in the middle of a wave, which pops. Music still playing
 * when a tab closed gave a burst of crackling. So the sound ramps down to silence just before, and the page
 * waits for the ramp and for the sound the player already has in hand (its baseLatency) to go out: the sound plays
 * on its own thread meanwhile. Closing a tab fires pagehide but not always beforeunload, so both start it. If the
 * page stays after all (a beforeunload with no leaving, or a page back from the back-forward cache), the sound comes
 * back; never while the page is going.
 * @param {AudioContext} context
 * @param {AudioParam} gain of everything the context plays
 * @param {EventTarget} [target] the window
 */
export function quietOnLeaving(context, gain, target = globalThis) {
  let level = null; // the level before the fade, while the sound is down for leaving
  let stayed = 0;
  function quiet() {
    if (context.state !== 'running' || level !== null) return;
    level = gain.value;
    gain.setTargetAtTime(0, context.currentTime, LEAVING_FADE_S / 5); // a glide: a short ramp is over before a larger buffer takes it up, a cut
    // The fade starts with the next buffer to be made, and is heard once the one in hand has gone out.
    const waitS = Math.min(LEAVING_FADE_S + 2 * (context.baseLatency || 0) + LEAVING_MARGIN_S, LEAVING_WAIT_MAX_S);
    const until = performance.now() + waitS * 1000;
    while (performance.now() < until); // the page is going: nothing else is kept waiting
  }
  function back() {
    clearTimeout(stayed);
    if (level === null) return;
    gain.setTargetAtTime(level, context.currentTime, BACK_S / 3);
    level = null;
  }
  target.addEventListener?.('beforeunload', () => {
    quiet();
    stayed = setTimeout(back, STAYED_MS);
  });
  target.addEventListener?.('pagehide', () => {
    clearTimeout(stayed); // it is going after all
    quiet();
  });
  target.addEventListener?.('pageshow', back);
}

/**
 * A pause stops the player, and stopped in the middle of a wave it pops as a closing page does. So hold()
 * glides the sound down first and stops the player once the fade has gone out; release() starts it again and glides
 * the sound back up. A release before the stop calls the stop off, so a quick pause and unpause is never left silent.
 * A player that starts during a pause, asked to before it, is stopped again. One that stops without a pause (a phone
 * call, another device) is started again: at once if the browser lets it, else by wake() at the next press.
 * @param {AudioContext} context
 * @param {AudioParam} gain a gain of its own on everything the context plays, at 1 when not held
 */
export function holdSound(context, gain) {
  let stopping = 0;
  let held = false;
  let hasRun = context.state === 'running';
  const start = () => context.resume().catch((error) => console.warn('The browser keeps the sound stopped for now', error));
  context.addEventListener?.('statechange', () => {
    if (context.state === 'running') {
      hasRun = true;
      if (held && !stopping) context.suspend();
    } else if (hasRun && !held && context.state !== 'closed') start();
  });
  return {
    hold() {
      held = true;
      if (stopping) return;
      gain.cancelScheduledValues(context.currentTime);
      gain.setTargetAtTime(0, context.currentTime, LEAVING_FADE_S / 5);
      if (context.state !== 'running') return;
      const waitS = LEAVING_FADE_S + 2 * (context.baseLatency || 0) + LEAVING_MARGIN_S;
      stopping = setTimeout(() => {
        stopping = 0;
        context.suspend();
      }, waitS * 1000);
    },
    release() {
      held = false;
      clearTimeout(stopping);
      stopping = 0;
      if (context.state !== 'running') start(); // paused by us, or on a phone by a call
      gain.cancelScheduledValues(context.currentTime);
      gain.setTargetAtTime(1, context.currentTime, BACK_S / 3);
    },
    /** A click or key press: start a player that stopped, but not one that is paused. */
    wake() {
      if (!held && context.state !== 'running') start();
    },
  };
}

// Sound in hand, asked for; the browser gives what it can. With 0.08 Chrome keeps 80 ms, and a horn or a door is heard
// about 200 ms after the press. Smaller ran dry on ordinary rides: 'interactive' (5 ms) every few seconds, 0.02 (21 ms)
// about once in 300 s, and each time can be a pop. 0.04 is not proven on a real device:
// the test browsers no longer open the speakers. The menu clicks keep their own player at
// CLICK_BUFFER_S, made once and kept running from the first press (ui/uiSound.js), so a click opens nothing; between
// clicks it has nothing to run dry on.
export const BUFFER_S = 0.08;
const PHONE_SAMPLE_RATE = 24000;
export const CLICK_BUFFER_S = 0.02;

/** The page's own. Started by main.js, before anything can be clicked. */
let first = null;
export function firstClick() {
  first ??= createFirstClick({
    target: window,
    // On the test version for phones every decoded sound takes half the memory at 24 kHz, as all of it is held for the
    // ride (76 MB at 48 kHz); the voices are 11 kHz files already.
    makeContext: () => new AudioContext({ latencyHint: BUFFER_S, ...(PHONE_TEST ? { sampleRate: PHONE_SAMPLE_RATE } : {}) }),
    cameFromGame: document.referrer.startsWith(window.location.origin + window.location.pathname),
  });
  return first;
}
