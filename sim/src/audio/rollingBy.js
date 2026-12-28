// Trains on the other track, heard rolling for as long as they are near: each one's wheels swell as it comes, sit
// beside the listener while its cars go by, and fall away behind. The short recording of a train rushing past
// (passing.js) plays on top of this. A recording of one stopping and leaving at a station (opposite.js) takes its place.
//
// The wheels are the rolling clips of that train's own kind, by speed, played at the other train's speed, from
// the part of it that is nearest the listener.
// No Web Audio in wheelsOf, so node can test it (test/listener.test.js).
import { glide } from './layers.js';

// Heard through the wall or rock between two bores. Chosen, not measured: at half this level a train in the other bore
// went by unnoticed.
export const THROUGH_WALL = { gain: 0.35, hz: 900 }; // about -9 dB
// Where the two tracks share a space. The other train's wheels are as loud as our own, and at our own level a meeting
// at 45 mph added 2 dB, which nobody notices. Chosen, not measured: 4 dB over ours.
const DIRECT = { gain: 1.6, hz: 18000 };
const SOUND_MPS = 343;

/**
 * The way a train on the other track is heard, from through a wall (share 0) to sharing the space (share 1). The share
 * moves over a second or so as the listener goes from a bore into a station (engine.js), so the train does not jump by
 * 13 dB in a frame. True and false count as 1 and 0.
 * @param {{gain: number, hz: number}} wall
 * @param {{gain: number, hz: number}} direct
 * @param {number | boolean} share
 */
export function wayBetween(wall, direct, share) {
  const k = Math.min(Math.max(Number(share), 0), 1);
  return { gain: wall.gain + (direct.gain - wall.gain) * k, hz: wall.hz * (direct.hz / wall.hz) ** k };
}
const PAN = 0.75; // how far to the side a train right beside the listener sounds
const VOICES = 2; // trains heard at once: more are never this near
const GLIDE_S = 0.15;
const MPH = 2.23694;

/**
 * The wheels of one train as the listener has them. The pitch is higher as it comes and lower as it goes. While a
 * station recording of the train plays (its arrival or departure, opposite.js), its wheels are in that recording, so
 * these give way to it: heard twice, an arrival stood 3 dB over the real ones.
 * @param {{level: number, closingMps: number, toStation?: number}} heard from listener.js toTrain, and how far a
 *   station recording of the train stands for it, 0 to 1 (engine.js)
 * @param {number | boolean} shared how far the two tracks share the space at the listener, 0 to 1 (route.js otherTrackAt, engine.js)
 * @returns {{level: number, hz: number, pitch: number}}
 */
export function wheelsOf({ level, closingMps, toStation = 0 }, shared) {
  const way = wayBetween(THROUGH_WALL, DIRECT, shared);
  return { level: level * way.gain * (1 - toStation), hz: way.hz, pitch: 1 / (1 - closingMps / SOUND_MPS) };
}

/**
 * @param {AudioContext} context
 * @param {(space: 'open' | 'tunnel', destination: AudioNode) => object} makeBank the player's train's rolling clips of a kind of space into a destination (layers.js createClipBank)
 * @param {typeof makeBank} makeOtherBank the same of the other kind of train; an empty bank gives way to the player's
 * @param {AudioNode} destination
 */
export function createRollingBy(context, makeBank, makeOtherBank, destination) {
  const SPACES = ['open', 'tunnel'];
  const banksOf = (make, filter) => Object.fromEntries(SPACES.map((space) => [space, make(space, filter)]));
  const voices = Array.from({ length: VOICES }, () => {
    const filter = context.createBiquadFilter();
    filter.type = 'lowpass';
    const pan = context.createStereoPanner();
    filter.connect(pan).connect(destination);
    return { id: null, speedMph: 0, filter, pan, own: banksOf(makeBank, filter), other: banksOf(makeOtherBank, filter) };
  });

  return {
    /** The recordings of one kind of space are others now (engine.js changeWheels): fade into them. */
    change(kind) {
      for (const voice of voices) {
        voice.own[kind].retire();
        voice.own[kind] = makeBank(kind, voice.filter);
      }
    },

    /** More recordings of the other kind of train are in: the same for its wheels. */
    changeOthers() {
      for (const voice of voices) {
        for (const space of SPACES) voice.other[space].retire();
        voice.other = banksOf(makeOtherBank, voice.filter);
      }
    },

    /**
     * @param {object[]} nearby otherTrains.nearby, nearest first, each with what listener.js toTrain says of it, and whether it is of the kind the player does not drive (otherKind)
     * @param {number | boolean} shared how far the two tracks share the space at the listener, 0 to 1
     * @param {boolean} inTheOpen the listener's space takes the open-air recordings
     */
    update(nearby, shared, inTheOpen) {
      const trains = nearby.slice(0, VOICES);
      for (const voice of voices) if (!trains.some((train) => train.id === voice.id)) voice.id = null;
      for (const train of trains) {
        if (!voices.some((voice) => voice.id === train.id)) voices.find((voice) => voice.id === null).id = train.id;
      }
      for (const voice of voices) {
        const train = trains.find(({ id }) => id === voice.id);
        const heard = train && wheelsOf(train, shared);
        if (heard) {
          voice.speedMph = train.speedMps * MPH;
          glide(context, voice.filter.frequency, heard.hz, GLIDE_S);
          glide(context, voice.pan.pan, PAN * train.side, GLIDE_S);
        }
        // A train that is gone fades out at the speed it had.
        const space = inTheOpen ? 'open' : 'tunnel';
        const playing = train?.otherKind && voice.other[space].size ? voice.other[space] : voice.own[space];
        for (const bank of [voice.own.open, voice.own.tunnel, voice.other.open, voice.other.tunnel]) {
          bank.update(voice.speedMph, heard && bank === playing ? heard.level : 0, heard?.pitch);
        }
      }
    },
  };
}
