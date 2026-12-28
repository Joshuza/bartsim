/**
 * The few people past SFO Airport's platforms: the station agent in the booth, and riders at the fare gates,
 * the ticket machines, the map and the doors to the terminal. The platforms' own people (people.js) live in the
 * route's frame, which folds back at this station, so nobody of theirs can stand past the buffers. These stand still
 * at fixed places in the world, play one clip each, and are made only once the camera first comes near.
 */
import * as THREE from 'three';
import { DETAIL } from './qualityLevels.js';
import { HALL, hallPoint } from './sfoHall.js';

export const MAKE_WITHIN_M = 400;
export const SHOW_WITHIN_M = 110;
const NEAR_M = 25; // nearer than this they move at NEAR_STEP_S, farther at FAR_STEP_S
const NEAR_STEP_S = 1 / 30;
const FAR_STEP_S = 1 / 10;
const AWAY = Math.PI; // facing the terminal

/**
 * s and l (metres left of the middle track, looking toward growing s) of each, the way they face (0 looks along growing
 * s, a quarter turn left is π/2) and their clip. The first ones stay when the picture quality asks for fewer people.
 */
export const HALL_PEOPLE = [
  { name: 'person03', clip: 'idle', s: -15659.2, l: 0.45, yaw: 0 }, // the station agent
  { name: 'person12', clip: 'phone', s: -15654.45, l: -4.6, yaw: AWAY - 0.2 }, // waiting with their back to the column
  { name: 'person09', clip: 'wait', s: -15663.2, l: 8.95, yaw: Math.PI / 2 }, // at a ticket machine
  { name: 'person05', clip: 'wait', s: -15650.7, l: 6.3, yaw: AWAY }, // reading the notice on the steel cabinet
  { name: 'person08', clip: 'idle', s: -15665.9, l: -1.0, yaw: AWAY }, // reading the Clipper board
  { name: 'person16', clip: 'phone', s: -15665.6, l: 8.9, yaw: Math.PI / 2 - 0.2 },
  { name: 'person01', clip: 'idle', s: -15665.4, l: -8.2, yaw: AWAY }, // reading the map
  { name: 'person10', clip: 'call', s: -15668.6, l: -9.6, yaw: 1.9 }, // by the side wall, clear of the open doors
  { name: 'person15', clip: 'wait', s: -15674.2, l: 7.2, yaw: -1.2 }, // in the lobby behind the closed doors
];

/**
 * @param {THREE.Scene} scene
 * @param {(name: string, clip: string) => null | {obj: THREE.Object3D, mixer: THREE.AnimationMixer, seconds: number, moved: () => void}} sitter
 *   a copy of a person playing a clip (people.js)
 * @param {() => boolean} enabled the menu's People switch
 */
export function createHallPeople(scene, sitter, enabled) {
  const middle = hallPoint(-15664, 0);
  const facing = Math.atan2(...HALL.along);
  const toMake = HALL_PEOPLE.slice(0, Math.max(3, Math.round(HALL_PEOPLE.length * Math.min(1, DETAIL.people))));
  const people = [];
  const look = new THREE.Vector3();
  let last = null;

  function make({ name, clip, s, l, yaw }) {
    const person = sitter(name, clip);
    if (!person) return;
    const { obj, mixer, seconds, moved } = person;
    hallPoint(s, l, obj.position);
    obj.rotation.y = facing + yaw;
    mixer.setTime((seconds * (people.length * 0.37)) % seconds); // so no two sway together
    moved();
    scene.add(obj);
    people.push({ obj, mixer, moved, waited: 0 });
  }

  return {
    people,
    /** Every frame. @param {THREE.Camera} camera @param {number} nowS the run's clock, which a pause stops */
    update(camera, nowS) {
      const dt = last === null ? 0 : Math.max(0, nowS - last);
      last = nowS;
      const far = camera.position.distanceTo(middle);
      if (far < MAKE_WITHIN_M && toMake.length && enabled()) make(toMake.shift()); // one a frame
      const shown = far < SHOW_WITHIN_M && enabled();
      if (shown) camera.getWorldDirection(look);
      for (const person of people) {
        person.obj.visible = shown;
        if (!shown) continue;
        person.waited += dt;
        const { x, y, z } = person.obj.position;
        const ahead = (x - camera.position.x) * look.x + (y - camera.position.y) * look.y + (z - camera.position.z) * look.z;
        if (ahead < -2 || person.waited < (far < NEAR_M ? NEAR_STEP_S : FAR_STEP_S)) continue;
        person.mixer.update(person.waited);
        person.waited = 0;
        person.moved();
      }
    },
  };
}
