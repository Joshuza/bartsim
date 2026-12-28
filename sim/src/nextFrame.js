// Spreading long work over frames, so the picture keeps moving while scenery loads and builds.
// Used by scene.js, landmarks.js, splitByPlace.js and stationProbe.js. Reads and writes nothing.
//
// All such work shares one budget a frame. Each load used to keep its own, so when ten models became ready
// together a frame did ten shares: frames of 100 to 133 ms at the start of a trip in Oakland.

const LONGEST_WAIT_MS = 250;

const drawsNoFrames = () => Boolean(globalThis.document?.hidden) || typeof requestAnimationFrame !== 'function'; // a hidden tab, or tests in node

/** Lets the browser run its other tasks first: timers, clicks and downloads. A hidden tab's timers wait a second, this does not. */
function nextTask() {
  return new Promise((resolve) => {
    const { port1, port2 } = new MessageChannel();
    port1.onmessage = () => {
      port1.close();
      resolve();
    };
    port2.postMessage(null);
  });
}

/**
 * Resolves at the next drawn frame, for work that is spread over frames so the picture keeps moving. A hidden tab
 * draws none, and the train goes on there (game.js): the work then goes straight on, so the scenery is ready when the
 * player comes back, but as a new task: answered at once, a loop that waits here never let the page do anything
 * else, and it hung for good. The timer is for a tab that is hidden during the wait.
 */
export function nextFrame() {
  if (drawsNoFrames()) return nextTask();
  return new Promise((resolve) => {
    requestAnimationFrame(resolve);
    setTimeout(resolve, LONGEST_WAIT_MS);
  });
}

/**
 * A job that may be asked for at any time and is done once: not twice at a time, only while it is `wanted`, and again after
 * `retryMs` when it failed.
 * @param {() => Promise<void>} job
 * @param {() => boolean} wanted
 * @param {number} retryMs
 * @param {(error: unknown) => void} report
 * @returns {() => Promise<void>} ask for it
 */
export function keepTrying(job, wanted, retryMs, report) {
  let busy = false;
  let done = false;
  return async function ask() {
    if (busy || done || !wanted()) return;
    busy = true;
    try {
      await job();
      done = wanted(); // no longer wanted halfway, it may have stopped short
    } catch (error) {
      report(error);
      setTimeout(ask, retryMs);
    } finally {
      busy = false;
    }
  };
}

const LATER_MS = 30_000;
const LOST = /did not load|(answered|responded with) 5\d\d/; // steadyFetch.js after its three tries, or a server that is down

/**
 * Bring in something the ride can start without. When its download is lost it is asked for again every `retryMs`; any other
 * fault is told once, as part of it may stand in the scene by then. A picture that fails gives an event, not an Error.
 * @param {() => Promise<unknown>} load downloads everything before it adds anything to the scene
 * @param {(error: unknown) => void} report
 * @param {number} [retryMs]
 * @returns {Promise<void>} after the first try
 */
export function bringLater(load, report, retryMs = LATER_MS) {
  const job = () => load().catch((error) => {
    if (!(error instanceof Error) || LOST.test(error.message)) throw error;
    report(error);
  });
  return keepTrying(job, () => true, retryMs, report)();
}

export const SLICE_MS = 4; // the work done in one frame while driving, of the 16.7 ms a frame has

// A share for each this many ms a frame takes. At 5 frames a second one share a frame brought a tenth of the scenery it
// brings at 60, and the train ran past its end: no track, no houses. At most six: 24 ms of work in a frame of 200.
const SHARE_EVERY_MS = 33;
const MOST_SHARES = 6;

let spentMs = 0; // the spread-out work done in this frame so far, by every caller together
let lastFrameMs = 0;
let shares = 1; // what a frame has now
let sharesLeft = 1; // of this frame, the one being used among them
let resetting = false;
let restFrames = 0; // frames after this one with no spread-out work in them

/** Say how long the last frame took (game.js). One long frame is a hitch and changes nothing; two in a row are a slow computer. */
export function frameTook(ms) {
  shares = Math.max(1, Math.min(Math.floor(Math.min(ms, lastFrameMs) / SHARE_EVERY_MS), MOST_SHARES));
  lastFrameMs = ms;
}

/** Count `ms` of work done in this frame; the count starts again at the next frame. */
export function spend(ms) {
  spentMs += ms;
  if (resetting) return;
  resetting = true;
  // Asked before any caller waits on the same frame, so the count is back to 0 when they go on.
  const reset = () => {
    if (restFrames > 0) {
      restFrames -= 1;
      nextFrame().then(reset);
      return;
    }
    spentMs = 0;
    sharesLeft = shares;
    resetting = false;
  };
  nextFrame().then(reset);
}

/**
 * A shader was drawn for the first time in this frame, which costs the graphics card up to 70 ms: nothing else is done in
 * it or in the few after it, for the card is some frames behind and two shaders 2 frames apart held one for 183 ms. A slow
 * computer's frames are long, so there one is enough and the scenery still comes before the train. With one in every frame, their long frames passed for a slow computer's and got more shares, so two
 * shaders were drawn in each and a station ahead held the picture for up to 167 ms at a time.
 */
export function spendNewShader() {
  sharesLeft = 1;
  restFrames = shares > 1 ? 1 : 3;
  spend(Infinity);
}

/**
 * Wait until this frame has room for more work: less than `budgetMs` of it done so far, by every caller. A frame with
 * none done yet always has room, so the work goes on at a step a frame however small the budget.
 * @param {number} budgetMs the caller's share of a frame; with others it may run past it by one step
 */
export async function frameRoom(budgetMs) {
  while (spentMs > 0 && spentMs >= budgetMs) {
    if (sharesLeft > 1) {
      sharesLeft -= 1;
      spentMs = 0;
    } else {
      await nextFrame();
      if (drawsNoFrames()) spentMs = 0; // no frame will come to share out, and the count may be waiting for one
    }
  }
}

/** A function to call between steps of long work: it waits for the next frame once this one has had its share. */
export function createRest(sliceMs = SLICE_MS) {
  let started = performance.now();
  return async () => {
    spend(performance.now() - started);
    await frameRoom(sliceMs);
    started = performance.now();
  };
}
