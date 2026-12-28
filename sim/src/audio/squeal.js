// Wheel squeal in tight curves: now and then a burst of real squeal, not a steady loop for as long as a curve
// lasts. The burst is the squeal recorded on the Oakland Wye (a tone near 3 kHz and its octave, about 10 s, growing and
// dying away). A burst may start anywhere along a curve, more often the tighter
// it is (AUDIO.squeal.everyM); one plays at a time, at the level the curve and the speed give (cues.js levels.squeal), so
// it fades as the curve opens out or the train stops.
// No Web Audio in burstChance, so node can test it (test/squealBursts.test.js).
import { AUDIO } from '../config.js';
import { END_S, fadeOutAndStop, glide, ONSET_S, playOnce } from './layers.js';

const MPS_PER_MPH = 0.44704;
// Each burst a little higher or lower, as a wheel's squeal is from curve to curve. Chosen: the Wye's own tone wandered
// from 2.86 to 3.13 kHz within its one burst, about this much each way.
const PITCH_SPREAD = 0.04;
const GLIDE_S = 0.2;

/**
 * The chance that a burst starts while the train covers `metres` with the squeal at `level` (0 to 1).
 * @param {number} level cues.js levels.squeal: how tight the curve is, and whether the train moves
 * @param {number} metres
 */
export const burstChance = (level, metres) => 1 - Math.exp((-level * metres) / AUDIO.squeal.everyM);

/**
 * Whether the listener is at a clip's place, going either way. A place is { from, toward, m: [first, last] }:
 * metres past station `from` toward station `toward`, as recorded.
 * @param {{from: string, toward: string, m: number[]} | undefined} place
 * @param {{from: string, toward: string, m: number, gapM: number} | null} between cues.js levels.between
 */
export function placedAt(place, between) {
  if (!place || !between) return false;
  const { from, toward, m, gapM } = between;
  const forward = from === place.from && toward === place.toward;
  const back = from === place.toward && toward === place.from;
  const along = forward ? m : back ? gapM - m : NaN;
  return along >= place.m[0] && along <= place.m[1];
}

// A curve's noise lasts while the train is in it. Recorded at one speed, a recording runs out while a slower
// train is still in the curve: it then carries on from this far into it, crossfading over REPEAT_S. Once the train is
// out of the curve, or slows under AUDIO.squeal.minMph, it dies away over LEAVE_S. Chosen, not measured: the Downtown
// Berkeley curve's first recording dies away by 14 dB in about a second as its train comes out.
const REPEAT_FROM = 0.25;
const REPEAT_S = 2;
const LEAVE_S = 1.5;

/** Start one pass of a placed clip from offset seconds, rising over riseS and ending without a click. */
function startPass(context, clip, destination, offset, riseS) {
  const now = context.currentTime;
  const source = context.createBufferSource();
  source.buffer = clip.buffer;
  const level = context.createGain();
  const until = now + clip.buffer.duration - offset;
  level.gain.value = 0;
  level.gain.setTargetAtTime(clip.gain, now, riseS / 3);
  level.gain.setValueAtTime(clip.gain, until - END_S);
  level.gain.linearRampToValueAtTime(0, until);
  source.connect(level).connect(destination);
  source.start(now, offset);
  return { source, gain: level.gain, until };
}

/** Let a pass go over glideS. */
function endPass(context, pass, glideS) {
  pass.gain.cancelScheduledValues(context.currentTime);
  fadeOutAndStop(context, pass.source, pass.gain, glideS);
}

/**
 * The wheel and flange noise heard at one place on the line: each clip plays from its start each time the
 * train goes by the place it was recorded, moving at least AUDIO.squeal.minMph, for as long as it is there.
 * @param {AudioContext} context
 * @param {{buffer: AudioBuffer, gain: number, place: object}[]} clips each at its level (engine.js levelOf)
 * @param {AudioNode} destination
 */
export function createPlacedBursts(context, clips, destination) {
  const played = clips.map(() => false); // played on this pass by its place
  const passes = clips.map(() => null); // what plays of each
  return {
    /** Recordings that came in later (engine.js bringIn): one for the curve the train is in waits for the next time. */
    add(more) {
      clips.push(...more);
      played.push(...more.map(() => true));
      passes.push(...more.map(() => null));
    },

    /** Once a frame, with cues.js levels.between and the train's speed. */
    update(between, speedMph) {
      clips.forEach((clip, k) => {
        const here = placedAt(clip.place, between);
        const moving = speedMph >= AUDIO.squeal.minMph;
        if (!here) played[k] = false;
        if (passes[k] && (!here || !moving)) {
          endPass(context, passes[k], LEAVE_S);
          passes[k] = null;
        } else if (here && moving && !played[k]) {
          passes[k] = startPass(context, clip, destination, 0, ONSET_S);
          played[k] = true;
        } else if (passes[k] && context.currentTime >= passes[k].until - REPEAT_S) {
          endPass(context, passes[k], REPEAT_S / 2); // 50 dB down by the time the recording ends
          passes[k] = startPass(context, clip, destination, REPEAT_FROM * clip.buffer.duration, REPEAT_S);
        }
      });
    },
  };
}

/**
 * @param {AudioContext} context
 * @param {{buffer: AudioBuffer, gain: number}[]} clips the squeal recordings, each at its level (engine.js levelOf)
 * @param {AudioNode} destination
 * @param {() => number} [random]
 */
export function createSquealBursts(context, clips, destination, random = Math.random) {
  const out = context.createGain();
  out.gain.value = 0;
  out.connect(destination);
  let busyUntil = -Infinity; // when the burst playing ends
  let lastS = null; // the context's time at the last update

  return {
    /** Recordings that came in later (engine.js bringIn). */
    add: (more) => void clips.push(...more),

    /**
     * Once a frame.
     * @param {number} speedMph
     * @param {number} level cues.js levels.squeal
     */
    update(speedMph, level) {
      const now = context.currentTime;
      const dt = lastS === null ? 0 : Math.max(now - lastS, 0);
      lastS = now;
      glide(context, out.gain, level, GLIDE_S);
      if (!clips.length || now < busyUntil || !(level > 0)) return;
      if (random() >= burstChance(level, speedMph * MPS_PER_MPH * dt)) return;
      const clip = clips[Math.floor(random() * clips.length)];
      const rate = 1 + PITCH_SPREAD * (2 * random() - 1);
      playOnce(context, clip.buffer, out, { gain: clip.gain, rate });
      busyUntil = now + clip.buffer.duration / rate;
    },
  };
}
