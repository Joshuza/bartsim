// The train's horn: the Fleet of the Future's electronic horn, recorded (Actually Into Trains, qAokU1mXg50, CC BY 3.0).
// It is one steady chord, harmonics 2, 3, 5, 8 and 11 of 235 Hz (470, 705, 1176, 1882 and 2588 Hz), that sounds while
// the button is held and stops dead when it is let go. The real desk has two buttons, AIR HORN and ELECTRO HORN
// (docs/car-references.md), and the air horn is a horn of its own here too: the same kind of blast, from its own
// recording (role air_horn, built from a real air horn and tuned to the FotF air horn's chord) on its own key.

const ATTACK_S = 0.006; // the recording rises to full in 3 ms; the clip's own onset is kept
export const RELEASE_S = 0.02; // it falls 40 dB in 6 ms; a little longer here, so the stop does not click
// The air horn falls 20 dB in 20 to 25 ms, then a tail 10 to 15 dB down fades over 100 ms more (bartchives' bj2VJitLR08);
// one glide that is 20 dB down at 40 ms sits between the two.
export const AIR_HORN_RELEASE_S = 0.05;
export const SHORTEST_S = 0.2; // a quick tap still sounds this long: the shorter blast in dN4fncDiLPs, sounded in a pattern
const LATE_S = 0.5; // the longest a frame is expected to be held (layers.js)
// The loop's last stretch fades into the stretch just before its start, so the jump back lands on the next sample of the
// same sound: without it each join ticks (+10 dB at 6 kHz and up), with it the join is the chord's own ripple (+1 dB).
// The fade is linear: both stretches are the same repeating chord, and an equal-power fade would swell by 3 dB.
export const SEAM_S = 0.02;
const seamed = new WeakSet(); // the recordings whose loop is already joined

/** A wet-only echo for both horns, with a finite tail after the horn is released. */
export function createHornEcho(context) {
  const taps = [[0.19, 0.27], [0.37, 0.13], [0.59, 0.06]];
  const response = context.createBuffer(1, Math.ceil(context.sampleRate * 0.60), context.sampleRate);
  const samples = response.getChannelData(0);
  for (const [seconds, gain] of taps) samples[Math.round(context.sampleRate * seconds)] = gain;
  const echo = context.createConvolver();
  echo.normalize = false;
  echo.buffer = response;
  return echo;
}

/**
 * Join a recording's loop once, in place: the decoded buffer is the browser's own, at its own rate.
 * @returns {[number, number]} where to loop, in seconds: on whole samples, as Chrome and Safari play one sample too many
 *   when the end falls between two, which ticks
 */
function seamLoop(buffer, [startS, endS]) {
  const rate = buffer.sampleRate;
  const [start, end, n] = [Math.round(startS * rate), Math.round(endS * rate), Math.round(SEAM_S * rate)];
  const points = [start / rate, end / rate];
  if (seamed.has(buffer) || start < n) return points; // made already, or no room before the start: leave it as it is
  seamed.add(buffer);
  for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
    const data = buffer.getChannelData(channel);
    for (let i = 0; i < n; i++) {
      const w = (i + 1) / n;
      data[end - n + i] = data[end - n + i] * (1 - w) + data[start - n + i] * w;
    }
    if (end < data.length) data[end] = data[start]; // Safari reads it when end / rate comes out a hair past the whole sample
  }
  return points;
}

/**
 * @param {AudioContext} context
 * @param {AudioNode} destination
 * @param {(role: string) => {buffer: AudioBuffer, gain: number, loopS?: [number, number]} | undefined} clipFor
 *   the recording, with the stretch that repeats while the key is held, or undefined while it has not loaded
 * @param {{role?: string, releaseS?: number}} [which] the horn's recording ('horn_held', the electronic horn, or
 *   'air_horn') and how long it takes to fall silent when let go
 */
export function createHorn(context, destination, clipFor, { role = 'horn_held', releaseS = RELEASE_S } = {}) {
  let sounding = null; // {source, level, when}
  let isDown = false;

  function start(when) {
    const clip = clipFor(role);
    if (!clip) return null;
    const source = context.createBufferSource();
    const loop = clip.loopS && seamLoop(clip.buffer, clip.loopS); // first: Firefox takes the samples as it is given them
    source.buffer = clip.buffer;
    if (loop) {
      source.loop = true;
      [source.loopStart, source.loopEnd] = loop;
    }
    const level = context.createGain();
    level.gain.value = 0;
    level.gain.setTargetAtTime(clip.gain, when, ATTACK_S / 3); // a glide, which a late frame cannot turn into a jump
    source.connect(level).connect(destination);
    source.start(when);
    return { source, level, when };
  }

  /** Let it go at `at`: the level glides to nothing from there (no cancelling, which could jump), then it stops. */
  function stop({ source, level }, at) {
    level.gain.setTargetAtTime(0, at, releaseS / 3);
    source.stop(at + 3 * releaseS + LATE_S);
  }

  return {
    /** @param {boolean} down whether the button is down */
    press(down) {
      const now = context.currentTime;
      isDown = down;
      if (down && !sounding) sounding = start(now);
      else if (!down && sounding) {
        stop(sounding, Math.max(now, sounding.when + SHORTEST_S));
        sounding = null;
      }
    },
    /** The recordings are in: a button held since before then sounds now. */
    recordingsIn() {
      if (isDown && !sounding) sounding = start(context.currentTime);
    },
  };
}
