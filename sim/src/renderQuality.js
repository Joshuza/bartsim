// How many pixels the sim draws: the Render quality setting, and Auto's adaptive resolution.
//
// On a retina screen three.js would draw at twice the window's size each way, four times the
// pixels of a 1x screen, and the film grade's buffer (half-float) follows it. Each quality level
// (qualityLevels.js) sets the pixel ratio and keeps it; Auto starts at Balanced's and moves between 1 and the
// screen's own, watching for missed frames: with vsync a frame on time takes one refresh
// (16.7 ms at 60 Hz, 8.3 ms on a 120 Hz display) whatever the load, so a frame well over that is
// the only sign of running out of time. The refresh is taken as the shortest typical frame seen
// so far. Plain arithmetic, so node tests it (test/renderQuality.test.js).
//
// Each level also sets the lighting effects: ambient occlusion (ambientOcclusion.js) and the
// sun's cascaded shadows (sunShadows.js). High has both in full, Balanced a coarser occlusion
// buffer and coarser shadows that end nearer, Light neither, and Best finer ones than High. Auto starts with High's effects; on missed
// frames it first gives up the windows' mirrors of the saloon (High's, then Balanced's, then none: in a seat they cost
// more than the rest of the picture's pixels, and they are only a reflection), then the pixel ratio, and the effects only
// once the ratio is at its floor. It raises them in the other order, so the light is the last thing a slow machine gives
// up. Its mirrors are drawn as sharp as its picture, not as the canvas it keeps at the most it may draw.
//
// How often it draws is the Frame rate setting (createFramePace). Outdoors a frame takes the GPU
// about as long as a 120 Hz screen allows, 8.3 ms, so at the screen's own rate frames kept missing,
// the train moved unevenly, and Auto gave up pixels and shadows without catching up.
// The steady rate draws every second refresh there: an even 60 a second, with time for both. On a screen whose rate
// 60 does not divide (75, 100, 144 Hz) it still draws 60 a second, one or two refreshes apart in turn.
// Behind the pause menu or the results it draws a few frames a second.

import { LEVELS } from './qualityLevels.js';

export const EFFECT_LEVELS = ['performance', 'balanced', 'high']; // the ones Auto moves between, lowest first
const MIRRORS = EFFECT_LEVELS.map((level) => LEVELS[level].mirrorScale); // Auto's mirror steps, lowest first (qualityLevels.js)

// Below this pixel ratio the grade's buffer is multisampled (4x, Balanced 2x), which keeps thin far-off edges
// from crawling.
// On an M5 at 1440x900 that costs up to 1 ms a frame at 1.5; at 2 it costs 4 to 6 ms, and the pixels are small enough without.
export const MSAA_BELOW_RATIO = 2;

const AUTO = {
  start: 'balanced', // the level whose pixel ratio Auto starts at
  startEffects: 'high', // and the effects it starts with
  windowS: 1, // judged over this much time
  missFactor: 1.4, // a frame this many refresh intervals long missed its refresh
  typicalAt: 0.25, // the screen's pace is a frame a quarter of the way up from the quickest: the quickest few are only told early
  minRefreshMs: 1000 / 144, // the fastest display it aims to keep up with
  // A change of sharpness can be seen, so it must be worth it:
  // Auto drops only after [a share of missed frames, passed in this many windows running], the worst share first.
  strain: [[0.5, 1], [0.1, 2], [0.03, 4]], // at 120 Hz the last is 4 uneven frames a second, which shows
  dropShare: 0.1, // more than this share of missed frames is slow
  dropFactor: 0.85,
  raiseShare: 0.01, // fewer than this share for the hold: try more pixels
  raiseFactor: 1.35, // Balanced to High in one step
  holdS: 4, // after the start, wait this long before raising; doubled each time a raise is undone
  afterDropS: 20, // and at least this long after a drop: a Mac busy with other work slows down and recovers in turns
  maxHoldS: 60,
  maxFailures: 2, // after this many undone raises, stay at or under the ratio that held, so the picture settles
  savingMs: 35, // a laptop saving power draws a steady 30 a second; anything slower than this is a busy machine
  evenShare: 1.15, // its slow frames are within this of its quick ones
  stepRatio: 0.05, // ratios are kept to steps of this, so a change is worth its buffer resize
};

const STEADY_MS = 1000 / 60; // the steady rate: 60 a second, kept to a clock so that the screen's rate does not change it
const SNAP = 0.03; // a screen within this share of 60, 120 or 240 Hz is taken to be that
const COVERED_MS = 1000 / 12; // behind the pause menu or the results the view hardly moves: a few frames a second keep it current
const PACE_TICKS = 32; // the screen's own rate is the middle one of this many gaps between its refreshes

/**
 * Which of the screen's refreshes to draw at.
 *
 * The steady rate keeps a clock of a frame every 16.7 ms and draws at the refresh nearest each tick of it. The browser
 * tells the times of the refreshes unevenly (on a 120 Hz MacBook Pro 6 to 10.5 ms apart, not 8.3), so the clock counts
 * whole refreshes of the screen's own rate: going by the times themselves drew some frames one refresh late, which
 * looked uneven and had Auto take 10 ms for the screen's pace. The screen's rate is learned again all the time,
 * so moving the window to another screen changes it.
 * 'covered' is for a view a menu covers, which needs only a few frames a second.
 * @returns {(now: number, rate: 'steady' | 'screen' | 'covered') => boolean} asked once a refresh, with its time in ms
 */
export function createFramePace() {
  let drawnAt = -Infinity;
  let owed = 0; // ms of the steady clock since its last frame
  let askedAt = null;
  let refreshMs = Infinity; // the screen's, from the middle of the last PACE_TICKS gaps
  let count = 0;
  const gaps = new Float64Array(PACE_TICKS); // reused: this runs at every refresh
  const learn = (gap) => {
    gaps[count++] = gap;
    if (count < PACE_TICKS) return;
    count = 0;
    refreshMs = gaps.sort()[PACE_TICKS / 2];
    // The middle gap of uneven times is a little off: on a 60, 120 or 240 Hz screen, taken as 8.4 ms in place of 8.33,
    // the steady clock gained a little every frame and drew one refresh early now and then. Near a whole share of
    // 1/60 s it is taken as that share.
    const share = Math.round(STEADY_MS / refreshMs);
    if (share >= 1 && Math.abs(share * refreshMs - STEADY_MS) < SNAP * STEADY_MS) refreshMs = STEADY_MS / share;
  };
  /** Whether the steady clock wants a frame at this refresh, `gap` ms after the last one (null at the first). */
  const steadyDue = (gap) => {
    if (gap === null) return true;
    const known = refreshMs < Infinity;
    // Whole refreshes, once the screen's rate is known: the browser's uneven times then change nothing.
    owed += known ? Math.max(1, Math.round(gap / refreshMs)) * refreshMs : gap;
    const early = known ? refreshMs / 2 : 0.45 * STEADY_MS; // the refresh nearest the clock's tick is the one to draw at
    if (owed < STEADY_MS - early) return false;
    owed = Math.min(owed - STEADY_MS, early); // a slow frame leaves no debt to be made up with frames close together
    return true;
  };
  return (now, rate) => {
    const gap = askedAt !== null && now > askedAt ? now - askedAt : null;
    if (gap !== null) learn(gap);
    askedAt = now;
    if (rate === 'steady' && !steadyDue(gap)) return false;
    if (rate === 'covered' && now - drawnAt < COVERED_MS - (refreshMs < Infinity ? refreshMs / 2 : 0)) return false;
    drawnAt = now;
    return true;
  };
}

const round = (r) => Math.round(r / AUTO.stepRatio) * AUTO.stepRatio;

/**
 * @returns {{
 *   configure(quality: string, screenRatio: number, renderScale: number, frameRate?: string): number,
 *   frame(frameMs: number, canTrimScenery?: boolean): number | null,
 *   readonly sceneryScale: number,
 *   readonly ratio: number,
 *   readonly canvasRatio: number,
 *   readonly effects: 'best' | 'high' | 'balanced' | 'performance',
 *   readonly mirrorScale: number,
 * }}
 *   configure sets the setting and returns the pixel ratio to draw at now; frame, called once a
 *   frame under Auto, returns the ratio when it changes the ratio, the effects or the mirrors, else null.
 */
export function createRenderQuality() {
  let quality = null; // none yet: the first configure starts Auto at its starting level
  let rate = null; // the Frame rate setting the refresh below was learned at
  let ratio = 1;
  let effects = AUTO.startEffects;
  let sceneryStep = 0; // background reach is reduced before lowering the resolution
  let floor = 1;
  let start = 1; // the ratio Auto starts at
  let ceiling = 1;
  let windowMs = 0;
  let frames = 0;
  let missed = 0;
  let sinceChangeS = 0;
  let holdS = AUTO.holdS;
  let lastWasRaise = false;
  let strain = 0; // how near the missed frames of the last windows are to a drop, at 1
  let heldRatio = 1; // the ratio before the last raise
  let heldEffects = effects; // the effects before it
  let failures = 0; // raises undone
  let settledRatio = Infinity; // no higher than this once maxFailures raises were undone
  let settledLevel = EFFECT_LEVELS.length - 1; // the same for the effects
  let mirror = MIRRORS.length - 1; // Auto's step in MIRRORS
  let heldMirror = mirror;
  let settledMirror = mirror; // a machine that settled its ratio or effects keeps the mirrors it had then
  let refreshMs = 1000 / 60;
  const windowFrames = [];

  return {
    configure(next, screenRatio, renderScale, frameRate = 'steady') {
      const changed = next !== quality || frameRate !== rate;
      quality = next;
      if (frameRate !== rate) {
        rate = frameRate;
        refreshMs = 1000 / 60;
        windowMs = frames = missed = windowFrames.length = 0;
      }
      const cap = (q) => Math.max(LEVELS[q].leastRatio, Math.min(screenRatio, LEVELS[q].mostRatio)) * renderScale;
      if (quality !== 'auto') {
        ratio = cap(quality);
        effects = quality; // each effect has its own numbers for each level
        return ratio;
      }
      ceiling = cap('high');
      floor = Math.min(1, ceiling);
      start = Math.max(floor, cap(AUTO.start));
      if (changed) {
        // Starting Auto, or Auto on a first visit: everything it judged before is forgotten, the frames of a half
        // judged second and the waits of undone raises too. The screen's pace stays: it has not changed.
        failures = 0;
        settledRatio = Infinity;
        settledLevel = EFFECT_LEVELS.length - 1;
        mirror = heldMirror = settledMirror = MIRRORS.length - 1;
        sceneryStep = 0;
        ratio = heldRatio = start;
        effects = heldEffects = AUTO.startEffects;
        windowMs = frames = missed = windowFrames.length = 0;
        strain = sinceChangeS = 0;
        holdS = AUTO.holdS;
        lastWasRaise = false;
      }
      ratio = Math.min(ceiling, Math.max(floor, ratio));
      return ratio;
    },

    frame(frameMs, canTrimScenery = false) {
      if (quality !== 'auto') return null;
      // A gap this long is a hidden tab or a stopped page, not a slow GPU: judge afresh from here.
      if (frameMs >= AUTO.windowS * 1000) {
        windowMs = frames = missed = windowFrames.length = 0;
        return null;
      }
      windowMs += frameMs;
      frames += 1;
      sinceChangeS += frameMs / 1000;
      windowFrames.push(frameMs);
      if (frameMs > refreshMs * AUTO.missFactor) missed += 1;
      if (windowMs < AUTO.windowS * 1000) return null;
      const share = missed / frames;
      windowFrames.sort((a, b) => a - b);
      const typical = windowFrames[Math.floor(windowFrames.length * AUTO.typicalAt)];
      const saving = typical < AUTO.savingMs && windowFrames[Math.floor(windowFrames.length * 0.9)] < typical * AUTO.evenShare;
      refreshMs = Math.max(AUTO.minRefreshMs, Math.min(refreshMs, typical));
      windowFrames.length = 0;
      windowMs = frames = missed = 0;
      let next = ratio;
      let nextEffects = effects;
      let nextMirror = mirror;
      const level = EFFECT_LEVELS.indexOf(effects);
      const windows = AUTO.strain.find(([over]) => share > over)?.[1];
      strain = windows ? strain + 1 / windows : 0;
      if (canTrimScenery && strain >= 1 && sceneryStep < 2) {
        sceneryStep += 1;
        strain = sinceChangeS = 0;
        holdS = Math.max(holdS, AUTO.afterDropS);
        return null; // only the background changed, so keep the existing render targets
      }
      if (strain >= 1) {
        // A raise that did not hold: go back to what did, and wait longer before the next try.
        const undone = lastWasRaise && sinceChangeS < holdS + AUTO.windowS * 2;
        holdS = Math.min(AUTO.maxHoldS, Math.max(AUTO.afterDropS, undone ? holdS * 2 : holdS));
        if (undone && ratio > heldRatio) {
          failures += 1;
          next = heldRatio;
          if (failures >= AUTO.maxFailures) [settledRatio, settledMirror] = [heldRatio, Math.min(settledMirror, heldMirror)];
        } else if (undone && effects !== heldEffects) {
          failures += 1;
          nextEffects = heldEffects;
          if (failures >= AUTO.maxFailures) [settledLevel, settledMirror] = [EFFECT_LEVELS.indexOf(heldEffects), Math.min(settledMirror, heldMirror)];
        } else if (undone && mirror > heldMirror) {
          failures += 1;
          nextMirror = heldMirror;
          if (failures >= AUTO.maxFailures) settledMirror = heldMirror;
        } else if (mirror > 0) nextMirror = mirror - 1;
        else next = Math.max(floor, round(ratio * AUTO.dropFactor));
        if (nextMirror === mirror && nextEffects === effects && Math.abs(next - ratio) < 0.01) nextEffects = EFFECT_LEVELS[Math.max(0, level - 1)];
        lastWasRaise = false;
      } else if (share < AUTO.raiseShare && sinceChangeS >= holdS) {
        const most = Math.min(ceiling, settledRatio);
        if (level < settledLevel) nextEffects = EFFECT_LEVELS[level + 1];
        else if (ratio < most - 0.01) next = Math.min(most, round(ratio * AUTO.raiseFactor));
        else if (mirror < settledMirror) nextMirror = mirror + 1;
        heldRatio = ratio;
        heldEffects = effects;
        heldMirror = mirror;
        lastWasRaise = next !== ratio || nextEffects !== effects || nextMirror !== mirror;
      }
      const same = Math.abs(next - ratio) < 0.01 && nextEffects === effects && nextMirror === mirror;
      // Nothing is left to give up and the frames are as slow as before, yet perfectly even: a laptop saving
      // power draws 30 a second whatever the sim does. That is the pace to keep, so start over from it.
      // A machine that was only slow misses that pace too, and comes back down to stay.
      if (same && share > AUTO.dropShare && saving) {
        refreshMs = typical;
        next = start;
        nextEffects = AUTO.startEffects;
        nextMirror = MIRRORS.length - 1;
        holdS = AUTO.holdS;
      } else if (same) return null;
      ratio = next;
      effects = nextEffects;
      mirror = nextMirror;
      sinceChangeS = 0;
      strain = 0;
      return ratio;
    },

    /** The scale of distant trees, traffic and neighborhoods. */
    get sceneryScale() {
      return quality === 'auto' ? [1, 0.75, 0.55][sceneryStep] : 1;
    },

    get ratio() {
      return ratio;
    },

    /** The canvas's own ratio: under Auto the most it may draw at, so that a change of ratio keeps the canvas. */
    get canvasRatio() {
      return quality === 'auto' ? ceiling : ratio;
    },

    get effects() {
      return effects;
    },

    /** The share of the canvas's width and height the windows' mirrors are drawn at (saloonGlass.js, DETAIL.mirrorScale). */
    get mirrorScale() {
      return quality === 'auto' ? (MIRRORS[mirror] * ratio) / ceiling : (LEVELS[quality]?.mirrorScale ?? 0);
    },
  };
}
