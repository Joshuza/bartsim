// The hum of the platform's escalators, played from where the nearest one is (people.js `escalators`): heard on foot
// within a few metres of it and nowhere else. It used to play all along every platform, in the cab and the seats too,
// and its steps clicked 2.5 times a second as a train braked into the station.
// No three.js here, so node can test it (test-models/escalator.test.js).
import { glide, startLoop } from './layers.js';

/** Full up to refM from the escalator, falling in a straight line to nothing at maxM. */
export const ESCALATOR_SOUND = { refM: 1.5, maxM: 8 };
const PAN = 0.8; // as the platform's
const GLIDE_S = 0.3;

/** How loud the nearest escalator is, 0 to 1, and how far to the right of the picture. In a car it is not heard. */
export function escalatorHeard(places, ear) {
  let [level, side] = [0, 0];
  if (ear.inside) return { level, side };
  const { refM, maxM } = ESCALATOR_SOUND;
  for (const place of places) {
    const to = ear.toPoint(place);
    const here = Math.min(Math.max((maxM - to.distance) / (maxM - refM), 0), 1);
    if (here > level) [level, side] = [here, to.side];
  }
  return { level, side };
}

/**
 * @param {AudioContext} context
 * @param {{buffer: AudioBuffer, gain: number}[]} clips
 * @param {AudioNode[]} destinations the platform's dry sound and its reverb
 */
export function createEscalatorSound(context, clips, destinations) {
  const pan = context.createStereoPanner();
  for (const destination of destinations) pan.connect(destination);
  const loops = [];
  const add = (more) => loops.push(...more.map(({ buffer, gain }) => ({ gain, out: startLoop(context, buffer, pan).gain.gain })));
  add(clips);
  return {
    /** Recordings that came in later (engine.js bringIn). */
    add,
    /**
     * Once a frame.
     * @param {{x: number, y: number, z: number}[]} places people.escalators
     * @param {ReturnType<import('./listener.js').createListener>} ear
     */
    update(places, ear) {
      const { level, side } = escalatorHeard(places, ear);
      for (const { out, gain } of loops) glide(context, out, gain * level, GLIDE_S);
      glide(context, pan.pan, PAN * side, GLIDE_S);
    },
  };
}
