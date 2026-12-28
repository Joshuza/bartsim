// The reel behind the main menu: short shots of the game, looping, with no sound. The still picture
// shows first. The video is the first thing the page fetches, ahead of the game's own files (main.js),
// and takes the still's place as soon as the browser can play it through. The still is the video's
// first frame, so nobody sees the change: it simply starts to move. It stops while the tab is
// hidden or a screen without the reel is up. People who prefer reduced motion (lessMotion.js), or who save data,
// keep the still, and the video is never fetched.
// scripts/reel-cut.mjs cuts it from the trailer's takes and encodes it (scripts/reel.mjs filmed the cut before).
import { assetUrl } from '../assetUrl.js';
import { filmAddresses } from '../fileHost.js';
import { lessMotion } from './lessMotion.js';

// AV1 first, then HEVC, both at 1440p so the film stays sharp on a large high-density screen; H.264 at 1080p last.
// A browser takes the first it can play. A 1440p one is offered only where the browser says it decodes it smoothly and
// without draining the battery; a machine without hardware for it takes the next.
// With '' here the menu keeps its still picture. ?reel=/ui/reel_test plays another cut for one visit.
const REEL = '/ui/reel';
// Raised with every new cut, so no browser keeps an old one under the same name. The posters carry it too
// (menus.js, tripPicker.js, and written out in index.html).
export const REEL_VERSION = '1227a';
// The size and bitrate are what mediaCapabilities is asked about (as scripts/reel-cut.mjs encodes them).
const VERSIONS = [
  ['_av1.mp4', 'video/mp4; codecs="av01.0.12M.08"', { width: 2560, height: 1440, bitrate: 2_800_000 }],
  ['_hevc.mp4', 'video/mp4; codecs="hvc1.1.6.L150.90"', { width: 2560, height: 1440, bitrate: 3_000_000 }],
  ['_h264.mp4', 'video/mp4; codecs="avc1.640028"'],
];
const ASK_MS = 300; // the longest the choice waits for the browser's answer; after that every version is offered
/** The reel's files, for the list of what the site ships (scripts/site-files.mjs). */
export const reelFiles = (reel = REEL) => (reel ? VERSIONS.map(([ending]) => reel.slice(1) + ending) : []);

// The reel's head: its station and cab takes (held in scripts/reel-cut.mjs), 600 frames at 30 a second. Behind the screens
// after the title only these play, so a first ride and its loading screen never wait over a view from high up.
// test-models/reel.test.js keeps it equal to those shots.
export const HELD_S = 600 / 30;
const FRAME_S = 1 / 30;

const HEAD_START_MS = 3000; // the longest the game's files wait for the reel on a slow connection
const FADED_OUT_MS = 400; // the reel stops once it has faded out (base.css --fade-layer)

/** Whether this visitor should get the still picture only. */
function wantsStill() {
  return lessMotion() || Boolean(navigator.connection?.saveData);
}

/**
 * The versions this browser should be offered. Without mediaCapabilities, or with no answer in time, all of them in order;
 * the browser still skips any it cannot play.
 */
async function versionsHere() {
  const caps = navigator.mediaCapabilities;
  if (!caps) return VERSIONS;
  const fits = ([, contentType, size]) => !size || caps.decodingInfo({ type: 'file', video: { contentType, ...size, framerate: 30 } })
    .then(({ smooth, powerEfficient }) => smooth && powerEfficient);
  const late = new Promise((resolve) => setTimeout(resolve, ASK_MS, null));
  const answers = await Promise.race([Promise.all(VERSIONS.map(fits)), late]).catch(() => null);
  return answers ? VERSIONS.filter((_, i) => answers[i]) : VERSIONS;
}

/** How much of the video is in, in seconds of film. */
const secondsIn = ({ buffered }) => (buffered.length ? buffered.end(buffered.length - 1) : 0);
/** Whether the video is downloaded to its end, so that nothing fetched later can make it stop. */
const allIn = (video) => video.buffered.length > 0 && secondsIn(video) > video.duration - 0.5;

/**
 * @param {HTMLVideoElement} video laid over the still picture, see-through until it has the class "on"
 * @returns {{load(reel?: string): Promise<void>, show(on: boolean, held?: boolean): void, giveWay(): void}}
 *   load fetches the reel, and resolves once all of it is in or it has had its head start. After that, a reel that comes in
 *   slower than it plays is dropped and the still stays; show says whether a screen with the reel behind it is up,
 *   and held whether that screen keeps the reel to its head (HELD_S);
 *   giveWay drops a reel that cannot play through yet, so the connection is left to the trip
 */
export function createReel(video) {
  let shown = false;
  let ready = false; // enough is in to play it through
  let stopping = 0;
  let held = false;
  let headStartOver = () => {}; // Drive ends the film's head start
  let asking = false; // the browser is being asked which versions suit it
  let gaveWay = false;
  /** End the download and show the still picture again. */
  function drop() {
    ready = false;
    video.pause();
    video.classList.remove('on');
    video.replaceChildren();
    video.load(); // with no source left this ends the download
  }
  /**
   * Drop the film once it is seen to come in slower than it plays: it would stop again and again, and the game's
   * files wait for it. Timed from its first bytes, so a slow answer does not count against it.
   */
  function dropIfTooSlow() {
    const startedMs = performance.now();
    let first = null; // when the first of it was in, and how much
    video.addEventListener('progress', () => {
      const [now, s] = [performance.now(), secondsIn(video)];
      first ??= s > 0 ? { ms: now, s } : null;
      if (ready || allIn(video) || !first || !video.childElementCount || now - startedMs < HEAD_START_MS) return;
      if (s - first.s < (now - first.ms) / 1000) drop();
    });
    // It ran out of film while playing, whatever the browser had foreseen. A jump back to the start waits a moment too.
    video.addEventListener('waiting', () => !allIn(video) && video.childElementCount && video.currentTime > secondsIn(video) - 0.5 && drop());
  }
  /** Back to the start once past the head's last frame. */
  function keepHeld(mediaTime = video.currentTime) {
    if (held && mediaTime > HELD_S - 1.5 * FRAME_S) video.currentTime = 0;
  }
  // Each frame as it is shown, where the browser says so; else at its time updates, about four a second.
  const watch = () => video.requestVideoFrameCallback((_, { mediaTime }) => (keepHeld(mediaTime), watch()));
  if (video.requestVideoFrameCallback) watch();
  else video.addEventListener('timeupdate', () => keepHeld());
  function update() {
    clearTimeout(stopping);
    if (!ready) return;
    if (document.hidden) video.pause();
    else if (!shown) stopping = setTimeout(() => video.pause(), FADED_OUT_MS);
    else if (video.paused) {
      // Autoplay can be refused; the still picture stays then.
      video.play().then(() => video.classList.add('on')).catch(() => {});
    }
  }
  document.addEventListener('visibilitychange', update);
  return {
    load(reel = REEL) {
      if (!reel || video.childElementCount || asking || wantsStill()) return Promise.resolve();
      const playable = new Promise((resolve) => {
        video.addEventListener('canplaythrough', () => ((ready = true), update()), { once: true });
        video.addEventListener('progress', () => allIn(video) && resolve());
        setTimeout(resolve, HEAD_START_MS);
        headStartOver = resolve;
      });
      const offer = (versions) => {
        if (gaveWay) return;
        for (const [ending, type] of versions) {
          const address = assetUrl(`${reel}${ending}?v=${REEL_VERSION}`);
          for (const src of filmAddresses(`${reel}${ending}`.slice(1), address)) video.append(Object.assign(document.createElement('source'), { src, type }));
        }
        dropIfTooSlow();
        video.preload = 'auto';
        video.load();
      };
      if (!navigator.mediaCapabilities) offer(VERSIONS);
      else {
        asking = true;
        versionsHere().then((versions) => ((asking = false), offer(versions)));
      }
      return playable;
    },
    show(on, hold = false) {
      shown = on;
      held = hold;
      keepHeld();
      update();
    },
    giveWay() {
      headStartOver(); // the trip's files go first now
      gaveWay = true; // a film still being chosen is never fetched
      // One that plays through goes on behind the loading screen. Any other is dropped, so the ride gets the whole
      // line; quitting reloads the page, and the menu fetches it again then.
      if (ready || !video.childElementCount) return;
      drop();
    },
  };
}
