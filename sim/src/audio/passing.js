// The rush of a train going by on the other track, from recordings of one passing (the library's "passing" clips).
// Only the loud part of a recording is used, running round while the train is near, as loud as the train as it is drawn is
// near the listener (listener.js toTrain) and as fast as the two trains pass each other. So the rush swells in the last
// second or two, holds while the cars go by and falls away behind, also when a train slows, stops or speeds up.
// It used to be one recording a meeting, started by a guess of when the trains would meet: loud 2 s too soon and over
// before the last car had passed.
//
// Where the other track shares the space (box tunnels, stations, open cut, open air: sections.json other_track) the
// train is heard directly, from its side. Where it runs in its own bore or behind a wall, it is quieter and muffled.
// The train's wheels, before and after too, are rollingBy.js. A train coming into or leaving the station the player
// hears is left to that station's sounds, which play its own arrival and departure, as far as the platform is near
// enough to hear them (opposite.js leftToStation, engine.js).
// No Web Audio in rushLevel and rushOf, so node can test them (test/passing.test.js).
import { AUDIO } from '../config.js';
import { fadeOutAndStop, glide, seamlessLoop, within } from './layers.js';
import { THROUGH_WALL, wayBetween } from './rollingBy.js';

const DIRECT = { gain: 1, hz: 18000 };
const PAN = 0.75; // how far to the side a train passing right beside the listener sounds
const GLIDE_S = 0.1;
const HANDOVER_S = 1; // from the rush to a station's own recording of the same train
// Past this speed between the two trains the rush is at its full level; below it, it falls as wheel noise does with speed
// (AUDIO.rollingSpeedPower), to nothing beside a train that stands. Chosen: most meetings along the line are faster.
const FULL_RUSH_MPS = 15;
const HEARD = 0.03; // 30 dB down: a rush quieter than this is not played
const RUSH_POWER = 10 ** -0.35; // the loud part of a recording: within 3.5 dB of its loudest quarter second

/**
 * How loud the rush of a train is, 0 to 1.
 * @param {{level: number, speedMps: number}} train from otherTrains.js, with what listener.js toTrain says of it
 * @param {number} movingMps how fast the listener goes the other way
 */
export function rushLevel({ level, speedMps }, movingMps) {
  return level * Math.min((speedMps + movingMps) / FULL_RUSH_MPS, 1) ** AUDIO.rollingSpeedPower;
}

/**
 * The loud part of a passing recording, seconds [from, to]: the quarter seconds round the loudest one that stay within
 * 3.5 dB of it, each end moved on to where the wave rises through zero.
 */
export function rushOf(samples, sampleRate) {
  const window = Math.round(sampleRate / 4);
  const hop = Math.floor(window / 2); // whole samples: at 44.1 kHz half a quarter second is 5512.5
  const power = [];
  for (let start = 0; start + window <= samples.length; start += hop) {
    let energy = 0;
    for (let i = start; i < start + window; i++) energy += samples[i] * samples[i];
    power.push(energy);
  }
  const loudest = power.indexOf(Math.max(...power));
  let [first, last] = [loudest, loudest];
  while (first > 0 && power[first - 1] >= RUSH_POWER * power[loudest]) first--;
  while (last < power.length - 1 && power[last + 1] >= RUSH_POWER * power[loudest]) last++;
  const rising = (i) => {
    while (i < samples.length - 1 && !(samples[i - 1] <= 0 && samples[i] >= 0)) i++;
    return i / sampleRate;
  };
  return [rising(Math.max(1, first * hop)), rising(Math.min(samples.length - 1, last * hop + window))];
}

/**
 * Plays the rush of the trains near the player into a destination.
 * @param {AudioContext} context
 * @param {{buffer: AudioBuffer, gain: number}[]} clips
 * @param {AudioNode} destination
 */
export function createPassingPlayer(context, clips, destination) {
  const recordings = [];
  const add = (more) => recordings.push(...more.map((clip) => ({ ...clip, rush: seamlessLoop(clip.buffer, rushOf(clip.buffer.getChannelData(0), clip.buffer.sampleRate)) })));
  add(clips);
  const playing = new Map(); // train id -> { source, filter, gain, pan, full } while its rush is heard

  function start(train, way) {
    const { buffer, gain: full, rush: { start: from, end: to } } = recordings[Math.floor(Math.random() * recordings.length)];
    const source = context.createBufferSource();
    Object.assign(source, { buffer, loop: true, loopStart: from, loopEnd: to });
    const filter = context.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.value = within(filter.frequency, way.hz);
    const gain = context.createGain();
    gain.gain.value = 0;
    const pan = context.createStereoPanner();
    pan.pan.value = PAN * train.side;
    source.connect(filter).connect(gain).connect(pan).connect(destination);
    source.onended = () => pan.disconnect();
    source.start(0, from);
    return { source, filter, gain, pan, full };
  }

  function stop(id, { source, gain }, glideS) {
    fadeOutAndStop(context, source, gain.gain, glideS);
    playing.delete(id);
  }

  return {
    /** Recordings that came in later (engine.js bringIn). */
    add,
    /**
     * @param {object[]} trains otherTrains.nearby, each with what listener.js toTrain says of it, and toStation: how far a
     *   station's sounds are heard in its place, 0 to 1
     * @param {number | boolean} shared how far the two tracks share the space at the listener, 0 to 1 (route.js otherTrackAt, engine.js)
     * @param {number} movingMps how fast the listener moves along the line
     */
    update(trains, shared, movingMps) {
      if (!recordings.length) return;
      const way = wayBetween(THROUGH_WALL, DIRECT, shared);
      for (const train of trains) {
        const level = rushLevel(train, movingMps) * (1 - train.toStation);
        const glideS = GLIDE_S + (HANDOVER_S - GLIDE_S) * train.toStation;
        if (level > HEARD && !playing.has(train.id)) playing.set(train.id, start(train, way));
        const sound = playing.get(train.id);
        if (!sound) continue;
        if (level < HEARD / 2) {
          stop(train.id, sound, glideS);
          continue;
        }
        glide(context, sound.gain.gain, sound.full * level * way.gain, glideS);
        glide(context, sound.filter.frequency, way.hz, GLIDE_S);
        glide(context, sound.pan.pan, PAN * train.side, GLIDE_S);
      }
      for (const [id, sound] of playing) if (!trains.some((train) => train.id === id)) stop(id, sound, GLIDE_S);
    },
  };
}
