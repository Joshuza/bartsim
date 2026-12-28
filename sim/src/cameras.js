// The cameras: four views of the trip, one at a time, each in its own file in views/.
//   Cab        the operator's eye                                              views/cab.js
//   Outside    an orbit round the train, from beside it to high over the city  views/outside.js
//   Passenger  a seat in the train                                             views/passenger.js
//   Trackside  standing on a platform or beside the line                       views/trackside.js
// One button or key goes round them. Another goes to the next spot in the view on show: the other end of
// the train, the next seat, the next angle beside the line. A view comes back at its own starting angle and zoom.
//
// The rules of a drag. Where the camera stands or sits, in the cab, a seat, beside the line and underground, a drag
// looks round and the picture stays under the pointer; in the open Outside goes round the train. The view follows the pointer at once
// and glides a little when let go (views/hand.js). While the player has hold of the view, and for 2 s after, it never goes dark
// or to another place by itself: it waits. It waits only as long as the world round the camera is still drawn, which goes
// MODELS.showBehindM behind the front of the train: a train leaving a stop under a held view took the platform away with it.
// And whatever a view does, if its camera is ever out of that world it goes dark and comes back at its start beside the train.
//
// This file takes what the player does to the view on show, changes from one to another (views/moves.js), and
// poses the lead car's rig, which the car model and the headlight hang on.
import * as THREE from 'three';
import { placeOnTrack } from './car.js';
import { CAB, CAR, MODELS, STOP, TRAIN } from './config.js';
import { openStretches } from './environment.js';
import { createSpaces, nearestTrackS } from './outsideView.js';
import { createWheelZoom } from './ui/wheelZoom.js';
import { createAngles } from './views/angles.js';
import { createCabView } from './views/cab.js';
import { walkBetweenCabs } from './views/changeEnds.js';
import { createHand } from './views/hand.js';
import { createMoves } from './views/moves.js';
import { aheadHere, createOpening } from './views/opening.js';
import { RANGE_M, createOutsideView } from './views/outside.js';
import { PLATFORM_CLEAR_M } from './people.js';
import { createPassengerView } from './views/passenger.js';
import { createPlaces } from './views/places.js';
import { createTrackPoints } from './views/trackPoints.js';
import { createTracksideView } from './views/trackside.js';
import { lessMotion } from './ui/lessMotion.js';

const LONGEST_FRAME_S = 0.1; // after a pause the camera goes on from where it was
export const KEPT_M = MODELS.showBehindM - 70; // a hold waits no longer once the camera is this far behind the front
const LOST_M = RANGE_M[1] + 100; // and a camera this far from the middle of the train is lost whatever its view says
const NEAR_M = 0.1; // the nearest cab surface is about 0.8 m from the eye; lower costs depth precision far out
const FAR_M = 15_000; // San Francisco's towers stand 9 km from the track at West Oakland (landmarks.js)

/** The views in the order the View button goes round them. */
export const VIEWS = ['cab', 'outside', 'passenger', 'trackside'];

/**
 * @param {HTMLCanvasElement} canvas
 * @param {object} track from createTrack
 * @param {object | null} sections sections.json, which says where the tunnels, stations and open air are
 * @param {object} centerline centerline.json, for the open air where sections.json says nothing
 * @param {{now?: () => number, calm?: () => boolean}} [options] the clock in seconds, and whether the player asked for less motion
 */
export function createCameras(canvas, track, sections, centerline, options = {}) {
  const now = options.now ?? (() => performance.now() / 1000);
  const calm = options.calm ?? lessMotion;
  const camera = new THREE.PerspectiveCamera(CAB.fovDeg, 1, NEAR_M, FAR_M);
  let fovDeg = CAB.fovDeg; // the Settings' field of view, before a view's own zoom
  const wheel = createWheelZoom(canvas);

  const points = createTrackPoints(track);
  const places = createPlaces(track, centerline, undefined, options.path);
  const spaces = createSpaces(sections, openStretches(sections, centerline), track.stations, [track.start, track.length]);
  let ground = () => [];
  let last = now(); // the last frame
  // Where the train's front stands at each station; where the train turns round, also where it stands to leave.
  const stops = track.stations.flatMap((station) => (station.reverse ? [track.stopPoint(station), track.departurePoint(station)] : [track.stopPoint(station)]));
  const views = {
    cab: createCabView(points),
    outside: createOutsideView(track, points, spaces, places, () => ground()),
    passenger: createPassengerView((s) => track.stations.find((station) => track.stopPoint(station) > s - 1)?.platform_side),
    trackside: createTracksideView(points, places.spots, spaces, createAngles(track), stops, places.nearer),
  };
  // Dark is the canvas faded out over the page's black.
  const show = (share) => (canvas.style.opacity = share === 1 ? '' : share.toFixed(3));
  const moves = createMoves({ now, calm, show });
  const opening = createOpening({ now, show });
  let hurrying = null; // the listener for keys, clicks and the wheel that cuts the opening short

  // The rig is posed as the lead car (car.js hangs the car model and the headlight on it).
  const rig = new THREE.Object3D();
  rig.name = 'lead_car_rig';

  let current = 'cab'; // the view on show
  let chosen = 'cab'; // the one it is changing to, or the same
  let walk = null; // between the cabs, while changing ends (changeEnds.js)
  let turning = false; // a change of ends is under way and the train has not turned round yet
  let lookedPx = 0; // how far the player has turned a view, in all
  let sFront = 0;
  let sCamera = 0;
  let zoom = 1;
  let byItself = null; // a change the view asked for, waiting for the dark
  let adrift = false; // after its last pose the camera stood where the world round it is not drawn (lost())
  let held = null; // a pose a picture script holds (hold): eye, aim, fov, and the track's arclength nearest the eye

  // --- What the player does to the view on show ---------------------------------------------------

  const radians = THREE.MathUtils.degToRad;
  /** Turn the view at once as a drag of dx, dy pixels would (the checks in scripts/ and test/). `held`: where the drag took hold (views/hand.js). */
  function look(dx, dy, held = { y: 0 }) {
    lookedPx += Math.abs(dx) + Math.abs(dy);
    if (!walk && !wheel.pinching) views[current].drag(dx, dy, canvas.clientHeight || 1, radians(fovDeg), held);
  }
  const hand = createHand(canvas, {
    calm,
    turn(dx, dy, held, pans) {
      if (pans && views[current].pans && !walk) views[current].pan(dx, dy, canvas.clientHeight || 1, radians(camera.fov));
      else look(dx, dy, held);
    },
  });

  // --- Changing views -----------------------------------------------------------------------------

  /** Put a view on show at once. */
  function swap(name) {
    hand.stop();
    current = name;
    walk = null;
    adrift = false;
    views[name].reset(); // it comes back at its own starting angle and zoom
    views[name].place?.({ s: sFront }); // where the train is now: after a drag nothing sets it right by itself for a while
    views[name].start?.();
  }

  /** Change to a view with a moment of dark. */
  function go(name) {
    chosen = name;
    moves.fade(() => swap(name));
  }

  const keptM = () => Math.max(KEPT_M, views[current].keptM ?? 0);
  const middle = new THREE.Vector3();
  const ownPlace = new THREE.Vector3();
  /**
   * Whether the camera, just posed, stands where the world round it is no longer drawn. The cab and a seat
   * ride in the train. Asked after the pose, so a train that jumps ahead (a new stop) takes a view that follows it along.
   * The world is drawn from keptM behind the front to MODELS.showAheadM ahead of it. A camera far from the train is not lost
   * while it stands near its own place on that stretch: a Trackside spot waits up to 600 m ahead for the train, and taken for
   * lost it faded out and back to the same spot every frame until the train came near, seconds of black.
   */
  function lost() {
    if (current === 'cab' || current === 'passenger') return false;
    if (sFront - sCamera >= keptM() || sCamera - sFront > MODELS.showAheadM) return true;
    middle.fromArray(track.at(Math.max(sFront - TRAIN.lengthM / 2, track.start), point));
    ownPlace.fromArray(track.at(Math.max(Math.min(sCamera, track.length - 1), track.start), point));
    return Math.min(camera.position.distanceTo(middle), camera.position.distanceTo(ownPlace)) > LOST_M;
  }

  /** Back to the view's start beside the train, in the dark. */
  const restart = () => {
    hand.stop();
    views[current].reset();
    views[current].start?.();
  };

  /** What the view on show needs changed by itself: the next spot beside the track, its place in a tunnel. */
  function changeByItself() {
    if (adrift) {
      if (moves.waiting) return;
      byItself = views[current].due?.() ?? restart;
      moves.fade(byItself);
    } else if (views[current].leftBehind ? hand.moves : hand.holds) moves.drop(byItself); // the player has hold of the view
    else if (!moves.waiting) {
      byItself = views[current].due?.() ?? null;
      if (byItself) moves.fade(byItself);
    }
  }

  // --- The train ----------------------------------------------------------------------------------

  /** @param {object | null} ride from ride.js, in the cab view only: the car body's roll and jolts */
  function placeRig(ride) {
    placeOnTrack(rig, track, sFront, CAR.headingSpanM);
    if (ride) {
      // The rig's +Z is forward and +X the car's left, so a roll with the top to the right
      // turns it about +Z the positive way, and a sway to the right is along -X.
      rig.rotateZ(ride.roll);
      rig.translateY(ride.heave);
      rig.translateX(-ride.sway);
    }
    rig.updateMatrixWorld();
  }

  /** The train turns round in the middle of a change of ends, or at once when the player skips the rest of it. */
  function watchTurn(change) {
    if (change && !change.turned) turning = true;
    else if (turning) {
      turning = false;
      for (const view of Object.values(views)) view.turnRound?.();
    }
  }

  /** Start, or carry on, the walk between the cabs. Returns whether it has posed the camera. */
  function walkAlong(change) {
    // Asked for less motion, the view stays in the cab and is in the other one once the train has turned round.
    if (calm() || current !== 'cab' || change == null || change.leftS >= STOP.changeEndsS) {
      walk = null;
      return false;
    }
    if (!walk) {
      const s = sFront;
      views.cab.reset();
      walk = walkBetweenCabs(change, s, points, (at) => {
        sFront = at;
        placeRig(null);
        return { eye: views.cab.eyeAt(rig, new THREE.Vector3()), ahead: views.cab.aheadAt(at, new THREE.Vector3()) };
      });
      sFront = s;
      placeRig(null);
    }
    walk(camera, change);
    sCamera = sFront;
    return true;
  }

  const scratch = new THREE.Vector3();
  const point = [0, 0, 0];
  const HELD_IN_THE_OPEN_M = 30; // hold: an eye this far above the rail is over the ground, for the deepest stations' halls end lower. Known limit: lower ones over a tunnel are still lit as in it
  const HELD_SCAN_M = 25; // hold: the whole line sampled this often for the stretch nearest the held eye, then searched finely

  /** Arclength of the track nearest a point anywhere on the line, worked out once for each hold. @param {THREE.Vector3} eye */
  function trackSNear(eye) {
    let best = track.start;
    let bestD = Infinity;
    for (let s = track.start; s <= track.length; s += HELD_SCAN_M) {
      track.at(s, point);
      const d = (point[0] - eye.x) ** 2 + (point[1] - eye.y) ** 2 + (point[2] - eye.z) ** 2;
      if (d < bestD) [bestD, best] = [d, s];
    }
    return nearestTrackS(track, eye, best, HELD_SCAN_M);
  }

  /** The held pose (hold): the rig still rides with the train, while the camera and its place stay put. */
  function poseHeld() {
    placeRig(null);
    camera.position.copy(held.eye);
    camera.lookAt(held.aim);
    if (held.fov && camera.fov !== held.fov) {
      camera.fov = held.fov;
      camera.updateProjectionMatrix();
    }
    camera.updateMatrixWorld();
    sCamera = held.s;
  }
  return {
    camera,
    rig,
    /**
     * Start the trip with the opening: one move from the line ahead of the train into the cab, when the
     * trip starts in the cab at a station with room for it. Any key, click or wheel plays the rest of it at once.
     * @param {() => boolean} running whether the trip is under way
     */
    open(running) {
      // A check's own table of the room ahead (test/cameraStage.js), or the measured one.
      const start = calm() || current !== 'cab' ? null : aheadHere(places, sFront, track.modelDir < 0 ? 'south' : 'north', options.openingTable);
      if (!start) return;
      opening.begin(start.aheadM, running, start.left);
      if (hurrying) return;
      hurrying = () => opening.hurry(); // once for every trip after: it does nothing when no opening is on
      for (const type of ['keydown', 'pointerdown', 'wheel']) window.addEventListener(type, hurrying, { capture: true, passive: true });
    },

    /** Show the opening `p` of the way along, its time held, until called with null (game.js warmOpening). */
    previewOpening(p) {
      opening.preview(p);
    },

    /** Seconds into the opening, or null when there is none (the checks in scripts/). */
    get opening() {
      return opening.on ? opening.t : null;
    },

    /** The view the player chose, also while the picture is still changing to it. */
    get current() {
      return chosen;
    },
    /** Whether the player has looked round yet, by more than a slip of the hand (ui/firstDrive.js). */
    get looked() {
      return lookedPx > 30;
    },
    /** What nextSpot goes to in the view on show, in two words, or null in the cab, which has one place, and where Trackside has one angle only. */
    get spot() {
      return views[current].spot ?? null;
    },
    /** 'cab' or 'outside', for what is drawn of the train and the light (game.js, environment.js, hud.js). */
    get mode() {
      return current === 'cab' ? 'cab' : 'outside';
    },
    /** The same, but out of the cab while the view walks to the other one. */
    get view() {
      return walk || opening.outside ? 'outside' : this.mode;
    },
    /** Whether the picture is from a seat in the train, where a tunnel is nearly black (environment.js). */
    get seated() {
      return current === 'passenger';
    },
    /** How far behind the train's front the camera may stand, for the models to be drawn there too (game.js). */
    get keptM() {
      return keptM();
    },
    /** Whether the camera goes along with the train, as in every view but Trackside (grade.js ridesTrain). */
    get ridesTrain() {
      return current !== 'trackside';
    },
    /** Arclength of the track the camera is over, so the daylight follows the camera (environment.js). */
    get s() {
      return sCamera;
    },
    /** Whether a held camera (hold) stands high over the line, in daylight even where the track below is in a tunnel. */
    get overGround() {
      return held?.overGround ?? false;
    },

    /**
     * Hold the camera at eye, looking at aim, for picture scripts (window.bartsim.holdCamera). Its place along the
     * track follows the held eye, so the light, the fog and the models are those of where it stands. Scripts that
     * replaced update to hold it froze that place at their first stop, and lit a later underground station as
     * open air.
     * @param {number[] | THREE.Vector3} eye world [x, y, z]
     * @param {number[] | THREE.Vector3} aim world [x, y, z]
     * @param {number} [fov] degrees; the view's own when left out
     */
    hold(eye, aim, fov) {
      if (chosen !== current) this.show(chosen); // a change still waiting for the dark would wait as long as the pose is held
      const vector = (p) => (Array.isArray(p) ? new THREE.Vector3().fromArray(p) : new THREE.Vector3().copy(p));
      held = { eye: vector(eye), aim: vector(aim), fov };
      held.s = trackSNear(held.eye);
      held.overGround = held.eye.y - track.at(held.s, point)[1] > HELD_IN_THE_OPEN_M;
      poseHeld();
    },
    /** Back to the view on show, as it was. */
    letGo() {
      held = null;
    },

    /** On to a view by its name. */
    choose(name) {
      if (!views[name]) throw new Error(`There is no view called ${name}`);
      if (name !== chosen) go(name);
    },

    /** The next spot in the view on show: the other end of the train, the next seat, the next angle beside the line. From high up, north up. */
    nextSpot() {
      const view = views[current];
      if (moves.waiting || walk || view.spot === null) return;
      hand.stop();
      const turns = () => view.again();
      if (current === 'cab' || view.rise) moves.glide(turns, camera, rig, zoom);
      else moves.fade(turns);
    },

    /** A view at once, without a glide or a fade (the checks in scripts/). */
    show(name) {
      if (!views[name]) throw new Error(`There is no view called ${name}`);
      opening.stop();
      moves.cut();
      chosen = name;
      views[name].reset();
      swap(name);
    },

    look,

    /** Turn the view smoothly, as a drag of dx, dy pixels would (a finger in ui/touch.js, the arrow keys or the stick in ui/input.js). */
    push(dx, dy) {
      opening.hurry(); // a gamepad's stick
      hand.push(dx, dy);
    },

    /** Zoom the view on show: times as far off (a gamepad's triggers). */
    zoom(times) {
      if (!walk) views[current].zoomBy(times);
    },

    /** On to the next view, or with -1 back to the one before. Every view is there wherever the train is, so none is skipped. */
    next(step = 1) {
      this.choose(VIEWS[(VIEWS.indexOf(chosen) + step + VIEWS.length) % VIEWS.length]);
    },

    /** The view on show back to how it started. It stays the same view. */
    recentre() {
      if (moves.waiting || walk) return;
      hand.stop();
      if (current === 'outside' && !views.outside.slidesBack(sFront)) moves.fade(views.outside.reset);
      else moves.glide(views[current].reset, camera, rig, zoom);
    },

    /** Ease the cab view toward straight ahead, a share 1 - e^(-dt/timeS) of the way (touch look, ui/touch.js). */
    relax(dt, timeS) {
      if (current === 'cab') views.cab.relax(Math.exp(-dt / timeS));
    },

    /** The vertical field of view from the Settings, in degrees. */
    setFov(degrees) {
      fovDeg = degrees;
    },

    /** The ground near the train, a function (models.js), which the outside view stays over. */
    keepOver(list) {
      ground = list;
    },

    /** Look at the train from a world position (the checks in scripts/). */
    orbitFrom(position) {
      this.show('outside');
      views.outside.place({ s: sFront });
      views.outside.lookFrom(position);
    },

    /**
     * Pose the cameras for the front of the train at s.
     * @param {number} s
     * @param {object} [ride] from ride.js: how the cab view rides (roll, pitch, surge, heave, sway)
     * @param {object | null} [change] run.endChange: the operator changing ends
     */
    update(s, ride = null, change = null) {
      sFront = Math.min(s, track.length - 1);
      const dt = Math.min(now() - last, LONGEST_FRAME_S);
      last = now();
      if (held) return poseHeld();
      watchTurn(change);
      hand.step(dt);
      views[current].place?.({ s: sFront });
      changeByItself();
      moves.step();
      const times = wheel.next(dt); // in every view, so a scroll is never left waiting for another one
      if (times !== 1 && !walk) {
        hand.used();
        views[current].zoomBy(times);
      }

      const riding = current === 'cab' ? ride : null;
      placeRig(riding);
      if (walkAlong(change)) zoom = 1;
      else {
        sCamera = views[current].pose(camera, { s: sFront, rig, ride: riding, dt });
        adrift = lost();
        zoom = moves.blend(camera, rig, views[current].zoom);
      }
      const own = zoom === 1 ? fovDeg : THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(fovDeg) / 2) / zoom));
      if (!walk) opening.apply(camera, rig, own);
      const fov = opening.fovDeg ?? own;
      if (camera.fov !== fov) {
        camera.fov = fov;
        camera.updateProjectionMatrix();
      }
      camera.updateMatrixWorld();
    },

    /** Once the cars stand where they will be drawn: the passenger's eye goes into its seat. @param {THREE.Object3D[]} saloons car.js */
    settle(saloons) {
      if (current !== 'passenger' || held) return; // a held pose stays put: this ran every frame and sat it back in the seat
      views.passenger.settle(camera, saloons);
      moves.blend(camera, rig, 1);
      camera.updateMatrixWorld();
    },

    /** How near to it nobody is drawn. Outside and Trackside stand on platforms: only someone the lens would be inside. */
    get clearM() {
      return current === 'outside' || current === 'trackside' || opening.outside ? PLATFORM_CLEAR_M : undefined;
    },

    /** How far up and over the train it is, 0 to 1 (views/outside.js). */
    get rise() {
      return views[current].rise ?? 0;
    },

    /** Screen position in CSS pixels of the track point at s, or null when it is off screen. */
    project(s, liftM = 0) {
      scratch.fromArray(track.at(s, point));
      scratch.y += liftM;
      scratch.project(camera);
      const behind = camera.reversedDepth ? scratch.z < 0 : scratch.z > 1;
      if (behind || Math.abs(scratch.x) > 1 || Math.abs(scratch.y) > 1) return null;
      return { x: (scratch.x * 0.5 + 0.5) * window.innerWidth, y: (-scratch.y * 0.5 + 0.5) * window.innerHeight };
    },
  };
}
