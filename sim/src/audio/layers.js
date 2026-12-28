// Web Audio building blocks for the engine (engine.js):
//   - a clip bank: looping clips made at different train speeds, crossfaded so the
//     one nearest the current speed is heard, each nudged in playback rate by at most
//     AUDIO.motorRateRange so the pitch follows the speed between clips; several clips
//     of one speed take turns, so a short loop never repeats audibly;
//   - reverb impulse responses for each kind of space;
//   - one-shot playback.
// A frame can be late, and what it asks for at "now" then reaches the sound's own thread when that moment is past. A ramp
// whose end is past jumps to its end, a pop; a glide (setTargetAtTime) starts from wherever the level is. So every change
// at "now" is a glide, and nothing is cut off before it has had time to die away (fadeOutAndStop).
import { AUDIO } from '../config.js';

const SMOOTHING_S = 0.12; // gain and rate changes glide over about this long, so nothing clicks
// Loops start and end this far inside the file: compressed audio can carry a few
// milliseconds of encoder padding at each end, which would tick on every repeat.
const LOOP_TRIM_S = 0.03;
const LOOP_SEAM_S = 0.25; // the end of a loop fades into its beginning over this long
export const ONSET_S = 0.004; // a one-off sound cut from a running recording rises over about this long, so its first sample does not tick
const LATE_S = 0.5; // the longest a frame is expected to be held
export const END_S = 0.01; // and out

const loopPoints = new WeakMap(); // the loops whose seam is made, with where they start and end (s)

/**
 * Make a buffer repeat without a pop, once: the last LOOP_SEAM_S before its end fades into what comes just before
 * its start, so the jump back lands on the next sample of the same sound. Changes the buffer in place, as a copy of
 * every loop would take many megabytes. The sample past its end becomes the one it jumps back to, as Safari reads
 * it whenever a loop plays faster or slower than recorded: a tick each time round.
 * @param {AudioBuffer} buffer
 * @param {[number, number]} [part] the seconds of it that loop, instead of nearly all
 * @returns {{start: number, end: number}} where to loop, in seconds
 */
export function seamlessLoop(buffer, part) {
  const made = loopPoints.get(buffer);
  if (made) return made;
  const { sampleRate, duration } = buffer;
  const trim = Math.min(LOOP_TRIM_S, duration / 8);
  const [from, end] = (part ?? [trim, duration - trim]).map((s) => Math.round(s * sampleRate));
  const seam = Math.round(Math.min(LOOP_SEAM_S * sampleRate, (end - from) / 4));
  for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
    const data = buffer.getChannelData(channel);
    for (let i = 0; i < seam; i++) {
      const t = ((i + 1) / seam) * (Math.PI / 2); // equal power, as the two stretches are different noise
      data[end - seam + i] = data[end - seam + i] * Math.cos(t) + data[from + i] * Math.sin(t);
    }
    data[end] = data[from + seam];
  }
  const points = { start: (from + seam) / sampleRate, end: end / sampleRate };
  loopPoints.set(buffer, points);
  return points;
}

/** Let a one-off sound in over ONSET_S. It is silent until then, as the browser may start it a sample before `when`: a tick. */
export function fadeIn(gainParam, when, gain) {
  gainParam.value = 0;
  gainParam.setTargetAtTime(gain, when, ONSET_S / 3);
}

/** Let a sound go: it fades over glideS and stops once nothing is left to hear, also when this frame is late. */
export function fadeOutAndStop(context, source, gainParam, glideS) {
  glide(context, gainParam, 0, glideS);
  source.stop(context.currentTime + 3 * glideS + LATE_S); // 9 of the fade's time constants
}

/** Let a one-off sound in, and out again as it ends: a recording that stops dead ends in a click. */
export function fadeInAndOut(gainParam, when, until, gain) {
  fadeIn(gainParam, when, gain);
  gainParam.setValueAtTime(gain, Math.max(until - END_S, when + ONSET_S));
  gainParam.linearRampToValueAtTime(0, until);
}

/**
 * Start a buffer looping, silent, at a random point (so two copies never line up).
 * @returns {{source: AudioBufferSourceNode, gain: GainNode}}
 */
export function startLoop(context, buffer, destination) {
  const source = context.createBufferSource();
  source.buffer = buffer;
  source.loop = true;
  const { start, end } = seamlessLoop(buffer);
  source.loopStart = start;
  source.loopEnd = end;
  const gain = context.createGain();
  gain.gain.value = 0;
  source.connect(gain).connect(destination);
  source.start(0, start + Math.random() * (end - start));
  return { source, gain };
}

/**
 * A value, or the most its AudioParam can hold: a filter ends at half the output's rate, 8 or 12 kHz in a Bluetooth
 * headset in a call, and Chrome logs a warning each time one is set above that. It sounds the same.
 */
export const within = (param, value) => Math.min(value, param.maxValue ?? Infinity);

/** Glide an AudioParam to a value. */
export function glide(context, param, value, seconds = SMOOTHING_S) {
  param.setTargetAtTime(within(param, value), context.currentTime, seconds / 3);
}

/**
 * A glide for a level that seldom changes, on a node that is often not playing: asked every frame, it sets the level
 * only when that changes. Safari keeps every change on such a node until it plays again.
 * @param {AudioContext} context
 * @param {AudioParam} param set by nothing else
 * @param {number} seconds
 * @returns {(value: number) => void}
 */
export function createGlide(context, param, seconds) {
  let target = null;
  return (value) => {
    if (value === target) return;
    target = value;
    glide(context, param, value, seconds);
  };
}

/**
 * Looping clips recorded at known speeds, crossfaded by speed. Clips of the same speed are
 * variants of one sound: one plays at a time, and every VARIANT_HOLD_S or so the bank
 * crossfades to another variant (never the one just heard, when there are two or more), from a
 * random point in it. The level and pitch of each speed's sound also wander slowly, so nothing
 * repeats audibly even though each clip is only a few seconds long.
 * @param {AudioContext} context
 * @param {{buffer: AudioBuffer, speedMph: number, gain: number, rmsDb?: number}[]} clips (rmsDb: the clip's own level)
 * @param {AudioNode} destination
 * @param {{wanderDb?: number}} [options] how far the level wanders (LEVEL_WANDER_DB unless a sound is steadier)
 */
export function createClipBank(context, clips, destination, { wanderDb = LEVEL_WANDER_DB } = {}) {
  const groups = groupBySpeed(clips).map((group, g) => {
    const output = context.createGain();
    output.gain.value = 0;
    output.connect(destination);
    return { ...group, output, current: null, index: -1, changeAt: 0, phase: g * 1.7, powered: 0 };
  });
  const weights = new Float64Array(groups.length);
  // What the train is doing (coasting or under power) once it has held for DRIVE_SETTLE_S, and what it did last update.
  let drive;
  let driveSeen;
  let driveSince = 0;
  let updatedAt = context.currentTime;

  /** Start a variant of a group, fading it in while the one before fades out. */
  function change(group, now, rate) {
    group.index = variantFor(group.clips, group.index, drive, Math.random);
    const clip = group.clips[group.index];
    const voice = startLoop(context, clip.buffer, group.output);
    voice.source.playbackRate.value = rate;
    voice.gain.gain.setTargetAtTime(clip.gain, now, VARIANT_CROSSFADE_S / 3);
    if (group.current) {
      const old = group.current;
      old.gain.gain.setTargetAtTime(0, now, VARIANT_CROSSFADE_S / 3);
      old.source.stop(now + 2 * VARIANT_CROSSFADE_S);
    }
    group.current = voice;
    group.changeAt = now + VARIANT_HOLD_S[0] + Math.random() * (VARIANT_HOLD_S[1] - VARIANT_HOLD_S[0]);
  }

  return {
    size: groups.length,

    /** Fade out for good, as slowly as another bank's first loops come in. */
    retire() {
      for (const { current } of groups) if (current) fadeOutAndStop(context, current.source, current.gain.gain, VARIANT_CROSSFADE_S);
    },

    /** The fastest speed any of its clips was recorded at (0 with none loaded). */
    fastestMph: groups.at(-1)?.speedMph ?? 0,

    /**
     * How much of what it plays was recorded under power (0..1), following the loops' crossfade: those loops hold
     * the motors already, so the motor layer gives way by this much.
     */
    get poweredShare() {
      const heard = weights.reduce((sum, w) => sum + w, 0);
      return heard > 0 ? groups.reduce((sum, group, i) => sum + weights[i] * group.powered, 0) / heard : 0;
    },

    /** The bank's output level (dBFS RMS, before the update's level) at a speed, from its clips' levels and gains. */
    levelDb(speedMph) {
      const w = crossfadeWeights(groups, speedMph, new Float64Array(groups.length));
      const sum = groups.reduce((total, group, i) => total + w[i] * group.clips[0].gain * 10 ** ((group.clips[0].rmsDb ?? 0) / 20), 0);
      return sum > 0 ? 20 * Math.log10(sum) : -120;
    },

    /**
     * @param {number} speedMph the train's speed
     * @param {number} level 0..1 overall level of this bank
     * @param {number} [pitch] the clips played this much higher, for a train that comes or goes (rollingBy.js)
     * @param {'coast' | 'power'} [driving] what the train is doing: loops recorded doing the same are played
     */
    update(speedMph, level, pitch = 1, driving = undefined) {
      const now = context.currentTime;
      const follow = 1 - Math.exp((-3 * (now - updatedAt)) / VARIANT_CROSSFADE_S); // as a crossfade's setTargetAtTime
      updatedAt = now;
      if (driving !== driveSeen) [driveSeen, driveSince] = [driving, now];
      const settled = driving !== drive && now - driveSince >= DRIVE_SETTLE_S;
      if (settled) drive = driving;
      weights.fill(0);
      crossfadeWeights(groups, speedMph, weights);
      groups.forEach((group, i) => {
        const target = weights[i] * level;
        // A silent group keeps no voice running; it starts afresh when it is next heard.
        if (target < 1e-4 && group.current && now > group.changeAt) {
          fadeOutAndStop(context, group.current.source, group.current.gain.gain, SMOOTHING_S);
          group.current = null;
        }
        const wander = Math.sin(2 * Math.PI * WANDER_HZ * now + group.phase);
        const rate = playbackRate(group.speedMph, speedMph) * pitch * (1 + PITCH_WANDER * wander);
        const wrongDrive = settled && group.current && !matchesDrive(group.clips[group.index], drive) && group.clips.some((clip) => clip.drive === drive);
        if (target >= 1e-4 && (!group.current || now >= group.changeAt || wrongDrive)) change(group, now, rate);
        const powered = group.current && group.clips[group.index].drive === 'power' ? 1 : 0;
        group.powered += (powered - group.powered) * follow;
        glide(context, group.output.gain, target * 10 ** ((wanderDb * wander) / 20));
        if (group.current) glide(context, group.current.source.playbackRate, rate);
      });
    },
  };
}

// How the variants of a sound take turns, and how much each speed's sound wanders. Chosen,
// not measured: a variant is heard for 6 to 12 s, and the wander stays well inside the
// changes a real ride's wheel noise makes over a few seconds (BART's tracks vary by more).
const VARIANT_HOLD_S = [6, 12];
const VARIANT_CROSSFADE_S = 2;
const WANDER_HZ = 0.07;
const PITCH_WANDER = 0.01;
const LEVEL_WANDER_DB = 1.5;
// The loops follow a change between coasting and power once it has held this long, so the automatic operation's
// brief touches of power while it holds a speed change nothing. Chosen, not measured.
const DRIVE_SETTLE_S = 1;

/** A clip with no drive recorded fits either. */
const matchesDrive = (clip, drive) => !clip.drive || !drive || clip.drive === drive;

/**
 * The next variant to play: one recorded doing what the train does when the group has any, else any.
 * Exported for the tests.
 */
export function variantFor(clips, current, drive, random) {
  const fitting = clips.map((clip, i) => (matchesDrive(clip, drive) ? i : -1)).filter((i) => i >= 0);
  const pool = fitting.length ? fitting : clips.map((_, i) => i);
  const pick = nextVariant(pool.length, pool.indexOf(current), random);
  return pool[pick];
}

/** Clips grouped by recorded speed, slowest first: [{speedMph, clips}]. Exported for the tests. */
export function groupBySpeed(clips) {
  const bySpeed = new Map();
  for (const clip of clips) {
    if (!bySpeed.has(clip.speedMph)) bySpeed.set(clip.speedMph, []);
    bySpeed.get(clip.speedMph).push(clip);
  }
  return [...bySpeed].sort((a, b) => a[0] - b[0]).map(([speedMph, list]) => ({ speedMph, clips: list }));
}

/** The next variant to play: any but the current one when there are two or more. Exported for the tests. */
export function nextVariant(count, current, random) {
  if (count < 2) return 0;
  const pick = Math.floor(random() * (count - 1));
  return pick >= current && current >= 0 ? pick + 1 : pick;
}

/**
 * Equal-power weights for the two clips either side of the speed. Below the slowest
 * clip that clip fades out toward standstill, unless it was itself recorded standing.
 * Exported for the tests.
 */
export function crossfadeWeights(sorted, speedMph, weights) {
  if (sorted.length === 0) return weights; // no clip of this sound loaded
  const last = sorted.length - 1;
  if (speedMph <= sorted[0].speedMph) {
    weights[0] = sorted[0].speedMph > 0 ? Math.min(speedMph / sorted[0].speedMph, 1) : 1;
    return weights;
  }
  if (speedMph >= sorted[last].speedMph) {
    weights[last] = 1;
    return weights;
  }
  const upper = sorted.findIndex((clip) => clip.speedMph > speedMph);
  const t = (speedMph - sorted[upper - 1].speedMph) / (sorted[upper].speedMph - sorted[upper - 1].speedMph);
  weights[upper - 1] = Math.cos((t * Math.PI) / 2);
  weights[upper] = Math.sin((t * Math.PI) / 2);
  return weights;
}

/** Playback rate that moves a clip toward the train's speed, within the allowed range. Exported for the tests. */
export function playbackRate(clipMph, speedMph) {
  if (!(clipMph > 0) || speedMph <= 0) return 1;
  const range = AUDIO.motorRateRange;
  return Math.min(Math.max(speedMph / clipMph, 1 - range), 1 + range);
}

/**
 * How much louder the wheels are than their fastest loop, past its speed: as the speed to AUDIO.rollingSpeedPower
 * (30 log10, rail rolling noise). 1 up to that speed. Exported for the tests.
 */
export function pastFastestLoop(speedMph, fastestMph) {
  return fastestMph > 0 && speedMph > fastestMph ? (speedMph / fastestMph) ** AUDIO.rollingSpeedPower : 1;
}

/**
 * A stereo impulse response for a convolution reverb: decorrelated noise in each
 * ear with an exponential decay reaching -60 dB at decayS, and the high end dying
 * faster than the low end, as it does off concrete. It is only a filter shape
 * applied to the real recordings; nothing in it is heard on its own.
 * Seeded, so every load sounds the same.
 */
export function impulseResponse(context, decayS, seed = 1) {
  const length = Math.ceil(context.sampleRate * decayS);
  const buffer = context.createBuffer(2, length, context.sampleRate);
  let state = seed >>> 0 || 1;
  const random = () => {
    state = (state * 1664525 + 1013904223) >>> 0; // a plain LCG: deterministic, good enough for noise
    return state / 2 ** 32 - 0.5;
  };
  for (let channel = 0; channel < 2; channel++) {
    const data = buffer.getChannelData(channel);
    let smoothed = 0;
    for (let i = 0; i < length; i++) {
      const t = i / context.sampleRate;
      const decay = Math.exp((-6.91 * t) / decayS); // 6.91 = ln(1000): -60 dB at decayS
      // A one-pole low-pass whose cutoff falls with time darkens the tail.
      const darkening = Math.min(0.95, (t / decayS) * 1.2);
      smoothed = smoothed * darkening + random() * (1 - darkening);
      data[i] = smoothed * decay;
    }
  }
  return buffer;
}

/**
 * Play a buffer once, from offset seconds into it, at `rate` times its speed: the fade out is timed to where it then
 * runs out.
 * @returns {AudioBufferSourceNode} what plays it
 */
export function playOnce(context, buffer, destination, { when = context.currentTime, gain = 1, offset = 0, rate = 1 } = {}) {
  const source = context.createBufferSource();
  source.buffer = buffer;
  if (rate !== 1) source.playbackRate.value = rate;
  const level = context.createGain();
  const until = when + (buffer.duration - offset) / rate;
  fadeInAndOut(level.gain, when, until, gain);
  source.connect(level).connect(destination);
  source.start(when, offset);
  onceLevels.set(source, level.gain);
  return source;
}

const onceLevels = new WeakMap(); // what playOnce started -> its level, so it can be let go early

/** Let a sound started by playOnce go early, over glideS: its own ending would bring it back, and one not yet begun is never heard. */
export function fadeOutOnce(context, source, glideS) {
  const gain = onceLevels.get(source);
  if (!gain) return;
  gain.cancelScheduledValues(context.currentTime);
  fadeOutAndStop(context, source, gain, glideS);
}

/**
 * Join a node (a reverb) to where it goes only while it is wanted, and for tailS after: a node cut off from the
 * speakers costs the audio thread nothing, and a reverb works as hard on a send gliding toward zero as on sound
 * Cut only once its tail has died away, about 60 dB down, well under hearing: the same leg with the reverb always joined
 * and with this differed by at most -148 dB in any 20 ms, with the same pops.
 * @param {{connect: Function, disconnect: Function}} node
 * @param {AudioNode} to
 * @param {number} tailS how long it still sounds after it stops being wanted (s)
 * @returns {{update(wanted: boolean, now: number): void}}
 */
export function createSleepingLink(node, to, tailS) {
  let joined = false;
  let unwantedSince = null; // when its send began to fall
  return {
    update(wanted, now) {
      unwantedSince = wanted ? null : (unwantedSince ?? now);
      if (wanted && !joined) node.connect(to);
      else if (!wanted && joined && now - unwantedSince > tailS) node.disconnect(to);
      else return;
      joined = wanted;
    },
  };
}

/** How long a glide of glideS (glide) takes to fall 60 dB: 6.9 of its time constants of glideS / 3. */
export const glideTailS = (glideS) => (6.9 * glideS) / 3;

const CEILING_FROM = 0.9; // peaks under this pass unchanged
const CEILING_INPUT = 2; // the highest peak it takes: twice full scale, 6 dB over

/** Where a sample goes under the ceiling: itself up to CEILING_FROM, then rounded off so that it never reaches full scale. */
export function underCeiling(x) {
  const over = Math.abs(x) - CEILING_FROM;
  if (over <= 0) return x;
  return Math.sign(x) * (CEILING_FROM + (1 - CEILING_FROM) * Math.tanh(over / (1 - CEILING_FROM)));
}

/**
 * The last step before the speakers. A limiter takes a few milliseconds to act, and a sudden peak gets past it over full
 * scale, where the sound card cuts it off flat: a crackle.
 * @param {AudioContext} context
 * @param {AudioNode} source what it is put on
 * @returns {AudioNode} the sound with its peaks rounded off
 */
export function addCeiling(context, source) {
  const fit = context.createGain(); // a shaper's curve covers -1 to 1
  fit.gain.value = 1 / CEILING_INPUT;
  const shaper = context.createWaveShaper();
  const middle = 4096;
  shaper.curve = Float32Array.from({ length: 2 * middle + 1 }, (_, i) => underCeiling(((i - middle) / middle) * CEILING_INPUT));
  source.connect(fit).connect(shaper);
  return shaper;
}

/** Decibels to a gain factor. */
export const dbToGain = (db) => 10 ** (db / 20);

/** Seconds from a recording's start to its loudest quarter second. */
export function loudestMomentS(samples, sampleRate) {
  const window = Math.round(sampleRate / 4);
  let best = 0;
  let bestEnergy = -1;
  for (let start = 0; start + window <= samples.length; start += Math.floor(window / 2)) {
    let energy = 0;
    for (let i = start; i < start + window; i++) energy += samples[i] * samples[i];
    if (energy > bestEnergy) {
      bestEnergy = energy;
      best = start + window / 2;
    }
  }
  return best / sampleRate;
}

const TARGET_RMS_DB = -20; // every clip is levelled to this before the mix (config.js AUDIO.mixDb)

/**
 * The gain (dB) that plays a clip at TARGET_RMS_DB plus its role's place in the mix, plus how much
 * louder or quieter the real rides are at its speed (gain_db, pipeline/audio/check_generated.py).
 */
export const clipGainDb = (clip, mixDb) => TARGET_RMS_DB - clip.rmsDb + mixDb + (clip.gain_db ?? 0);

/**
 * RMS in dBFS over the parts of the clip that are not near-silent (so pauses do not count): over
 * -50 dBFS, or within 40 dB of the peak in a recording that is itself that quiet.
 */
export function activeRmsDb(buffer) {
  const data = buffer.getChannelData(0);
  let peak = 0;
  for (let i = 0; i < data.length; i += 4) peak = Math.max(peak, Math.abs(data[i]));
  const floor = Math.min(dbToGain(-50), peak * dbToGain(-40));
  let sum = 0;
  let count = 0;
  for (let i = 0; i < data.length; i += 4) {
    const x = Math.abs(data[i]);
    if (x > floor) {
      sum += x * x;
      count += 1;
    }
  }
  return count ? 10 * Math.log10(sum / count) : -60;
}
