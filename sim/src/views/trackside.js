// Trackside: standing still beside the line while the train comes past. At a station the spot is on the
// platform, just past where the train stops. Between stations it is one of the spots measured ahead of
// time (places.js), where nothing stands between it and the train coming. A long lens keeps the train in the
// picture while it is far off. Once the last car has gone by, the view moves on to the next spot.
// E goes round the angles there: the train coming, then beside it, from behind it and from across the tracks (angles.js), each
// where it is clear. The chosen one stays when the view moves on; where it has no place, the train coming is shown until it has one.
import * as THREE from 'three';
import { MODELS, TRAIN } from '../config.js';
import { AIM_ALONG } from './angles.js';
import { createLook } from './look.js';

const UP = new THREE.Vector3(0, 1, 0);
// The view stays until the last car is by: moving on once the front was 60 m past left the train 240 m away, a dot,
// for most of the way to the next spot. It goes sooner when the next spot is close, but never before PASSED_M.
const allPassedM = () => TRAIN.lengthM - 15; // read when asked: the length is the trip's (config.js setCars)
const PASSED_M = 60;
const NEXT_M = 100; // how far the train still is from the next spot when the view gets there
const LEAD_M = 60; // a spot nearer than this would have the train on top of it at once, unless the train stops there
const STANDING_M = 40; // before its platform spot a train can be this close: it is stopping, or standing
const LOOK_ALONG_M = 30; // with the train alongside, it looks this far back along the cars
const ZOOM = 1.3;
// A spot this far behind the front still has its world drawn: inside cameras.js KEPT_M (MODELS.showBehindM - 70), past which the view moves on.
const REACH_BEHIND_M = MODELS.showBehindM - 80;
// In a tunnel a train round the bend is behind the wall. Until it comes, the view looks as far down the tunnel as it
// can see: to the last point whose straight line to the camera
// stays this close to the track's centre all the way, or where the camera stands farther out, as close as on straight track.
const IN_BORE_M = 2.3;
const SIGHT = { stepM: 10, leastM: 40, spareM: 0.3 };
// From the open the train is seen until a short cover comes between: where the straight line to it leaves the room under the cover.
const UNDER_COVER = { halfM: 3, topM: 4.6, everyM: 6 };
// Where the next spot in a tunnel would show no train for longer than this, about 2 s at 45 mph, the view stands at a place nearer
// the train that sees it now (tunnelPlaces.js, nearPlaces.js).
const HIDDEN_M = 40;
const SOON_M = 60; // with the next place in reach this soon, the view stays where it is until then
// And while the next spot would hide the train for longer than this, half a second at 70 mph, behind a tree say, the train is shown from beside it.
const BLIND_M = 15;
/** Farther off than this the train is a dot, also through the long lens. */
export const PLAIN_M = 240;
export const NEARER_LEAD_M = 30; // such a place may be this near the train: in the sharpest bends nothing farther off sees it
const KINDS = ['ahead', 'beside', 'behind', 'across']; // in the order E goes round them
const IDEAL_M = { ahead: -LOOK_ALONG_M, behind: AIM_ALONG.behind() }; // how far along from the camera it looks, if the train is there
const SIDE = { l: 1.75, h: 2 }; // from the side it looks at the near wall of a car
export const TAIL_M = { most: 150, least: 40 }; // the view behind the train looks after it this far, or until a bend, a wall or a bridge hides it (behindTable.js)
const BY_M = 10; // the views beside the train move on once the last car is this far past
const STOPPING_M = 60; // this close to where it stops, the view goes to its place for the standing train
const BESIDE_MOST_M = 110; // where the view behind the train goes no farther ahead of its last car than this
const NOSE_PAST_M = 10; // and only once the train's front is this far past it: nearer, it would look back at the nose
const STATION_M = { before: 300, after: 40 }; // a place this near where the train stops is at the station
const PLATFORM_M = 225; // and this near before the stop it is on the platform, 700 ft long, or beside it
const ARRIVES_M = 340; // from this far before the stop the view picks a place that will do there too
const LOOKS_AFTER_M = 100; // until the train is beside that place, the view looks after it from short of the platform, at most this far behind the last car
const REST_M = { rear: 45, ends: 10 }; // there it is this near behind the standing train, or this far from either end beside it
const SEEN_OFF_M = 10; // the view that sees a train off goes this far before the world round it does
const STAYS_M = 40; // after E the view behind the train stays until the train is this much farther on, a good second at full speed
const LENS = { wideM: 8, most: 6 }; // the long lens: none with the train nearer than wideM; four times as far off, twice as long, so the train still grows as it comes

/**
 * @param {ReturnType<import('./trackPoints.js').createTrackPoints>} points
 * @param {{s: number, from: number, at: number[], platform: boolean}[]} spots places.js, in order
 * @param {{openness: (s: number) => number}} [spaces] outsideView.js createSpaces: where the line is in a tunnel
 * @param {ReturnType<import('./angles.js').createAngles>} [angles] the other angles
 * @param {number[]} [stops] where the train's front stops
 * @param {{s: number, from: number, at: number[], platform: boolean, sees: number}[]} [nearer] places.js: tunnel places and how far off each sees the train
 */
export function createTracksideView(points, spots, spaces, angles, stops = [], nearer = []) {
  const look = createLook({ zoom: ZOOM });
  const target = new THREE.Vector3();
  let spot = null;
  let front = 0;
  let chosen = 'ahead'; // of KINDS; the one on show is spotKind()
  let chosenAt = -Infinity; // where the train's front was at the last E
  const spotKind = () => spot?.kind ?? 'ahead';

  const eye = new THREE.Vector3();
  const between = new THREE.Vector3();
  const sights = new Map(); // spot -> how far along the track it sees toward the train, worked out once
  function seesM(from) {
    if (from.sees) return from.sees;
    if (!spaces) return Infinity;
    if (!sights.has(from)) sights.set(from, spaces.openness(from.s) > 0 && !spaces.underCover?.(from.s) ? pastCovers(from) : downTheTunnel(from));
    return sights.get(from);
  }
  function pastCovers({ s, from, at, kind }) {
    const way = kind === 'behind' ? 1 : -1;
    const hides = (d) => {
      points.at(from, at, eye);
      points.at(s + way * d, [0, 0, 2.2], target);
      for (let m = UNDER_COVER.everyM; m < d; m += UNDER_COVER.everyM) {
        if (!spaces.underCover?.(s + way * m)) continue;
        const [l, h] = points.off(between.lerpVectors(eye, target, m / d), s + way * m);
        if (Math.abs(l) > UNDER_COVER.halfM || h > UNDER_COVER.topM) return true;
      }
      return false;
    };
    for (let d = SIGHT.leastM; d < MODELS.showAheadM; d += SIGHT.stepM) if (hides(d)) return d - SIGHT.stepM;
    return Infinity;
  }
  function downTheTunnel({ s, from, at, kind }) {
    const way = kind === 'behind' ? 1 : -1;
    points.at(from, at, eye);
    let sees = SIGHT.leastM;
    for (let d = sees; d < MODELS.showAheadM; d += SIGHT.stepM) {
      points.at(s + way * d, [0, 0, at[2]], target);
      const clear = [0.25, 0.5, 0.75].every((share) => Math.abs(points.off(between.lerpVectors(eye, target, share), s + way * d * share)[0]) < Math.max(IN_BORE_M, Math.abs(at[1]) * (1 - share) + SIGHT.spareM));
      if (!clear) break;
      sees = d;
    }
    return sees;
  }
  /** The train's front, or while that is out of sight in a tunnel the farthest point of the track in sight. */
  const inSight = () => (spotKind() === 'ahead' ? Math.max(front, spot.s - seesM(spot)) : front);
  const rear = () => front - TRAIN.lengthM;
  const away = () => (spotKind() === 'ahead' ? spot.s - inSight() : Math.min(rear() - spot.s, seesM(spot)));

  const lens = () => (spot === null ? 1 : THREE.MathUtils.clamp(Math.sqrt(Math.max(away(), 0) / LENS.wideM), 1, LENS.most));
  /** Where the train's front is when the view leaves this spot. */
  const leaves = () => {
    const after = spots.find((p) => p.s > spot.s);
    return spot.s + Math.max(PASSED_M, Math.min(allPassedM(), after ? after.s - NEXT_M - spot.s : Infinity));
  };
  // A platform spot may stand short of the stopped front, at the platform's end (places.js): it is the train's
  // until the front is past the stop.
  const ahead = (p) => (p.platform ? Math.max(p.s, p.from + 1) : p.s) > front;
  const tailOf = (p) => THREE.MathUtils.clamp(Math.min(seesM(p), p.losesM ?? Infinity), TAIL_M.least, TAIL_M.most);
  const tailM = () => (spotKind() === 'behind' ? tailOf(spot) : BY_M);
  const done = () => {
    if (spot === null) return true;
    if (spotKind() === 'ahead') return front > leaves() || spot.s - front > MODELS.showAheadM;
    return rear() - spot.s > tailM() || spot.s > front;
  };
  const last = spots.at(-1);

  // Where the camera stands along the line at a spot (pose), which must lie where the world is drawn round the train.
  const standsAt = (p) => Math.min(p.s, p.from + 1);
  const inReach = (p) => standsAt(p) - front <= MODELS.showAheadM && front - standsAt(p) < REACH_BEHIND_M;
  /**
   * The next spot the train comes to: a platform it is stopping at, or the first one far enough ahead. Only one where the world
   * is drawn: a spot farther ahead waits for the train in the void. With none such ahead yet, the nearest one ahead in reach,
   * or the last one behind from which the train is still seen.
   */
  const nextSpot = () =>
    spots.find((p) => ahead(p) && inReach(p) && (p.platform && p.s - front <= STANDING_M ? true : p.s - front >= LEAD_M)) ??
    spots.find((p) => ahead(p) && inReach(p)) ??
    spots.findLast((p) => p.s <= front && inReach(p)) ??
    spots.find(ahead) ??
    last;
  /** That spot, or where it would show an empty tunnel for too long, the farthest nearer place that has the train in sight, or will first. */
  const comes = (p) => p.s - Math.min(seesM(p), PLAIN_M); // where the train's front comes into sight
  function next() {
    const nearest = nextSpot();
    const to = (nearest && passing(nearest) && spots.find((p) => lasts(p, arriving()) && inReach(p) && !hides(p))) || nearest;
    if (!to || comes(to) - front <= HIDDEN_M) return to;
    const before = nearer.filter((p) => p.s < to.s && p.s - front >= NEARER_LEAD_M);
    return before.findLast((p) => comes(p) <= front) ?? before.reduce((first, p) => (comes(p) < comes(first) ? p : first), to);
  }

  /** Not another place at a station the train is leaving: that is the same picture again, with a dark moment before it. */
  const atStop = (place, stop) => stop - place.s < STATION_M.before && place.s - stop < STATION_M.after;
  const leaving = (place) => spot !== null && stops.some((stop) => stop - front <= -2 && atStop(spot, stop) && atStop(place, stop));
  const onTheWay = (place) => (place && !leaving(place) ? place : null);
  /** Coming into a station the view changes once, to a place that is still right when the train has stopped, and stays there. */
  const arriving = () => stopping(ARRIVES_M);
  function lasts(place, stop) {
    if (stop === undefined || !atStop(place, stop)) return false;
    if ((place.kind ?? 'ahead') === 'ahead') return place.s > stop - PASSED_M;
    const past = stop - TRAIN.lengthM - place.s; // how far the last car will be past it
    return place.kind === 'behind' ? past > 0 && past < Math.min(REST_M.rear, tailOf(place)) : past < -REST_M.ends && place.s < stop - REST_M.ends;
  }
  /** On the platform the train is coming to, but not where the view could stay. */
  const passing = (place) => {
    const stop = arriving();
    return stop !== undefined && stop - place.s < PLATFORM_M && !lasts(place, stop);
  };
  /** An angle's place for the train standing at the stop it is coming to, or null. */
  function atRest(kind) {
    const stop = arriving();
    if (stop === undefined || !angles) return null;
    return angles.standing(kind, stop, TRAIN.lengthM) ?? (kind === 'behind' ? null : angles.near(kind, stop - TRAIN.lengthM + REST_M.ends, stop - REST_M.ends, stop - TRAIN.lengthM / 2));
  }
  /** That place, if it shows the train by now, or null. */
  function standingSoon(kind) {
    const place = atRest(kind);
    return place && place.s < (kind === 'behind' ? Math.min(rear() + BESIDE_MOST_M, front - NOSE_PAST_M) : front) ? place : null;
  }
  /** Where an angle has its place for the train as it is, standing, stopping or on its way, or null. */
  const placeNow = (kind) => (kind === 'ahead' ? next() : angles?.standing(kind, stopping() ?? front, TRAIN.lengthM) ?? null);
  const hides = (p) => p.s - seesM(p) - front > BLIND_M;
  /** The train coming, or from the side while it would be out of sight. Where that would last and there is no room beside it, from behind. */
  function coming() {
    const to = next();
    const passed = !ahead(to); // with no place ahead in reach
    const after = spots.find(ahead);
    const staysFor = Math.min(after ? standsAt(after) - MODELS.showAheadM : Infinity, standsAt(to) + REACH_BEHIND_M) - front; // until the next place is in reach, or this one no longer is
    const long = passed ? rear() - to.s > BY_M && staysFor > SOON_M : comes(to) - front > HIDDEN_M;
    const stays = passed && spot !== null && spot.s > to.s ? spot : to; // never back to a place the train has passed
    if (!long && !hides(to)) return stays;
    const from = (kind) => {
      const place = onTheWay(placeNow(kind));
      return place && passing(place) ? standingSoon(kind) : place;
    };
    return from('beside') ?? from('across') ?? (long ? from('behind') : null) ?? stays;
  }
  const stopping = (within = STOPPING_M) => stops.find((stop) => stop - front > -2 && stop - front < within);
  /** Until the train is beside the place for the chosen angle there: looking after it from short of the platform, or null. */
  function fromOutside() {
    const last = Math.min(arriving() - PLATFORM_M, front - 30);
    const place = angles.near('behind', rear() - LOOKS_AFTER_M, last, last);
    return place && place !== spot && rear() - place.s < tailOf(place) ? place : null;
  }
  /** And where the view goes when it moves on by itself: far enough along for the train to go by it. */
  function placeNext() {
    if (chosen === 'ahead') return coming();
    const soon = standingSoon(chosen);
    if (soon) return onTheWay(soon) ?? coming();
    const nearby = chosen === 'behind' ? angles.near(chosen, rear(), front - 30, rear() + 40) : angles.near(chosen, front - 80, front - 5, front - 20);
    if (nearby && !(passing(nearby) && atRest(chosen))) return onTheWay(nearby) ?? coming();
    return (atRest(chosen) && fromOutside()) ?? coming();
  }
  /** Leaving a station, the view looks after the train until the next place has it in sight, a second or two. */
  const seesOff = (to) => spot !== null && (to.kind ?? 'ahead') === 'ahead' && hides(to) && front - standsAt(spot) < REACH_BEHIND_M - SEEN_OFF_M && stops.some((stop) => stop - front <= -2 && atStop(spot, stop));
  /** Where the view should be now, if that is another place. */
  function moveTo() {
    const lost = rear() - spot?.s > spot?.losesM; // false where the place has no such number
    if (chosen === 'behind' && front >= chosenAt && front - chosenAt < STAYS_M && !lost) return null;
    if (spotKind() === chosen && spot !== null && lasts(spot, arriving()) && !done()) return null;
    const standing = chosen !== 'ahead' && stopping() !== undefined ? placeNow(chosen) ?? (spotKind() === 'behind' ? standingSoon(chosen) : null) : null;
    const to = standing ?? (done() ? placeNext() : spot);
    return to === spot || (standing === null && seesOff(to)) ? null : to;
  }
  /** Whether E can go to this angle here: it is another one, and shows the train. */
  function isOther(kind) {
    const place = kind === spotKind() ? null : placeNow(kind);
    return place !== null && !(kind === 'ahead' && hides(place));
  }
  /** Those there are, in the order E goes round them. */
  function others() {
    const i = KINDS.indexOf(spotKind());
    return [...KINDS.slice(i + 1), ...KINDS.slice(0, i)].filter(isOther);
  }

  return {
    get zoom() {
      return look.zoom * lens();
    },
    drag: (dx, dy, ...picture) => look.drag(dx / lens(), dy / lens(), ...picture),
    zoomBy: look.zoomBy,
    reset: look.reset,
    /** What E goes to, or null where there is one angle only. The HUD asks every frame, so it stops at the first. */
    get spot() {
      return KINDS.some(isOther) ? 'Next angle' : null;
    },
    again() {
      const [kind] = others();
      if (!kind) return;
      spot = placeNow((chosen = kind));
      chosenAt = front;
    },
    /** How far behind the train's front the camera may stand (cameras.js), when that is farther than the other views do. */
    get keptM() {
      return spotKind() === 'behind' ? TRAIN.lengthM + TAIL_M.most + 30 : undefined;
    },
    start() {
      chosen = 'ahead';
      spot = null; // chosen afresh, so a place at this station is as good as any
      spot = coming();
    },
    /** What it changes to, or null. Once the picture goes dark for it there is a new place: a dark moment never ends on the same one. */
    due() {
      const to = moveTo();
      return to && (() => (spot = moveTo() ?? to));
    },
    place: ({ s }) => (front = s),
    /** How far the train still has to come before it is in the picture (scripts/tunnel-places.mjs). */
    unseenM: () => inSight() - front,

    pose(camera, { s }) {
      front = s;
      if (spot === null) spot = next();
      points.at(spot.from, spot.at, camera.position);
      const seen = inSight();
      const kind = spotKind();
      const ideal = Math.min(IDEAL_M[kind] ?? AIM_ALONG[kind](Math.abs(spot.at[1])), kind === 'behind' ? seesM(spot) : Infinity);
      const along = THREE.MathUtils.clamp(spot.s - seen + ideal, 5 - TRAIN.lengthM, -5); // somewhere on the train
      const sideOn = kind === 'beside' || kind === 'across';
      camera.lookAt(points.at(seen, sideOn ? [along, Math.sign(spot.at[1]) * SIDE.l, SIDE.h] : [along, 0, 1.8], target));
      look.turn(camera, UP);
      return Math.min(spot.s, spot.from + 1);
    },
  };
}
