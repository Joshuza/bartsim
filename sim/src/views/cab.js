// The cab: the operator's eye in the lead car, looking at the track ahead. The view rides with the
// train (ride.js works out how): the car body, which carries the cab and the eye, rolls on curves and
// jolts over switches, and the operator's head pitches with acceleration and braking on top of that.
import * as THREE from 'three';
import { CAB, CAR } from '../config.js';
import { createLook } from './look.js';

const UP = new THREE.Vector3(0, 1, 0);
const MAX_YAW = 2.4; // over the shoulder, short of looking out through the back wall

/** @param {ReturnType<import('./trackPoints.js').createTrackPoints>} points */
export function createCabView(points) {
  const look = createLook({ maxYaw: MAX_YAW });
  const eye = new THREE.Vector3().fromArray(CAR.eye);
  const ahead = new THREE.Vector3();

  return {
    get zoom() {
      return look.zoom;
    },
    drag: look.drag,
    zoomBy: look.zoomBy,
    again: look.reset,
    reset: look.reset,
    relax: look.keep,

    /** Where the operator's eye is and what it looks at with the head straight, for the walk between the cabs (changeEnds.js). */
    eyeAt: (rig, out) => out.copy(eye).applyMatrix4(rig.matrixWorld),
    aheadAt: (s, out) => points.at(s, [CAB.lookAheadM - CAB.eyeBehindFrontM, -CAB.eyeLateralM, CAB.eyeHeightM], out),

    pose(camera, { s, rig, ride }) {
      this.eyeAt(rig, camera.position);
      camera.lookAt(this.aheadAt(s, ahead));
      if (ride) {
        // The eye rolls with the car body (the camera looks along -Z, so the top to the
        // right is a negative turn about its Z) and the head pitches and moves fore and aft.
        camera.rotateZ(-ride.roll);
        camera.rotateX(ride.pitch);
        camera.translateZ(-ride.surge);
      }
      look.turn(camera, UP);
      return s - CAB.eyeBehindFrontM;
    },
  };
}
