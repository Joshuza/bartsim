// Changing ends at a reversal (run.js endChange, SFO) from the cab: the view walks out of the old cab,
// down the platform beside the stopped train and into the new one. The train turns round halfway, while
// the view is between the two.
import * as THREE from 'three';
import { STOP, TRAIN } from '../config.js';
import { reversedFront } from '../track.js';

// It walks along the platform on the train's left going in, which is the new cab's operator side
// (CAB.eyeLateralM is right of the way it faces).
const SIDE_M = 2.4; // from the track centre: 0.8 m out from the side of a 3.2 m wide car, clear of SFO's columns
const HEIGHT_M = 2.6; // above the rail: about a standing eye over a platform a metre up
// The way out of a cab and into the other: through the window of the cab's side door, this far
// behind the front and this high above the rail, from just inside the glass to just outside it.
const DOOR = { behindM: 2.2, heightM: 2.35, insideM: 1, outsideM: 2 };
const OUT_M = 4.5; // how far behind a cab's front the walk along the platform begins and ends
const STEP_M = 20; // between the walk's points, so it follows a curved platform
const LOOK_M = 20; // how far ahead along the walk it looks

/** The share of the changing of ends done, eased in and out. */
function easedShare(change) {
  const p = THREE.MathUtils.clamp(1 - change.leftS / STOP.changeEndsS, 0, 1);
  return p * p * (3 - 2 * p);
}

/**
 * The walk for a change of ends under way.
 * @param {{station: object, turned: boolean}} change run.endChange
 * @param {number} sFront the old front, or the new one if the train has turned round already
 * @param {ReturnType<import('./trackPoints.js').createTrackPoints>} points
 * @param {(s: number) => {eye: THREE.Vector3, ahead: THREE.Vector3}} cabAt where the operator's eye is with the front at s, and what it looks at
 * @returns {(camera: THREE.Camera, change: object) => void} pose the camera for this moment of it
 */
export function walkBetweenCabs(change, sFront, points, cabAt) {
  const fold = change.station.reverse.fold_s;
  const s0 = change.turned ? reversedFront(sFront, fold) : sFront; // turning round twice is no turn at all
  const from = cabAt(s0);
  const to = cabAt(reversedFront(s0, fold));
  const at = (a, l, h) => points.at(s0, [a, l, h], new THREE.Vector3());
  const rear = -TRAIN.lengthM;
  const path = [from.eye, at(-DOOR.behindM, DOOR.insideM, DOOR.heightM), at(-DOOR.behindM, DOOR.outsideM, DOOR.heightM)];
  const looks = [from.ahead, at(-DOOR.behindM, 10, DOOR.heightM), at(-DOOR.behindM - LOOK_M, 6, DOOR.heightM)]; // out of the door's window
  const steps = Math.ceil((-OUT_M - (rear + OUT_M)) / STEP_M);
  for (let i = 0; i <= steps; i++) {
    const a = -OUT_M + ((rear + 2 * OUT_M) * i) / steps;
    path.push(at(a, SIDE_M, HEIGHT_M));
    looks.push(at(a - LOOK_M, 1, 2)); // on down the platform, turned a little toward the train
  }
  path.push(at(rear + DOOR.behindM, DOOR.outsideM, DOOR.heightM), at(rear + DOOR.behindM, DOOR.insideM, DOOR.heightM), to.eye);
  looks.push(at(rear - LOOK_M, 1, DOOR.heightM), at(rear - LOOK_M, DOOR.insideM / 2, DOOR.heightM), to.ahead);
  const pathCurve = new THREE.CatmullRomCurve3(path, false, 'centripetal');
  const lookCurve = new THREE.CatmullRomCurve3(looks, false, 'centripetal');
  const lookAt = new THREE.Vector3();

  return (camera, now) => {
    // Along the path at an eased pace by distance, looking at the matching point of the looks.
    const share = easedShare(now);
    pathCurve.getPointAt(share, camera.position);
    lookCurve.getPoint(pathCurve.getUtoTmapping(share), lookAt);
    camera.lookAt(lookAt);
  };
}
