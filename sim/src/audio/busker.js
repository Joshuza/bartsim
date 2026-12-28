// The busker's guitar at Powell and Montgomery, played from where people.js's `busker` says they sit. BART
// allows no amplification, so it is quiet: full up to refM, falling in a straight line to nothing at maxM
// (peopleStaff.js BUSKER_SOUND). One take of the piece, a pause, and again. Through a car with its doors shut it comes
// in as the platform does: muffled and fainter (listener.js THROUGH_THE_CAR). Silent, and not even fetched, until a
// busker plays: the clip decodes to about 10 MB.
// No three.js here, so node can test it (test/busker.test.js).
import { fadeOutAndStop, glide, playOnce, within } from './layers.js';

const MUFFLED_HZ = 1400; // as the platform's sound through the car (engine.js)
const CLEAR_HZ = 18000;
const PAN = 0.8; // as the platform's
const GLIDE_S = 0.3;
const GONE_S = 1; // the guitar fades out over this long when the busker is left behind
export const AGAIN_S = 30; // a guitar that did not load is asked for again this long after
const SAY_AFTER = 6; // the console says so once, after this many tries: a server that refuses for a while is no fault
const FIRST_FROM = 0.8; // the first time it is heard it is already playing, anywhere in the first FIRST_FROM of the take

/** How loud the guitar is this far from the busker, 0 to 1. */
export function buskerLevel(distanceM, { refM, maxM }) {
  return Math.min(Math.max((maxM - distanceM) / (maxM - refM), 0), 1);
}

/**
 * @param {AudioContext} context
 * @param {{refM: number, maxM: number, pauseS: [number, number]}} settings BUSKER_SOUND
 * @param {AudioNode[]} destinations where it goes: the platform's dry sound and its reverb
 * @param {() => Promise<{buffer: AudioBuffer, gain: number} | null>} load fetches the clip, the first time a busker plays
 * @param {() => number} [random]
 */
export function createBusker(context, settings, destinations, load, random = Math.random) {
  const out = context.createGain();
  out.gain.value = 0;
  const muffle = context.createBiquadFilter();
  muffle.type = 'lowpass';
  muffle.frequency.value = within(muffle.frequency, CLEAR_HZ);
  const pan = context.createStereoPanner();
  out.connect(muffle).connect(pan);
  for (const destination of destinations) pan.connect(destination);
  let clip = null;
  let askAt = 0; // the audio clock when the clip may be asked for
  let refusals = 0;
  let source = null;
  let nextAt = 0; // the audio clock when the next take may start
  const [shortest, longest] = settings.pauseS;

  return {
    /**
     * Once a frame.
     * @param {{x: number, y: number, z: number} | null} position people.busker
     * @param {ReturnType<import('./listener.js').createListener>} ear
     */
    update(position, ear) {
      if (!position) {
        if (source) fadeOutAndStop(context, source, out.gain, GONE_S);
        [source, nextAt] = [null, 0];
        return;
      }
      if (context.currentTime >= askAt) {
        askAt = Infinity;
        load()
          .then((loaded) => (clip = loaded))
          .catch((error) => {
            refusals += 1;
            if (refusals === SAY_AFTER) console.error("The busker's guitar did not load; the busker plays silently for now", error);
            askAt = context.currentTime + AGAIN_S;
          });
      }
      const { distance, side } = ear.toPoint(position);
      glide(context, out.gain, buskerLevel(distance, settings) * ear.platform, GLIDE_S);
      glide(context, muffle.frequency, ear.sealed ? MUFFLED_HZ : CLEAR_HZ, GLIDE_S);
      glide(context, pan.pan, PAN * side, GLIDE_S);
      const now = context.currentTime;
      if (!clip || now < nextAt) return;
      const { buffer, gain } = clip;
      const offset = source === null ? random() * FIRST_FROM * buffer.duration : 0; // joined part way through
      source = playOnce(context, buffer, out, { gain, offset });
      nextAt = now + buffer.duration - offset + shortest + random() * (longest - shortest);
    },
  };
}
