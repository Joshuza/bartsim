// Outside: an orbit round the train, which rides along with it, from beside a car to high over the city.
// It starts close to one end of the train. Up to CITY.from the player's angle holds. Farther off the camera goes up
// and over until it looks down, and what it looks at moves from the end car to the middle of the train. Zooming in
// brings it back the same way. It keeps the player's own angle and distance for the whole trip.
// Nothing in the open air changes them: bridges, signs and trees pass by. Only the ground, which the camera
// stays GROUND_CLEAR_M over, moves it, and a platform roof that would hide the train, which it goes under (roofs.js).
//
// That holds as long as any car is under the open sky. With the car it watches inside a tunnel, the camera
// stays at the mouth. With the whole train underground it stands past an
// end of the train in a tunnel (underground.js), and on the platform at a stop while the train comes in, stands and leaves.
// It stays at the mouth until the last car is SEEN_IN_M in, and changes then, also soon after a drag.
// Through a tunnel or underpass that the train does not fit in it goes along inside, past the end of the train it watches, and is back outside as soon as
// that end is: at the mouth it stood still for 6 s, with the front long out on the other side. From FAR_M off it goes
// on over a cover, as long as cars show before or behind it: a short train that all goes in is followed inside.
// A zoom never makes it go dark or to another place: it comes to rest where the place it is at ends.
// It is never beside the train in a tunnel or over its roofs. It goes there and back in the dark. There a drag looks
// round from where it stands, and the player's angle in the open waits for the next open air.
//
// Until the player turns or zooms Outside, its angle is the default one: behind the lead car, above and to the
// left, and at a stop under a canopy down on the platform, where the train is in sight (places.js). Beside a wall, a bank
// or a bridge that would hide the train, or trees it would go through, it comes closer in or lower (pathTable.js).
import * as THREE from 'three';
import { TRAIN } from '../config.js';
import { liftAboveRail, nearestTrackS, overCars, SHORT_TUNNEL_M } from '../outsideView.js';
import { createLook } from './look.js';
import { createOrbit, softZoom } from './orbit.js';
import { EYE_M, IN_M, createRoofs } from './roofs.js';
import { createLongWalls } from './longWalls.js';
import { PAST_END_M, createUnderground } from './underground.js';

const UP = new THREE.Vector3(0, 1, 0);
const CENTRE = { behindM: 11, heightM: 2.2 }; // it looks at the middle of the end car, and from high up at the middle of the train
const HOME = [-28, 8, 8]; // the default, from the end of the train: metres ahead, to the left, over the rail
const HOME_TURN = Math.atan2(HOME[1], HOME[0] + CENTRE.behindM);
/** How near and how far a scroll goes: beside the car, which is 1.6 m from the middle out, and as high as the drawn world looks whole. */
// From 1,000 m the ground past the detailed strip along the line shows as a smear (pictures at seven places). At 700 m
// the camera stood over ground 400 m behind the train, which is no longer drawn (MODELS.showBehindM), and it is far too
// far: at 300 m, looking down at CITY.tilt, it stands about 110 m from the middle of the train.
export const RANGE_M = [4, 300];
/** Between these distances it goes up and over, to this many radians over level. */
export const CITY = { from: 150, to: RANGE_M[1], tilt: 1.2 };
// A little below level, so a drag up can bring the camera down from where it starts, and nearly overhead.
const TILT = [-0.15, 1.565];
const GROUND_CLEAR_M = 1;
const GROUND_S = { up: 0.11, down: 0.55 }; // it covers 63 % of the way there in this time, at any frame rate
const ROOF_EASE_S = 0.5; // the time to go all the way under a roof's eaves, and back out after it, at any frame rate
const ROOF_IN_S = 0.1; // more for each metre that it goes in closer than IN_M
const ROOF_M_S = 10; // and from high up no faster than this on average
// Under a roof it stays on its side of the train until the player's angle is afterM past the middle. Then it goes over the cars, upM higher.
const CROSS = { afterM: 0.3, s: 1.5, upM: 0.5 };
const ALONG = { fromM: 7, s: 1.5 }; // and this far along from what it watches it looks along the train, and moves in close to it in this time
const WALL_EASE_S = 1; // the time to come in front of a long wall, at the most: a drag can go into one at once
const WALL_M_S = 12; // and how fast it goes from one wall's place to another's
const FOLD_M = 2; // where a line turns back the track has no direction of its own this close to the end
const SKY_M = 300; // the ray that finds the ground starts this far over the camera
const SHIFT_S = 0.3; // 63 % of the way in this time, when a zoom past FAR_M moves what it looks at out of the mouth of a short tunnel
const PAN_M = 120; // as far as a right drag moves what it looks at: well inside the world drawn round the train
const PAN_BACK_M = 40; // and back along the train, where the world ends MODELS.showBehindM behind its front

/**
 * Outside leaves a tunnel with the train's front this far out of it. Its camera, 28 m behind the front, is then past the
 * mouth too. Sooner it would show the bare ground over the tunnel, and no train.
 */
export const OUT_M = 30;
const SOONER_M = 6; // the rear end's camera comes to the next tunnel first, and it is dark before it meets the wall over the mouth
const KEPT_SPARE_M = 10; // more than the camera needs, so it is never taken for lost there
const SEEN_IN_M = 6; // it stays at the mouth of a tunnel until the last car is this far in, whatever the length of the train
const FAR_M = 60; // from this far off it goes over a short tunnel
const GAP_M = 100; // the rear end is not watched from outside in a shorter gap between two tunnels: at Balboa Park it showed for 1.7 s
const SIDE = 0.1; // in a tunnel it stands at the other end once the angle in the open is this far past square to the track
const ANYWHERE = [-Infinity, Infinity];
const AT_STOP = { beforeM: 40, afterM: 30 }; // how far before and after the mark the train's front is when it is watched from the platform

/**
 * @param {object} track
 * @param {ReturnType<import('./trackPoints.js').createTrackPoints>} points
 * @param {ReturnType<import('../outsideView.js').createSpaces>} spaces
 * @param {ReturnType<import('./places.js').createPlaces>} places
 * @param {() => THREE.Object3D[]} ground the ground near the train (models.js)
 */
export function createOutsideView(track, points, spaces, places, ground) {
  const orbit = createOrbit({ far: RANGE_M, tilt: TILT, over: CITY });
  const look = createLook(); // the head underground: which way it is turned, and at a stop how much it magnifies
  const under = createUnderground(track, points);
  const roofs = createRoofs(track);
  const longWalls = createLongWalls(track);
  const fold = track.stations.find((station) => station.reverse)?.reverse.fold_s;
  const centre = new THREE.Vector3();
  const along = new THREE.Vector3(); // out of the end of the train it watches
  const across = new THREE.Vector3(); // and to the left of that
  const target = new THREE.Vector3();
  const ray = new THREE.Raycaster();
  ray.firstHitOnly = true;
  const pan = [0, 0, 0]; // what the player has moved the centre by: ahead, left, up
  let end = 1; // which end of the train: 1 the front, -1 the rear
  let northUp = false; // the way round goes by the world and not by the train
  let touched = false; // the player has an angle or a distance of their own
  let ahead = false; // that angle looks at the train from ahead of it
  let checking = false; // a check in scripts/ has put it somewhere
  let where = null; // the stretch of open air it is in, at the player's angle, or 'ahead' of the train or 'behind' it in a tunnel, or the stop it stands at; null before the first frame
  let alongM = 0; // how far from the end of the train it stands on a platform, if that is past the stand
  let lift = null; // how far the ground has pushed it up
  let underRoof = null; // how far it has gone down under a roof's eaves, 0..1
  let inFront = null; // how far it has come in front of a long wall beside the track, 0..1
  let wallClear = Infinity; // and how far from the track that wall, or the last one, has it stand
  let wallUp = 0; // and how high over the rail
  let side = null; // which side of the train it is on under a roof, 1 the left and -1 the right, or on its way over
  let toSide = 1;
  let movedIn = null; // how far it has moved in to look along the train there, 0..1
  let sCentre = 0;
  let front = 0;
  let placeFar = 0; // the distance its place goes by: the player's own, unless a zoom to that would change the place
  let shift = 0; // how far what it looks at still is from where it will be, after a zoom past FAR_M
  const isOwn = () => Array.isArray(where);
  /** The stretches of open air that a train with its front at s has a car in. */
  const openBeside = (s, air, seenInM = 0) => air.filter(([a, b]) => a < s && b > s - TRAIN.lengthM - seenInM);
  const stops = places.stands.filter(({ mark }) => !openBeside(mark, spaces.sky).length);
  const seenIn = (far) => (far < FAR_M ? SEEN_IN_M : 0); // from farther off the picture shows past the mouth, and the world behind the train is soon gone
  const airFrom = (far) => (far < FAR_M ? spaces.sky : spaces.over);
  /** The place on the track it looks at, if no tunnel is in the way: in the end car, and from high up the middle of the train. */
  function watched() {
    const behindM = CENTRE.behindM + (TRAIN.lengthM / 2 - CENTRE.behindM) * orbit.rise;
    return front + (end > 0 ? -behindM : behindM - TRAIN.lengthM);
  }
  const has = ([a, b], s) => s >= a && s <= b;
  /** How far up the line from the place it looks at the camera would stand from this far off. */
  const cameraAlong = (far) => (end * orbit.point()[0] * far) / orbit.far;
  /** Whether the end it watches, or the camera, is in a short tunnel, or not yet far enough out of it to be seen from outside. */
  function inShortTunnel(far) {
    const endOut = end > 0 || far >= FAR_M ? front - OUT_M : front - TRAIN.lengthM;
    const outAt = far < FAR_M ? Math.min(endOut, watched() + cameraAlong(far)) : endOut; // and its camera: else it showed the open air behind the cover for a moment
    const first = watched() + (end > 0 ? Math.max(cameraAlong(far), 0) : cameraAlong(far) + SOONER_M);
    const allIn = front - TRAIN.lengthM - seenIn(far); // a train that fits in it goes all the way in first, seen from the mouth
    return airFrom(far).some(([b], i, air) => {
      if (!i || b - air[i - 1][1] > SHORT_TUNNEL_M) return false;
      const fits = (end > 0 || far >= FAR_M) && b - air[i - 1][1] > TRAIN.lengthM + SEEN_IN_M;
      return (fits ? allIn : first) > air[i - 1][1] && outAt < b;
    });
  }
  /**
   * Whether the camera would stand in this stretch of open air too, and not over the tunnel past its mouth. Over the rear end it
   * comes to the next mouth ahead of the cars it watches, so between two tunnels close to each other it stays inside.
   */
  const hasCamera = ([a, b], far) => far >= FAR_M || ((end > 0 || b - a > GAP_M) && has([a, b], Math.min(Math.max(watched(), a), b) + cameraAlong(far)));

  const fromCentreOf = ([a, l, h]) => [a + CENTRE.behindM, l, h - CENTRE.heightM];
  const goHome = () => orbit.from(fromCentreOf(HOME));
  goHome();

  /** One place, or the same open air with and without the short tunnels in it. */
  const isSame = (p, q) => p === q || (Array.isArray(p) && Array.isArray(q) && p[0] <= q[1] && q[0] <= p[1]);

  /** Where it stands with the train here: at the player's angle as long as any car is under the open sky. */
  function wanted(far = placeFar) {
    if (checking) return ANYWHERE;
    if (inShortTunnel(far)) return end > 0 ? 'ahead' : 'behind';
    const open = openBeside(front, airFrom(far), seenIn(far)).filter((air) => (end < 0 || front > air[0] + OUT_M) && hasCamera(air, far)); // the rear end is watched from outside the mouth
    if (open.length) return open.find((air) => has(air, watched())) ?? open.find((air) => isSame(air, where)) ?? open.at(end > 0 ? -1 : 0);
    return stops.find(({ mark }) => front > mark - AT_STOP.beforeM && front < mark + AT_STOP.afterM) ?? (ahead ? 'ahead' : 'behind');
  }

  /** The place goes by how far off the camera is, but only the train's way along the line, or a drag, ever changes it. */
  function followZoom() {
    if (placeFar === orbit.far) return;
    if (!touched || where === null || isSame(wanted(), wanted(orbit.far))) placeFar = orbit.far;
  }

  function goTo(place) {
    where = place;
    shift = 0;
    lift = null;
    underRoof = inFront = null;
    side = movedIn = null;
    look.reset();
  }

  const inTunnel = () => where === 'ahead' || where === 'behind';
  const standOf = (stop) => (end > 0 ? stop.front : stop.rear);

  /** At a stop: on the platform, looking at where the end of the train stands. */
  function standAtStop(camera, stop) {
    const { from, back, look: toward } = standOf(stop);
    const at = back(alongM);
    points.at(from, at, camera.position);
    camera.lookAt(points.at(from, toward, target));
    return from + at[0];
  }

  /** The default angle for where the train is, from the centre. */
  function homeAngle() {
    const s = sCentre + end * (HOME[0] + CENTRE.behindM); // the track beside the camera
    const home = [HOME[0], ...places.clearOf(s, end)];
    const { share, angle } = places.under(s);
    const onPlatform = [angle[0], angle[1] * end, angle[2]];
    const part = [share, share, share ** 3]; // down only once it is past the edge of the roof
    return fromCentreOf(home.map((v, i) => v + (onPlatform[i] - v) * part[i]));
  }

  /** Back down from north up: from here on it goes round with the train again, from where it is. */
  function trainUp() {
    const [a, l, h] = orbit.point();
    target.set(0, h, 0).addScaledVector(along, a).addScaledVector(across, l);
    northUp = false;
    along.copy(points.tangent).multiplyScalar(end);
    across.copy(points.left).multiplyScalar(end);
    orbit.from([target.dot(along), target.dot(across), h]);
  }

  /** The first ground straight below the sky over a place, down to GROUND_CLEAR_M under it. */
  function groundOver(position) {
    ray.ray.origin.copy(position).y += SKY_M;
    ray.ray.direction.set(0, -1, 0);
    ray.far = SKY_M + GROUND_CLEAR_M;
    return ray.intersectObjects(ground(), true)[0];
  }

  /** Stay over the ground, rising quickly and coming down slowly. */
  function stayOverGround(position, dt) {
    const hit = groundOver(position);
    const wantedM = hit ? hit.point.y + GROUND_CLEAR_M - position.y : 0;
    lift ??= wantedM; // at once in a new place
    lift += (wantedM - lift) * (1 - Math.exp(-dt / (wantedM > lift ? GROUND_S.up : GROUND_S.down)));
    if (lift > 1e-3) position.y += lift;
  }

  return {
    /** It stands in a place of its own and not at the player's angle. */
    get underground() {
      return where !== null && !isOwn();
    },
    get zoom() {
      return this.underground ? look.zoom : 1;
    },
    /** The whole train has gone into a tunnel, and it still stands at the mouth. */
    get leftBehind() {
      return isOwn() && !checking && !openBeside(front, airFrom(placeFar), seenIn(placeFar)).length;
    },
    /** How far up and over it is: 0 as far as CITY.from, 1 at the farthest. */
    get rise() {
      return isOwn() ? orbit.rise : 0;
    },
    /** How far behind the front the world stays drawn for it: past the rear of a long train in a tunnel, as far back as a zoom goes (cameras.js lost). */
    get keptM() {
      return where === 'behind' ? TRAIN.lengthM + PAST_END_M.farthest + KEPT_SPARE_M : 0;
    },
    /** What the next spot is here. */
    get spot() {
      return !this.rise ? 'Other end' : northUp ? 'Heading up' : 'North up';
    },
    /** A drag goes round the train in the open, and looks round from where it stands underground. */
    drag(dx, dy, heightPx, fovRad, held) {
      if (this.underground) return look.drag(dx, dy, heightPx, fovRad);
      touched = true;
      return orbit.drag(dx, dy, heightPx, held);
    },
    zoomBy(times) {
      if (where === null) return; // not posed yet
      if (inTunnel()) under.zoomBy(times);
      else if (!isOwn()) {
        const { nearest, farthest } = standOf(where);
        const at = Math.min(Math.max(alongM, nearest), farthest);
        if (look.zoom > 1 || (times < 1 && at === nearest)) look.zoomBy(times); // at the stand itself it magnifies
        else alongM = times > 1 ? softZoom(at, times, [nearest, farthest]) : Math.max(at * times, nearest);
      } else {
        touched = true;
        // Over a short tunnel with the end it watches inside, there is nothing to see from nearer than FAR_M.
        orbit.zoom(times, orbit.far >= FAR_M && !isSame(wanted(), wanted(RANGE_M[0])) ? FAR_M : RANGE_M[0]);
      }
    },
    /** Whether a drag with the right button moves what it looks at, as far as the drag looks. */
    get pans() {
      return isOwn();
    },
    pan(dx, dy, heightPx, fovRad) {
      touched = true;
      const [a, l, h] = orbit.point();
      const flat = Math.hypot(a, l) || 1;
      const perPixel = (2 * orbit.far * Math.tan(fovRad / 2)) / heightPx;
      const lean = h / orbit.far; // the picture's up leans away from the camera by as much as it looks down
      const move = [(l / flat) * dx - (a / flat) * lean * dy, -(a / flat) * dx - (l / flat) * lean * dy, (flat / orbit.far) * dy];
      for (let i = 0; i < 3; i++) pan[i] = Math.min(Math.max(pan[i] + move[i] * perPixel, -PAN_M), PAN_M);
      pan[0] = end > 0 ? Math.max(pan[0], -PAN_BACK_M) : Math.min(pan[0], PAN_BACK_M); // ahead is out of the end it watches
    },
    /** The other end of the train. From high up: north up, or the way the train runs. */
    again() {
      pan.fill(0);
      if (this.rise) {
        northUp = !northUp;
        end = 1;
        orbit.turnTo(northUp ? Math.PI : HOME_TURN);
        return;
      }
      end = -end;
      if (northUp) orbit.turnTo(HOME_TURN); // in a tunnel, after north up
      northUp = false;
      where = null; // the other end may be in another place
    },
    reset() {
      end = 1;
      northUp = false;
      touched = false;
      checking = false;
      alongM = 0;
      look.reset();
      under.reset();
      if (!isOwn()) where = null;
      goHome();
      pan.fill(0);
    },
    /** The train has turned round: the end it watches is now the other one, and the view stays where it is. */
    turnRound() {
      end = -end;
      if (side !== null) [side, toSide] = [-side, -toSide];
    },
    /** Look from a world position, also underground (the browser checks in scripts/). */
    lookFrom(position) {
      checking = true;
      touched = true;
      where = ANYWHERE;
      pan.fill(0);
      target.subVectors(position, centre);
      orbit.from([target.dot(along), target.dot(across), target.y]);
    },
    start: () => (where = null),
    /** Whether there is a free way back to how it started from where it is, with the train here: not past the cars underground. */
    slidesBack(s) {
      front = s;
      return Array.isArray(wanted()) || (end > 0 && where !== 'ahead');
    },
    /** A tunnel mouth or an underground stop asks for the other place. Returns what to do once it is dark. */
    due() {
      return where === null || isSame(wanted(), where) ? null : () => goTo(wanted());
    },

    place({ s, dt = 0 }) {
      front = s;
      followZoom();
      // A zoom past FAR_M changes which covers count, and not where it is.
      const inStretch = ([from, to]) => Math.min(Math.max(watched(), from), to);
      const now = isOwn() ? wanted() : null;
      shift *= Math.exp(-dt / SHIFT_S);
      if (Array.isArray(now) && now !== where && isSame(now, where)) {
        shift += inStretch(where) - inStretch(now);
        where = now;
      }
      // With the car it watches inside a tunnel it watches the mouth, until the last car is in or the first one out.
      sCentre = inStretch(isOwn() ? where : ANYWHERE) + shift;
      points.at(sCentre, [0, 0, CENTRE.heightM], centre);
      if (northUp) {
        along.set(0, 0, -1); // the world's north (track.js at)
        across.set(-1, 0, 0);
      } else {
        along.copy(points.tangent).multiplyScalar(end);
        across.copy(points.left).multiplyScalar(end);
      }
      if (!touched) orbit.from(homeAngle());
      if (northUp && !orbit.rise) trainUp();
      const toward = northUp ? -1 : orbit.ahead * end;
      if (where === null || Math.abs(toward) > SIDE) ahead = toward > 0;
    },

    /** Returns the track the daylight in the picture goes by (environment.js). */
    pose(camera, now) {
      front = now.s;
      if (where === null) {
        this.place(now);
        goTo(wanted());
      }
      this.place(now);
      if (!isOwn()) {
        const s = inTunnel() ? under.stand(camera, front, where === 'ahead') : standAtStop(camera, where);
        look.turn(camera, UP);
        return s;
      }

      const [a, l, h] = orbit.point();
      centre.addScaledVector(along, pan[0]).addScaledVector(across, pan[1]);
      centre.y += pan[2];
      camera.position.copy(centre).addScaledVector(along, a).addScaledVector(across, l);
      camera.position.y += h;
      const sCamera = nearestTrackS(track, camera.position, sCentre, orbit.far + Math.abs(pan[0]) + 20);
      liftAboveRail(track, camera.position, sCamera);
      const sBeside = fold === undefined ? sCamera : sCentre < fold ? Math.min(sCamera, fold - FOLD_M) : Math.max(sCamera, fold + FOLD_M);
      let [left, up] = points.off(camera.position, sBeside);
      const { dt = 1 / 60 } = now;
      const wall = longWalls.at({ s: sBeside, l: left, h: up });
      const behind = touched ? wall.share : 0;
      if (wall.clear < Infinity) { // past the wall's end it eases out from there, or a quick drag would throw it out at once
        const step = inFront > 0 ? WALL_M_S * dt : Infinity; // and across to the wall on the other side it changes gently too
        wallClear = step < Infinity ? wallClear + THREE.MathUtils.clamp(wall.clear - wallClear, -step, step) : wall.clear;
        wallUp += THREE.MathUtils.clamp(wall.up - wallUp, -step, step);
      }
      inFront ??= behind;
      inFront += THREE.MathUtils.clamp(behind - inFront, -dt / WALL_EASE_S, dt / WALL_EASE_S);
      const closer = Math.sign(left) * Math.max(Math.abs(left) - wallClear, 0) * inFront;
      if (closer) camera.position.addScaledVector(points.left, -closer);
      left -= closer;
      const higher = Math.max(wallUp - up, 0) * inFront;
      camera.position.y += higher;
      up += higher;
      const hidden = touched ? roofs.hides({ s: sBeside, l: left, h: up }, sCentre) : 0;
      underRoof ??= hidden;
      const goal = Math.abs(a) < ALONG.fromM ? 0 : 1;
      if (movedIn === null || !underRoof) movedIn = goal;
      movedIn += THREE.MathUtils.clamp(goal - movedIn, -dt / ALONG.s, dt / ALONG.s);
      const aside = roofs.aside(left, a, THREE.MathUtils.smoothstep(movedIn, 0, 1), sCentre);
      const roofStep = dt / Math.max(ROOF_EASE_S + (IN_M - aside) * ROOF_IN_S, (up - EYE_M) / ROOF_M_S);
      underRoof += THREE.MathUtils.clamp(hidden - underRoof, -roofStep, roofStep);
      const eased = THREE.MathUtils.smoothstep(underRoof, 0, 1); // starts and stops gently
      const only = roofs.onlySide(sCentre);
      if (side === null || !underRoof) side = toSide = only || (left < 0 ? -1 : 1);
      else if (only) toSide = only;
      else if (left * toSide < -CROSS.afterM) toSide = -toSide;
      side += THREE.MathUtils.clamp(toSide - side, (-2 * dt) / CROSS.s, (2 * dt) / CROSS.s);
      const over = Math.sin((side * Math.PI) / 2); // starts and stops gently too
      const down = Math.max(up - EYE_M - CROSS.upM * (1 - over ** 2), 0) * eased;
      const inward = eased && (left - over * aside) * eased;
      camera.position.y -= down;
      camera.position.addScaledVector(points.left, -inward); // points.left is still at sBeside (points.off)
      if (sCamera < front + 1 && sCamera > front - TRAIN.lengthM - 1) camera.position.y += overCars(left - inward, up - down) - (up - down);
      stayOverGround(camera.position, dt);
      camera.lookAt(centre);
      return checking ? sCentre : spaces.inTheAir(sCentre);
    },
  };
}
