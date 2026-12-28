// Where the sound is heard from: the camera. Riding in the train, in the cab or a seat, it is heard as it is inside a
// car. From anywhere else the train gets quieter and duller with distance, the announcements are lower but clear, and
// what the listener is near to (a platform, a passing train) goes by the camera's place and not the cab's.
// Inside a car with its doors shut, the platform comes in faint and muffled through the body.
// Left and right are the picture's in every view, so a train on the left sounds ahead to a rider looking out at it.
// No Web Audio or three.js here, so node can test it (test/listener.test.js).
import { CAR, TRAIN } from '../config.js';
import { nearestTrackS } from '../outsideView.js';
import { setLeads } from '../trains.js';

const FULL_LEVEL_M = 10; // this close to the train it is as loud as from inside it
// A train is a line of sound: 3 dB quieter for every doubling of the distance, and 6 dB past about a third of its length.
const lineToPointM = () => TRAIN.lengthM / 3; // read when asked: the length is the trip's (config.js setCars)
const CLEAR_HZ = 18000;
const DULL_M = 250; // this far off, the air and the ground have taken what is over a third of CLEAR_HZ
const THROUGH_DOORS = { open: 0.3, shut: 0.04 }; // about -10 and -28 dB: the door leaves heard from outside the cars
// The announcements heard from outside the cars, against the cab. Chosen, not measured, so that every announcement, "The doors are
// closing" too, is heard along the platform and in every outside view. They are lower than on
// board at speed, -2 dB beside the train and less farther off, and never under -7 dB: 4 dB less was lost at the end of
// Montgomery's platform while another train was in.
const ANNOUNCER_OUTSIDE = { beside: 0.8, least: 0.45 };
export const CLOSING_OUTSIDE_DB = 3; // "The doors are closing" over the announcer's other lines there: it warns the people on the platform
export const CROWD_DIP_DB = 3; // the platform's crowd gives way by this while it is said there
// The platform voice's arrival times give way by this, in every view: they are often still being said. Then "The doors are
// closing" is 6 dB over them at the platform's far end, reverb and all; at 8 it was 4.
export const ARRIVALS_DIP_DB = 10;
// The platform's voice from outside the cars, however far off the camera is, while the train or the camera is at the platform or
// `fullM` short of it. From there it falls to its true level by distance at `trueM`: "now approaching" is said 500 m ahead of the
// train and was heard all that way.
const PLATFORM_VOICE_LEAST = { level: 0.5, fullM: 40, trueM: 120 };
// The platform's voice and crowd heard from inside a car with its doors shut. Chosen, not measured: about -10 dB, so the
// "now approaching" call stays just audible over the train, as faint platform calls are in the rides (Freesound 847645).
export const THROUGH_THE_CAR = 0.3;
const REACH_M = 60; // how far from where it was the track under the camera is looked for, beyond the camera's own distance
const SOURCE_UP_M = 1; // wheels and motors, over the rail

/** How much of a train's sound is left so far from it. */
export function levelAt(distanceM) {
  if (distanceM <= FULL_LEVEL_M) return 1;
  const lineToPoint = lineToPointM();
  if (distanceM <= lineToPoint) return Math.sqrt(FULL_LEVEL_M / distanceM);
  return (Math.sqrt(FULL_LEVEL_M / lineToPoint) * lineToPoint) / distanceM;
}

/**
 * Level of the train's announcer. The speakers are in every car, so outside it goes by the nearest part of the train, and falls
 * off half as fast (in dB) as the train's own sound.
 * @param {{inside: boolean, train: number}} ear
 */
export const announcerLevel = ({ inside, train }) => (inside ? 1 : Math.max(ANNOUNCER_OUTSIDE.beside * Math.sqrt(train), ANNOUNCER_OUTSIDE.least));

// The old cars' chime is a struck note with loud harmonics where a voice is, so on the platform it is this much lower: a
// platform call stays about 6 dB over it, as over the new trains'.
const OLD_CHIME_OUTSIDE = 10 ** (-7 / 20);

/**
 * Level of the door chime: it warns the platform as "The doors are closing" does, so it is heard as the announcer is.
 * @param {{inside: boolean, train: number}} ear
 * @param {boolean} oldCars whether the train is a legacy one
 */
export const chimeLevel = (ear, oldCars) => announcerLevel(ear) * (oldCars && !ear.inside ? OLD_CHIME_OUTSIDE : 1);

/**
 * Level of the platform's voice.
 * @param {{inside: boolean, platform: number}} ear
 * @param {number} near how near the platform is, 1 beside it to 0 out of earshot
 * @param {number} alongM how far along the track its nearer end is, 0 beside the platform, Infinity where none is near
 */
export function platformVoiceLevel({ inside, platform }, near, alongM) {
  const words = near * near; // twice as fast as the crowd, in dB: under a moving train a far voice is lost first
  if (inside) return words * platform;
  const { level, fullM, trueM } = PLATFORM_VOICE_LEAST;
  return Math.max(words, level * Math.min(Math.max((trueM - alongM) / (trueM - fullM), 0), 1));
}

/**
 * @param {object} track from createTrack
 * @param {string} [direction] the way the player's train goes
 */
export function createListener(track, direction) {
  const at = [0, 0, 0];
  const ahead = [0, 0, 0];
  const eye = { x: 0, y: 0, z: 0 };
  const right = [1, 0, 0];
  const heard = { distance: 0, side: 0 }; // toPoint's answer

  const ear = {
    /** In a car: the cab or a passenger's seat. */
    inside: true,
    /** In a passenger's seat, where the train is heard as the rides were recorded (no cab-view balance). */
    passenger: false,
    /** Arclength of the track beside the listener. */
    s: 0,
    /** Which car of the player's train the listener is in or beside, 0 the first. */
    car: 0,
    /** Which end of that train's set is ahead (trains.js setLeads), for the place of a legacy C car. */
    setLeads: true,
    /** How fast that moves along the line. */
    movingMps: 0,
    /** Level and low-pass of the player's own train here. */
    train: 1,
    trainHz: CLEAR_HZ,
    /** Level of the door leaves. */
    cab: 1,
    /** In a car whose doors are shut, where the platform is heard through the body: muffled, at this level. */
    sealed: false,
    platform: 1,

    /**
     * Once a frame, after the cameras are posed.
     * @param {{camera: {matrixWorld: {elements: number[]}}, mode: string, current: string, s: number}} cameras
     * @param {{train: {s: number, v: number}, doors: string}} run
     */
    update({ camera, mode, current, s }, { train, doors }) {
      const m = camera.matrixWorld.elements;
      [right[0], right[1], right[2]] = m; // the camera's +X, level or not
      [eye.x, eye.y, eye.z] = [m[12], m[13], m[14]];
      ear.inside = mode === 'cab' || current === 'passenger';
      ear.passenger = mode !== 'cab' && current === 'passenger';
      const far = distanceTo(track, s);
      ear.s = mode === 'cab' ? train.s : nearestTrackS(track, eye, Math.min(Math.max(s, track.start), track.length), far + REACH_M + CAR.count * CAR.pitchM);
      ear.movingMps = current === 'trackside' ? 0 : train.v;
      const nearest = Math.min(Math.max(ear.s, train.s - TRAIN.lengthM), train.s); // the part of the train beside the listener
      ear.car = Math.min(Math.floor((train.s - nearest) / CAR.pitchM), CAR.count - 1);
      ear.setLeads = setLeads(track.stations, train.s, direction);
      const distance = ear.inside ? 0 : distanceTo(track, Math.max(nearest, track.start));
      ear.train = levelAt(distance);
      ear.trainHz = CLEAR_HZ / (1 + (2 * Math.max(distance - FULL_LEVEL_M, 0)) / DULL_M);
      ear.cab = ear.inside ? 1 : (doors === 'closed' ? THROUGH_DOORS.shut : THROUGH_DOORS.open) * ear.train;
      ear.sealed = ear.inside && doors === 'closed';
      ear.platform = ear.sealed ? THROUGH_THE_CAR : 1;
    },

    /** How far a point of the track is, leftM beside it. */
    distance: (s, leftM = 0) => distanceTo(track, s, leftM),

    /**
     * How far a point is, and how far to the right of the picture: side as in side(). One object, reused each call.
     * @param {{x: number, y: number, z: number}} point
     */
    toPoint({ x, y, z }) {
      [at[0], at[1], at[2]] = [x, y, z];
      heard.distance = Math.hypot(x - eye.x, y - eye.y, z - eye.z);
      heard.side = sideOfAt(heard.distance);
      return heard;
    },

    /** How far to the right of the picture a point leftM beside the track at s is heard: -1 left to 1 right. */
    side(s, leftM) {
      return sideOfAt(distanceTo(track, s, leftM));
    },

    /**
     * A train on the other track as it is drawn, from the listener to the nearest part of it. So its sound swells as
     * it comes, holds while its cars go by and falls away behind, however either train slows, stops or speeds up.
     * Beside the listener it is as loud as its track is near. Ahead or behind, its end is one point of sound, 6 dB
     * quieter for every doubling of the distance: at 90 mph between the two trains, 12 dB down a second before it comes.
     * @param {{track: object, frontS: number, lengthM: number, sMainFront: number, speedMps: number}} train from
     *   otherTrains.js; it runs toward larger s on its own track, and toward smaller s on the player's
     * @returns {{level: number, side: number, closingMps: number}} side as in side(); closingMps falls from the two
     *   trains' speeds together, through 0 while the cars go by, to as much below it
     */
    toTrain({ track: other, frontS, lengthM, sMainFront, speedMps }) {
      const beside = nearestTrackS(other, eye, frontS + sMainFront - ear.s, REACH_M);
      const aside = Math.max(distanceTo(other, beside), FULL_LEVEL_M);
      const nearest = Math.min(Math.max(beside, frontS - lengthM), frontS);
      const distance = distanceTo(other, nearest);
      return {
        level: levelAt(aside) * Math.min(aside / distance, 1),
        side: sideOfAt(distance),
        closingMps: ((beside - nearest) / Math.max(distance, Math.abs(beside - nearest), 1)) * (ear.movingMps + speedMps),
      };
    },
  };

  /** How far to the right of the picture the point in `at` is, at that distance: -1 left to 1 right. */
  const sideOfAt = (distance) => ((at[0] - eye.x) * right[0] + (at[1] - eye.y) * right[1] + (at[2] - eye.z) * right[2]) / (distance || 1);

  /** From the listener to a point beside a track, which is left in `at`. */
  function distanceTo(line, s, leftM = 0) {
    const on = Math.min(Math.max(s, line.start), line.length - 1);
    line.at(on, at);
    if (leftM) {
      line.at(on + 1, ahead);
      const [x, z] = [ahead[0] - at[0], ahead[2] - at[2]];
      const length = Math.hypot(x, z) || 1;
      at[0] += (leftM * z) / length; // left of (x, z) seen from above, with y up
      at[2] -= (leftM * x) / length;
    }
    at[1] += SOURCE_UP_M;
    return Math.hypot(at[0] - eye.x, at[1] - eye.y, at[2] - eye.z);
  }

  return ear;
}
