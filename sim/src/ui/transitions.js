// The fades between screens. menus.js calls these; the timings and the looks are in
// base.css (--fade-screen, --fade-long) and screens.css (#curtain, .screen, .layer).
//
//   fadeToBlack(), fadeFromBlack()  the black curtain over everything, for the big changes:
//                                   page load, the cab view appearing after loading, quitting
//   showScreen(top)                 one menu screen at a time: the old one fades and sinks out, then the
//                                   new one fades and rises in. Closing is the opening played backwards,
//                                   and a change of mind part way turns the motion round where it is.
//                                   Play covers the whole window, so it comes and goes straight over the title,
//                                   and the loading screen comes in as it goes
//   setLayer(element, on)           the film behind the title and the veil behind menus fade
//                                   in and out instead of appearing
// With Settings > Interface animation off, or a system that asks for less motion (the still-ui class, menus.js),
// everything switches at once: screens.css sets the durations to almost nothing, and the waits here follow it.
//
// The curtain never lifts before the type has loaded, so no text is ever seen in a stand-in
// font and then jumps (the faces base.css declares). On a slow connection it
// waits at most FONT_WAIT_MS and then shows the stand-in.
const FADE_LONG_MS = 800; // base.css --fade-long: the curtain
const SCREEN_MS = 160; // base.css --fade-screen: a screen arriving, or leaving the same way backwards
// Even at both ends, so backwards it is the same motion. The next screen starts as the last has this much left
// (its opacity then about a tenth), so the two are never both seen.
const SCREEN_EASE = 'cubic-bezier(0.45, 0, 0.55, 1)';
const SCREEN_MOVE = [
  { opacity: 0, translate: '0 12px' },
  { opacity: 1, translate: '0 0' },
];
const OVERLAP_MS = SCREEN_MS / 4;
// The trip screen has a ground of its own, so nothing shows through it: it starts at once, with no empty moment between,
// and only fades, as a shift would bare the film along the window's edge.
const COVERS = 'play';
const COVER_MOVE = SCREEN_MOVE.map(({ opacity }) => ({ opacity }));
// One variable file holds every weight and both widths, so loading one face of each family loads it.
const FONT_FACES = ['400 16px "Open Sans"', '600 16px "Open Sans Condensed"'];
const FONT_WAIT_MS = 4000;

const still = () => document.documentElement.classList.contains('still-ui');
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, still() ? 0 : ms));
const nextFrames = (count) =>
  new Promise((resolve) => {
    const step = (left) => (left <= 0 ? resolve() : requestAnimationFrame(() => step(left - 1)));
    step(count);
  });
const fontsLoaded = Promise.race([
  Promise.all(FONT_FACES.map((face) => document.fonts.load(face))).catch(() => {}),
  new Promise((resolve) => setTimeout(resolve, FONT_WAIT_MS)),
]);

const curtain = () => document.getElementById('curtain');

/** Fade everything to black. Resolves once the screen is black. */
export async function fadeToBlack() {
  curtain().classList.add('on');
  await wait(FADE_LONG_MS);
}

/**
 * Fade back from black, after `frames` animation frames have been drawn behind the curtain,
 * so the first thing seen is a finished frame (the 3D view with its models), never a blank one.
 * `lifting` is called as the black starts to clear.
 */
export async function fadeFromBlack(frames = 2, lifting = () => {}) {
  await Promise.all([nextFrames(frames), fontsLoaded]);
  lifting();
  curtain().classList.remove('on');
  await wait(FADE_LONG_MS);
}

const moves = new Map(); // screen element -> its motion, while it arrives or leaves

/** A screen's motion, `at` ms in (below 0 it waits, unseen); it is taken off once it has finished either way. */
function startMove(screen, at) {
  const move = screen.animate(screen.id === COVERS ? COVER_MOVE : SCREEN_MOVE, { duration: SCREEN_MS, easing: SCREEN_EASE, fill: 'both' });
  move.currentTime = at;
  move.onfinish = () => {
    if (moves.get(screen) !== move || move.playState !== 'finished') return; // turned round since
    moves.delete(screen);
    if (move.playbackRate < 0) {
      screen.hidden = true;
      screen.classList.remove('leaving');
    }
    move.cancel(); // its end is the screen's own look
  };
  moves.set(screen, move);
  return move;
}

function hideNow(screen) {
  moves.get(screen)?.cancel();
  moves.delete(screen);
  screen.hidden = true;
  screen.classList.remove('leaving');
}

/** Show the screen with this id (or none); whichever screen was showing leaves first. */
export function showScreen(top) {
  const quick = still();
  let goneIn = 0; // ms until the screens leaving now are all but gone
  for (const screen of document.querySelectorAll('.screen')) {
    screen.inert = screen.id !== top; // from the moment it starts to leave, so Tab never goes back into it
    if (screen.id === top || screen.hidden) continue;
    screen.classList.add('leaving');
    const move = moves.get(screen) ?? (quick ? null : startMove(screen, SCREEN_MS));
    if (!move || move.currentTime <= 0) {
      hideNow(screen); // not yet in sight
      continue;
    }
    move.playbackRate = -1; // keeps its place
    move.play();
    const covered = top === COVERS || (screen.id === COVERS && ['title', 'loading'].includes(top));
    if (!covered) goneIn = Math.max(goneIn, move.currentTime - OVERLAP_MS);
  }
  const screen = top ? document.getElementById(top) : null;
  if (!screen) return;
  screen.classList.remove('leaving');
  const move = moves.get(screen);
  if (quick) {
    move?.cancel();
    moves.delete(screen);
    screen.hidden = false;
  } else if (move) {
    move.playbackRate = 1; // part way out: back in from there
    move.play();
  } else if (screen.hidden) {
    screen.hidden = false;
    startMove(screen, -goneIn);
  }
}

/** Resolves once a screen shown now has finished arriving. */
export const screenArrived = () => wait(SCREEN_MS * 2 - OVERLAP_MS);

/** Fade a full-screen layer (the film, the veil) in or out. */
export function setLayer(element, on) {
  element.classList.toggle('on', on);
}
