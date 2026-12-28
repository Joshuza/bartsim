// The opening: each trip starts with one unbroken camera move. It begins on the line a little way ahead
// of the train, at eye height, looking back at the front of the lead car, and pushes in toward it. On the way the view
// turns round to face down the line, and the camera backs in through the operator's windshield and comes to rest at the
// eye, exactly where the cab view has it, so the cab view takes over with nothing to see. There is no cut and no fade.
// The train answers to every control from the first frame, as the rule "a trip starts under the player's control at
// once" asks. Any key, click or wheel plays the rest of the same path within OPENING.handOverS.
//
// How it moves: along one curve that bends one way only,
// with its speed eased from rest to rest by arc length (Perlin's smootherstep), so the speed rises and falls once.
// The view turns round over the whole of the move's time with the same easing, so the turn rate also rises and falls
// once, smoothly from rest to rest, and toward the platform, where the riders are getting on. Squeezed into
// three seconds the half turn ran at 115°/s, with the train and the platform out of
// sight; spread over all 4.25 s of the move
// the half turn peaks under 80°/s.
// The lens opens from a long one at the start to the player's own by the end.
//
// The path, in the frame of the lead car (car.js placeOnTrack: +Z ahead, +X left, +Y up, from the nose at the rail),
// keeps inside the space the train itself sweeps (the line ahead is clear, or the train could not run there) until it
// reaches the glass. At the eye's height only the operator's windshield is on the way in.
// The cab model is made to be seen from the operator's seat, and backing in keeps the rest of it behind the
// camera. How far ahead it starts at each station is measured in the models (scripts/opening-room.mjs).
import * as THREE from 'three';
import { CAR } from '../config.js';
import { AHEAD_AT } from './openingRoom.js';

export const OPENING = {
  holdS: 1.2, // the first picture stands still: 0.8 s under the fading loading screen, then a moment in the clear
  lengthS: 4.25, // the move after it
  handOverS: 0.6, // after a key, a click or the wheel
  fromLeftM: 0.6, // where it starts: this far left of the centre of the line (the operator sits right of it)
  fromUpM: 2.6, // and this high over the rail: a person's eye on a platform about 1 m over the rail
  bend: 0.4, // the curve's middle point stands this share of the way back from the start, in line with the eye
  look: [0, 2, 0], // what it looks at first: the front of the lead car
  turn: [0, 1], // the share of the move's time over which the view turns round to the player's
  lensDeg: 45, // the lens at the start, vertical; it opens to the player's own
};
const AT_STOP_M = 30; // a train whose front is this near where a trip starts at a stop stands there
const TABLE_STEPS = 200; // points along the curve for its arc length

const clamp01 = (x) => Math.min(Math.max(x, 0), 1);
/** Ken Perlin's smootherstep: from rest to rest, with no jolt in speed or in its change. */
export const smoother = (x) => {
  const t = clamp01(x);
  return t * t * t * (t * (6 * t - 15) + 10);
};

/**
 * How far ahead of the nose the move starts for a train with its front at s, and the side its platform is on (left 1
 * for the train's left, -1 for its right), or null away from a stop or where the station has no room for it.
 * @param {ReturnType<import('./places.js').createPlaces>} places
 * @param {string} way 'north' or 'south'
 * @param {Record<string, number>} [table] metres ahead by station and way: AHEAD_AT, or a check's own
 */
export function aheadHere(places, s, way, table = AHEAD_AT) {
  const stand = places.stands.find(({ start }) => Math.abs(start.s - s) < AT_STOP_M);
  const aheadM = stand ? table[`${stand.name} ${way}`] ?? null : null;
  return aheadM ? { aheadM, left: stand.start.left } : null;
}

/** Where the move starts, [x, y, z] in the lead car's frame, `aheadM` ahead of the nose. */
export const startAt = (aheadM) => [OPENING.fromLeftM, OPENING.fromUpM, aheadM];

/** The curve's point at parameter b (0 to 1): a quadratic Bézier from `from` through the bend to `end`. */
function bezier(b, from, end, out = [0, 0, 0]) {
  const bend = [end[0], end[1], from[2] + (end[2] - from[2]) * OPENING.bend];
  for (let k = 0; k < 3; k++) out[k] = (1 - b) * (1 - b) * from[k] + 2 * b * (1 - b) * bend[k] + b * b * end[k];
  return out;
}

/**
 * The curve's parameter at each share of its length, for `from` to the eye: so the move is eased by distance.
 * @returns {(share: number) => number}
 */
export function byLength(from, end = CAR.eye) {
  const lengths = [0];
  let before = bezier(0, from, end);
  for (let i = 1; i <= TABLE_STEPS; i++) {
    const here = bezier(i / TABLE_STEPS, from, end);
    lengths.push(lengths[i - 1] + Math.hypot(...here.map((v, k) => v - before[k])));
    before = here;
  }
  const total = lengths[TABLE_STEPS];
  return (share) => {
    const want = clamp01(share) * total;
    let i = 1;
    while (i < TABLE_STEPS && lengths[i] < want) i++;
    const piece = lengths[i] - lengths[i - 1];
    return (i - 1 + (piece > 0 ? (want - lengths[i - 1]) / piece : 0)) / TABLE_STEPS;
  };
}

/**
 * How far along the move is t seconds in, the hold included, as a share of the path's length. `skipAt`: the time of a key; from then the
 * rest plays within OPENING.handOverS.
 */
export function progressAt(t, skipAt = null) {
  let p = smoother((t - OPENING.holdS) / OPENING.lengthS);
  if (skipAt !== null) {
    const from = smoother((skipAt - OPENING.holdS) / OPENING.lengthS);
    p = Math.max(p, from + (1 - from) * smoother((t - skipAt) / OPENING.handOverS));
  }
  return p;
}

/** The share of the move's time at which it is `p` of the way along: smoother's inverse, by halving. */
function timeAt(p) {
  let [lo, hi] = [0, 1];
  for (let i = 0; i < 30; i++) [lo, hi] = smoother((lo + hi) / 2) < p ? [(lo + hi) / 2, hi] : [lo, (lo + hi) / 2];
  return (lo + hi) / 2;
}

/** How far the view has turned to the player's, at `p` of the way: by the move's time, so a skip hurries it too. */
export const turnAt = (p) => smoother((timeAt(p) - OPENING.turn[0]) / (OPENING.turn[1] - OPENING.turn[0]));

/** The way a camera at `from` looks at `to`, as [yaw, pitch] in radians (three.js 'YXZ'; a camera looks along -Z). */
export function aim(from, to) {
  const d = to.map((v, k) => v - from[k]);
  return [Math.atan2(-d[0], -d[2]), Math.atan2(d[1], Math.hypot(d[0], d[2]))];
}

/**
 * The yaw to end on: the player's, counted round from `startYaw` about a half turn toward the platform.
 * @param {number} ownYaw the player's view's yaw
 * @param {number} left 1 for a platform on the train's left: looking back at the train, the view turns to its right
 */
export function endYaw(startYaw, ownYaw, left = 1) {
  const half = startYaw - left * Math.PI;
  return ownYaw + 2 * Math.PI * Math.round((half - ownYaw) / (2 * Math.PI));
}

/** Whether a point in the lead car's frame is in its cab, where the car is drawn from within. */
export function inCab([x, y, z]) {
  const { halfM, roofM, frontM, depthM } = CAR.cabBox;
  return Math.abs(x) < halfM && y < roofM && z < frontM && z > -depthM;
}

/**
 * The camera at `p` of the way: its place in the lead car's frame, its yaw and pitch and its lens.
 * @param {{from: number[], toLength: (share: number) => number, start: number[], left: number}} path pathFrom's
 * @param {number[]} end the player's view's place in the car's frame
 * @param {number[]} own the player's view's [yaw, pitch]
 * @param {number} ownLensDeg the player's lens, vertical
 */
export function poseAt(p, { from, toLength, start, left }, end, own, ownLensDeg) {
  const place = bezier(toLength(p), from, end);
  const turned = turnAt(p);
  const yaw = start[0] + (endYaw(start[0], own[0], left) - start[0]) * turned;
  const pitch = start[1] + (own[1] - start[1]) * turned;
  return { place, yaw, pitch, lensDeg: OPENING.lensDeg + (ownLensDeg - OPENING.lensDeg) * turned };
}

/** The path of a move that starts `aheadM` ahead of the nose, by a platform on the train's `left` (1) or right, for poseAt. */
export function pathFrom(aheadM, left = 1) {
  const from = startAt(aheadM);
  return { from, toLength: byLength(from), start: aim(from, OPENING.look), left };
}

/** @param {{now: () => number}} io the clock in seconds */
export function createOpening({ now }) {
  const car = new THREE.Quaternion();
  const toCar = new THREE.Quaternion();
  const own = new THREE.Quaternion();
  const local = new THREE.Vector3();
  const euler = new THREE.Euler(0, 0, 0, 'YXZ');
  let path = null;
  let runs = null; // while it is on: whether its time runs
  let t = 0;
  let last = 0;
  let skipAt = null;
  let cab = false;
  let lensDeg = null;
  let shown = null; // a share of the way to show whatever the time: behind the black, to make ready what it sees

  return {
    /** Whether it is on. */
    get on() {
      return runs !== null;
    },
    /** Whether it is on and outside the cab, so the whole train is drawn. */
    get outside() {
      return runs !== null && !cab;
    },
    /** Seconds into it (the checks in scripts/). */
    get t() {
      return t;
    },
    /** Its lens now, vertical degrees, or null for the player's own. */
    get fovDeg() {
      return runs ? lensDeg : null;
    },
    /**
     * Start it, `aheadM` ahead of the nose by a platform on the train's `left` (1) or right (-1).
     * @param {() => boolean} running its time runs only while this is true: not behind the black before the trip
     */
    begin(aheadM, running, left = 1) {
      path = pathFrom(aheadM, left);
      runs = running;
      t = 0;
      skipAt = null;
      cab = false;
      lensDeg = OPENING.lensDeg;
      last = now();
    },
    /** Play the rest within OPENING.handOverS (a key, a click, the wheel). */
    hurry() {
      if (runs && skipAt === null) skipAt = t;
    },
    /** End it at once. */
    stop() {
      runs = null;
      cab = false;
      shown = null;
    },
    /** Show it `p` of the way along until called with null, its own time held (game.js warmOpening). */
    preview(p) {
      shown = p;
    },
    /**
     * Once a frame, after the player's view has posed the camera: draw it from the move's place instead.
     * @param {number} ownLensDeg the player's lens
     */
    apply(camera, rig, ownLensDeg) {
      if (!runs) return;
      const at = now();
      if (runs()) t += Math.min(Math.max(at - last, 0), 0.1);
      last = at;
      const p = shown ?? progressAt(t, skipAt);
      if (p >= 1) return this.stop();
      rig.updateMatrixWorld();
      rig.getWorldQuaternion(car);
      toCar.copy(car).invert();
      const end = rig.worldToLocal(local.copy(camera.position)).toArray();
      euler.setFromQuaternion(own.copy(camera.quaternion).premultiply(toCar));
      const pose = poseAt(p, path, end, [euler.y, euler.x], ownLensDeg);
      cab = inCab(pose.place);
      lensDeg = pose.lensDeg;
      camera.position.copy(rig.localToWorld(local.fromArray(pose.place)));
      camera.quaternion.setFromEuler(euler.set(pose.pitch, pose.yaw, 0, 'YXZ')).premultiply(car);
      return undefined;
    },
  };
}
