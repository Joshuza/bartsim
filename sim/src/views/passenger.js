// Passenger: riding in the end car of the train, in one of its seats or standing at a door. The car is posed
// after the cameras are (car.js), so the view is set twice: near enough at first, for what is drawn near the
// camera, and then exactly, on the car as it will be drawn.
import * as THREE from 'three';
import { CAR } from '../config.js';
import { createLook } from './look.js';

const UP = new THREE.Vector3(0, 1, 0);

const FLOOR_M = 0.99; // over the rail
// A sitting adult's eye is 0.78 m over the seat and a standing one's 1.58 m over the floor (the mean of the men's and
// women's medians in the 2012 survey of US Army personnel, Gordon et al.,
// https://ergocenter.ncsu.edu/wp-content/uploads/sites/358/2026/02/01-Anthropometry-Summary-Tables.pdf). BART's
// seats are "about 18 inches high off the floor" (https://www.bart.gov/node/12391): 1.23 m sitting up
// straight. The riders we draw, who lean back, have their eyes 1.12 to 1.29 m up and 0.25 m ahead of the seat's back.
const SITTING_M = 1.2;
const AHEAD_M = 0.25;
const STANDING_M = 1.6; // with shoes on
// How far the head is turned from straight ahead, radians.
const TO_WINDOW = 0.15; // mostly along the car, with the window at the side: at 0.7 the picture was nearly all glass
const TO_AISLE = 0.12;
const ALONG_CAR = 0.4; // in the seat along the wall, from the windows across toward the way the train goes

/** In a seat at x, z that faces `faces` radians from the car's front toward its left, the head turned by `turned`. */
const sit = (x, z, faces, turned) => ({
  eye: [x + AHEAD_M * Math.sin(faces), FLOOR_M + SITTING_M, z + AHEAD_M * Math.cos(faces)], turn: faces + turned, up: -0.05,
});

/**
 * The places in the order the player goes through them, each a different way to ride.
 * @param {1 | -1} near the side of the car the next platform is on: 1 its left, -1 its right
 * @param {boolean} reversed the car runs with its own front to the rear, as the last car does
 */
function placesFor(near, reversed) {
  const { windowX, aisleX, bench, front, back, door } = CAR.seats;
  const rows = [{ ...front, faces: 0 }, { ...back, faces: Math.PI }];
  const [ahead, astern] = reversed ? rows.reverse() : rows;
  const window = (row, side) => sit(side * windowX, row.window, row.faces, side * TO_WINDOW * Math.cos(row.faces));
  const forward = Math.cos(ahead.faces);
  return [
    window(ahead, near),
    window(ahead, -near),
    sit(near * aisleX, ahead.aisle, ahead.faces, -near * TO_AISLE * forward),
    window(astern, near),
    sit(-near * bench.x, near > 0 ? bench.rightZ ?? bench.z : bench.z, (near * Math.PI) / 2, -near * ALONG_CAR * forward), // it faces the platform
    { eye: [near * door.x, FLOOR_M + STANDING_M, door.z], turn: near * (Math.PI / 2 - 0.3 * forward), up: -0.08 },
  ];
}

/** @param {(s: number) => string | undefined} [platformSide] the side of the train the next platform is on (centerline.json platform_side) */
export function createPassengerView(platformSide = () => 'left') {
  const look = createLook({ zoom: 1.15 });
  const car = new THREE.Matrix4();
  const direction = new THREE.Vector3();
  let place = 0;
  let atRear = false; // the car it sits in is the last one, since the train turned round
  let places = null; // chosen as the player sits down, and kept: the train turning round does not move them

  function sitIn(camera) {
    const { eye, turn, up } = places[place];
    camera.position.set(...eye).applyMatrix4(car);
    direction.set(Math.sin(turn), up, Math.cos(turn)).transformDirection(car).add(camera.position);
    camera.lookAt(direction);
    look.turn(camera, UP);
  }

  return {
    get zoom() {
      return look.zoom;
    },
    drag: look.drag,
    zoomBy: look.zoomBy,
    reset: look.reset,
    /** What the button does next: the last place in the round is a standing one. */
    get spot() {
      if (place === places?.length - 1) return 'Sit down';
      return place === places?.length - 2 ? 'Stand up' : 'Next seat';
    },
    again() {
      place = (place + 1) % places.length;
      look.reset();
    },
    turnRound: () => (atRear = !atRear),
    /** The player comes to this view: the first seat is the one by the next platform. */
    start() {
      place = 0;
      places = null;
    },

    pose(camera, { s, rig }) {
      places ??= placesFor((platformSide(s) === 'right') === atRear ? 1 : -1, atRear);
      if (!atRear) car.copy(rig.matrixWorld); // at the rear, where the car was a frame ago
      sitIn(camera);
      return s;
    },
    /** Sit in the car where it is about to be drawn. @param {THREE.Object3D[]} saloons this train's cars from the front, then other trains' */
    settle(camera, saloons) {
      const saloon = saloons[atRear ? CAR.count - 1 : 0];
      saloon.updateWorldMatrix(true, false);
      car.copy(saloon.matrixWorld);
      sitIn(camera);
    },
  };
}
