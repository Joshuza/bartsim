// How the cars beside the line drive: each keeps a safe way behind the one ahead, waits in the queue at a
// red light, takes turns where streets cross, and merges where one lane runs into another. No drawing here;
// traffic.js shows the cars this moves, and test/trafficFlow.test.js follows them without a browser.
//
// Each car follows the one ahead by the Intelligent Driver Model, a standard formula that gives a car's
// acceleration from its speed, the gap ahead and how fast that gap closes (Treiber, Hennecke and Helbing 2000,
// https://traffic-simulation.de/info/info_IDM.html). A red light counts as a parked car at the line.
//
// The cars move in steps of STEP_S on the run's own clock, so pausing the run stops them, and only lanes
// within REACH_M of the camera are driven at all.
import { Vector3 } from 'three';
import { seededRandom } from './peoplePlacement.js';
import { SHAPES, dressed, inLane, laneOf, leanOn, pointOn, speedAt, stand } from './trafficPlacement.js';
import { lampAt, timesOf } from './trafficSignals.js';

export const STEP_S = 0.1;
const REACH_M = 1500; // further than traffic.js draws them on High; it passes its own reach for the level in force
const SETTLE_S = 25; // driven ahead before the first picture, so that queues have begun; longer would hold the first picture up
const JUMP_S = 3; // when the clock jumps further than this, the cars start afresh

// The driver. Speeding up and braking are the model's usual figures for a car in town; the standing gap
// gives a queue 7.2 m a car, near the 25 ft (7.6 m) traffic engineers count on.
const DRIVER = { speedUp: 1.8, brake: 2.2, followS: 1.1, standM: 2.5 };
const HARDEST = 8; // m/s2, a car's emergency braking on a dry road
const STOPS_WELL = 3; // m/s2: a driver who would need more than this to stop at a yellow light drives on
const LINE_GAP_M = 1; // from a waiting car's nose to the line
const SLOWEST_OUT_MPS = 4; // a car creeping off the end of a road goes no slower than this (shownOf)
const OUT_SPARE_M = 0.5; // a car waiting at the end of a road in view stops this far before it would begin to fade
const LOOK_M = 130; // how far ahead a driver looks for lines and merging cars
const ZIP_S = 7; // two lanes' cars fall in line with each other over this long before the lanes come together
const BESIDE_M = 2.8; // lanes nearer than this are together: a truck in one would touch a truck in the other
const SPARE_S = 1; // a car at a stop sign goes when it can be across this long before the next one comes

const EXIT_SHARE = 0.3; // of a lane's cars take each way off it (ASSUMED)
const MERGE_LOOK_M = 30; // cars this near behind where a lane comes in make the merging car wait for a gap (ASSUMED)
const MERGE_MOVING_MS = 3; // a car ahead at a merge going faster than this takes no room past a crossing (ASSUMED)
const CHANGE_S = 0.8; // a car changes lanes only into a gap this many seconds long behind and before it, besides DRIVER.standM (ASSUMED)
// Seconds from one car's tail to the next one's nose: at least LEAST_S, and on average a lane's own `gapS` more.
const LEAST_S = 1.1;
// Drivers do not all wish for the same speed on one road: each keeps a share of the limit of its own, spread this much
// (ASSUMED from the rule that a road's 85th percentile speed lies about 5 mph over its mean, near 10% at 30 to 50 mph;
// NHTSA's National Traffic Speeds Survey III, 2015, finds 10 to 13 mph across many roads). Faster drivers catch up
// with slower ones, so the cars go in loose groups.
const KEEN_SPREAD = 0.1;
const KEEN_MOST = 0.2; // no driver wishes for more than this share over or under the limit
const KEEN_SEED = 7919; // the drivers' speeds have their own draws, so the cars come and look as they did before

const openEnd = new Vector3();

const front = (car) => car.d + car.lengthM / 2;
const rear = (car) => car.d - car.lengthM / 2;
const halfBrake = 2 * Math.sqrt(DRIVER.speedUp * DRIVER.brake);

/** How hard a driver at speed `v`, who would go `wish`, speeds up or brakes with `gap` metres to a car doing `ahead`. */
function following(v, wish, gap, ahead) {
  const keep = DRIVER.standM + Math.max(0, v * DRIVER.followS + (v * (v - ahead)) / halfBrake);
  const free = Math.max(1 - (v / wish) ** 4, -1);
  return DRIVER.speedUp * (free - (keep / Math.max(gap, 0.1)) ** 2);
}

/** Brake for a line `left` metres ahead, no harder than it takes: the model alone stamps on the brakes when a light changes. */
function halting(v, wish, left) {
  const a = following(v, wish, left + DRIVER.standM, 0);
  return left > 0 ? Math.max(a, (-1.2 * v * v) / (2 * left)) : a;
}

/** How many metres of `lane`, from its end (`back`) or its start, lie right beside the lane it joins or leaves at `at`. */
function together(lane, other, at, back) {
  const [a, b, c] = [new Vector3(), new Vector3(), new Vector3()];
  for (let m = 2; m < lane.lengthM; m += 2) {
    const there = at + (back ? -m : m);
    if (there < 1 || there > other.lengthM - 1) return m;
    pointOn(lane, back ? lane.lengthM - m : m, a);
    pointOn(other, there - 1, b);
    pointOn(other, there + 1, c).sub(b).normalize();
    a.sub(b);
    if (Math.abs(a.x * c.z - a.z * c.x) > BESIDE_M) return m + 4; // the two run out at slightly different lengths
  }
  return lane.lengthM;
}

/** The lanes with what joins them up: what runs into or out of each, its stop lines, and its cars, rearmost first. */
function connected(raws, crossings) {
  const lanes = raws.map((raw, i) => ({
    ...laneOf(raw), weight: inLane(raw), gapS: raw.gapS ?? 3, trucks: raw.trucks, random: seededRandom(i + 1), keenRandom: seededRandom(i + KEEN_SEED),
    stops: (raw.stops ?? []).map((stop) => ({ ...stop })), joins: [], exits: [], beside: [], into: null, from: null,
    cars: [], awake: false, nextS: 0, startSeen: false, endSeen: false,
  }));
  const places = crossings.map((crossing) => ({ ...crossing, approaches: [], inside: [0, 0, 0, 0] }));
  raws.forEach(({ into, from, beside = [], change = false }, i) => {
    const lane = lanes[i];
    lane.beside = beside.map(([other, starts, ends, shift]) => ({ lane: lanes[other], starts, ends, shift }));
    for (const [k, stop] of lane.stops.entries()) {
      stop.place = places[stop.crossing];
      stop.place.approaches.push({ lane, stop });
      if (stop.place.lights) stop.times = timesOf(stop.place, stop.turn);
      stop.next = lane.stops[k + 1] ?? null;
      stop.overS = Math.sqrt((2 * (stop.to - stop.at + 5)) / DRIVER.speedUp) + SPARE_S;
    }
    if (into) lane.into = { lane: lanes[into[0]], at: into[1] };
    if (from) {
      lane.from = { lane: lanes[from[0]], at: from[1], besideM: together(lane, lanes[from[0]], from[1], false) };
      lane.from.lane.exits.push({ lane, at: from[1], share: from[2] ?? EXIT_SHARE, besideM: lane.from.besideM, change });
    }
  });
  for (const lane of lanes) {
    lane.exits.sort((a, b) => a.at - b.at);
    if (!lane.into) continue;
    const { lane: other, at } = lane.into;
    // Cars still held at a line before the meeting place are not in the way of the other lane's.
    const besideM = together(lane, other, at, true);
    lane.into.besideM = besideM;
    const free = (stops, end) => Math.max(end - besideM - ZIP_S * speedAt(other, at), ...stops.filter((s) => s.at < end).map((s) => s.at));
    other.joins.push({ lane, at, besideM, shift: at - lane.lengthM, freeHere: free(other.stops, at), freeThere: free(lane.stops, lane.lengthM) });
  }
  return { lanes, places };
}

/** A car coming onto a lane `d` metres along it, and the way out it will take. */
function carOn(lane, d, look, v) {
  const car = { ...look, keen: keenOf(lane.keenRandom), lengthM: SHAPES[look.shape].lengthM, v, a: 0, went: 0, rolledM: 0, ageS: 0, waits: 0, goes: null, box: null, boxM: 0, lane, d, exit: null, stop: 0, past: null, pastAt: 0, cameAt: d };
  settleOn(car, lane, d);
  return car;
}

/** A driver's share of the limit: normal round 1 (Box-Muller from two draws), at most KEEN_MOST off. */
function keenOf(random) {
  const n = Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
  return 1 + Math.max(-KEEN_MOST, Math.min(KEEN_MOST, KEEN_SPREAD * n));
}

/** What a car needs to know of a lane it has just come onto: its next line, and whether it turns off on the way. */
function settleOn(car, lane, d) {
  car.lane = lane;
  car.d = d;
  car.cameAt = d;
  car.stop = lane.stops.findIndex((stop) => stop.at > front(car));
  if (car.stop < 0) car.stop = lane.stops.length;
  car.exit = exitAfter(car, lane, d);
}

/** The way off `lane` a car takes, the first more than 30 m past `d` that its draw picks, if any. */
const exitAfter = (car, lane, d) => lane.exits.find((exit) => exit.at > d + 30 && (exit.lane.trucks || !SHAPES[car.shape].trucks) && lane.random() < exit.share) ?? null;

/** Whether the lane a lane change (`out`) leads into has a gap for the car where it will come in, CHANGE_S before
 *  and behind it, and its first stretch is clear. Without one the driver keeps to their lane. */
function roomFor(car, out) {
  const link = out.lane;
  const { lane: target, at } = link.into;
  if (!link.awake || !target.awake) return false;
  const first = link.cars[0];
  if (first && rear(first) < car.lengthM + DRIVER.standM) return false;
  const here = at - link.lengthM + (car.d - out.at); // where the car is in the other lane's count, the two side by side
  const k = target.cars.findIndex((other) => other.d > here);
  const ahead = k < 0 ? null : target.cars[k];
  const behind = target.cars[(k < 0 ? target.cars.length : k) - 1];
  if (ahead && rear(ahead) - (here + car.lengthM / 2) < DRIVER.standM + CHANGE_S * car.v) return false;
  return !behind || here - car.lengthM / 2 - front(behind) >= DRIVER.standM + CHANGE_S * behind.v + 2 * Math.max(0, behind.v - car.v);
}

/** Put a car among its lane's, which stay in order along it. */
function slotIn(cars, car) {
  let k = cars.length;
  while (k > 0 && cars[k - 1].d > car.d) k -= 1;
  cars.splice(k, 0, car);
}

/** What `read` (pointOn, leanOn) gives `d` metres along the way a car takes, which may start on the lane it came from and end on the next. */
function onWay(read, car, d, target) {
  const { lane, exit } = car;
  if (d < car.cameAt && car.past) return read(car.past, Math.max(car.pastAt + d - car.cameAt, 0), target);
  if (exit && d > exit.at) return read(exit.lane, d - exit.at, target);
  if (d > lane.lengthM && lane.into) return read(lane.into.lane, lane.into.at + d - lane.lengthM, target);
  return read(lane, Math.max(0, Math.min(d, lane.lengthM)), target);
}

/** The point `d` metres along the way a car takes. */
export const pointOnWay = (car, d, target) => onWay(pointOn, car, d, target);

/** Whether there is room past a crossing for one more car, so nobody has to stop in the middle of it. */
function roomPast(car, stop, k) {
  const { cars, into, lengthM } = car.lane;
  // where it may have to wait next: the next line, or the end of a lane that runs into another
  const end = stop.next ? stop.next.at : into ? lengthM : null;
  if (end === null) return true;
  // at a merge a car still moving will be gone, unless the lane it runs into stands still where it comes in or has
  // cars coming up to that place, that the merging car must let by first
  const busy = !stop.next && into.lane.cars.some((o) => (o.v < MERGE_MOVING_MS && front(o) > into.at && rear(o) < into.at + car.lengthM + DRIVER.standM) || (o.d < into.at && o.d > into.at - MERGE_LOOK_M));
  const takes = (other) => stop.next || busy || other.v < MERGE_MOVING_MS;
  let left = end - stop.to - car.lengthM - DRIVER.standM;
  if (left <= 0) return stop.next || !cars[k + 1] || !takes(cars[k + 1]); // two lines that close: it waits at the second
  for (let i = k + 1; i < cars.length && front(cars[i]) < end && left > 0; i++) if (takes(cars[i])) left -= cars[i].lengthM + DRIVER.standM;
  return left > 0;
}

const othersInside = ({ place, turn }) => place.inside.some((count, t) => t !== turn && count > 0);

/** Whether a car waiting at a stop sign may go: nobody came first, nobody is crossing or about to. */
function turnAt(car, { place, turn, overS }) {
  for (const { lane, stop } of place.approaches) {
    if (stop.turn === turn || !lane.awake) continue;
    for (let i = lane.cars.length - 1; i >= 0; i--) {
      const other = lane.cars[i];
      const left = stop.at - front(other);
      if (left < 0 || left > LOOK_M) continue;
      if (other.goes === stop || (other.waits === car.waits && stop.halt && stop.turn < turn)) return false;
      if (stop.halt ? other.waits > car.waits : left < Math.max(other.v, 4) * overS) return false;
      break; // only the first of them
    }
  }
  return true;
}

/** Whether a car may cross its next line, `left` metres ahead of its nose. One that cannot stop well any more drives on. */
function mayCross(car, stop, left, k, timeS) {
  const { v } = car;
  const lamp = stop.place.lights ? lampAt(stop.times, timeS) : 'green';
  if (lamp === 'red') return v ** 2 / (2 * HARDEST) > left;
  const clear = () => !othersInside(stop) && roomPast(car, stop, k);
  if (!stop.halt) return v ** 2 / (2 * STOPS_WELL) > left || (lamp === 'green' && clear());
  if (car.goes !== stop && car.waits > 0.5 && clear() && turnAt(car, stop)) car.goes = stop;
  return car.goes === stop;
}

/** The nearest car ahead of `d` in another lane's line, `shift` metres on in this lane's count, that is past `free`. */
function nearestAhead(cars, d, shift, free) {
  for (const car of cars) if (car.d + shift > d && front(car) > free) return car;
  return null;
}

/** The least a car may speed up, for the cars of other lanes it meets where lanes join and part. */
function besideOthers(car, wish) {
  const { lane, d, v, exit } = car;
  const nose = front(car);
  let a = HARDEST;
  const yieldTo = (other, shift, toGo) => {
    if (!other) return;
    const found = following(v, wish, rear(other) + shift - nose, other.v);
    a = Math.min(a, toGo > 10 ? Math.max(found, -STOPS_WELL) : found);
  };
  // Everyone who will be on the lane past the meeting place falls in line, whichever way they come.
  if (lane.into && !exit) {
    const main = lane.into.lane;
    const own = main.joins.find((join) => join.lane === lane);
    const toGo = lane.lengthM - d - own.besideM;
    if (nose > own.freeThere) {
      yieldTo(nearestAhead(main.cars, d + own.shift, 0, own.freeHere), -own.shift, toGo);
      for (const join of main.joins) if (join !== own && join.at > d + own.shift) yieldTo(nearestAhead(join.lane.cars, d + own.shift, join.shift, join.freeThere), join.shift - own.shift, toGo);
    }
  }
  for (const join of lane.joins) if (join.at > d && nose > join.freeHere) yieldTo(nearestAhead(join.lane.cars, d, join.shift, join.freeThere), join.shift, join.at - d - join.besideM);
  // Two lanes drawn on one road are one lane to their cars.
  for (const { lane: other, starts, ends, shift } of lane.beside) {
    if (d > ends || nose + ZIP_S * v < starts) continue;
    // the other's cars count from as far before the road they share as this one looks: one coming on faster than
    // another (each driver's own speed, KEEN_SPREAD) is seen before the two are side by side
    const next = nearestAhead(other.cars, d, shift, starts - shift - ZIP_S * v);
    if (next && rear(next) + shift < ends) yieldTo(next, shift, starts - nose);
  }
  // Where lanes part, a car sees the ones that took another way until they are out of its own.
  const { trunk, at } = lane.from && d < lane.from.besideM ? { trunk: lane.from.lane, at: lane.from.at } : { trunk: lane, at: 0 };
  const here = d + at;
  for (const way of trunk.exits) {
    if (way.lane === lane || way.at > here + LOOK_M || way.at + way.besideM < here) continue;
    const last = nearestAhead(way.lane.cars, here, way.at, -Infinity);
    if (last && (way === exit || rear(last) < way.besideM)) yieldTo(last, way.at - at, 0);
  }
  if (trunk !== lane) {
    const passed = nearestAhead(trunk.cars, here, 0, -Infinity);
    if (passed && rear(passed) < at + lane.from.besideM) yieldTo(passed, -at, 0);
  }
  return a;
}

/** How hard the car `k` of its lane speeds up now. */
function drive(car, k, timeS) {
  const { lane, d, v, exit } = car;
  let wish = speedAt(lane, d) * car.keen;
  if (exit) wish = Math.min(wish, Math.sqrt(exit.lane.mps[0] ** 2 + 2 * 1.5 * Math.max(exit.at - d, 0)));
  const ahead = lane.cars[k + 1];
  let a = following(v, wish, ahead ? rear(ahead) - front(car) : Infinity, ahead?.v ?? v);
  if (lane.into || lane.from || lane.joins.length || lane.exits.length || lane.beside.length) a = Math.min(a, besideOthers(car, wish));
  const stop = lane.stops[car.stop];
  if (stop && !(exit && exit.at < stop.at)) {
    const left = stop.at - front(car);
    if (left < LOOK_M && !mayCross(car, stop, left, k, timeS)) a = Math.min(a, halting(v, wish, left - LINE_GAP_M));
    car.waits = v < 0.3 && left < LINE_GAP_M + 2 ? car.waits + STEP_S : 0;
  }
  // Where the end of the road is in view its cars wait there, each before its last second, where it would begin to
  // fade (shownOf). Stopped 1 m short of the end, a car stood there drawn in part, a speckled ghost. One already
  // in its last second goes on and leaves, as it cannot come back whole.
  const leftM = lane.lengthM - car.d;
  if (lane.endSeen && !exit && leftM >= Math.max(v, SLOWEST_OUT_MPS)) {
    a = Math.min(a, halting(v, wish, Math.min(lane.lengthM - front(car) - LINE_GAP_M, leftM - SLOWEST_OUT_MPS - OUT_SPARE_M)));
  }
  return Math.max(a, -HARDEST);
}

/** Move a car by one step, and count it into and out of the crossings it goes over. */
function move(car) {
  const v = Math.max(0, car.v + car.a * STEP_S);
  const went = ((car.v + v) / 2) * STEP_S;
  car.v = v;
  car.d += went;
  car.went = went;
  car.rolledM += went;
  car.ageS += STEP_S;
  if (car.box && (car.boxM -= went) <= 0) car.box = null;
  const stop = car.lane.stops[car.stop];
  if (!stop || front(car) < stop.at) return;
  car.box = stop;
  car.boxM = stop.to - rear(car);
  car.stop += 1;
  car.goes = null;
  car.waits = 0;
}

/** Hand the cars that have come to the end of a lane, or to their way out of it, to the next one. */
function handOver(lane) {
  const { cars } = lane;
  for (let k = cars.length - 1; k >= 0; k--) {
    const car = cars[k];
    let out = car.exit && car.d >= car.exit.at ? car.exit : null;
    if (out?.change && !roomFor(car, out)) {
      car.exit = exitAfter(car, lane, out.at);
      out = null;
    }
    if (!out && car.d < lane.lengthM) continue;
    cars.splice(k, 1);
    const next = out ? { lane: out.lane, at: 0 } : lane.into;
    if (!next?.lane.awake) continue;
    const leftAt = out ? out.at : lane.lengthM;
    const over = car.d - leftAt;
    car.past = lane;
    car.pastAt = leftAt;
    settleOn(car, next.lane, next.at + over);
    car.cameAt = next.at;
    slotIn(next.lane.cars, car);
  }
}

/** The seconds until a lane's next car, by how busy the hour is. */
const gapAfter = (lane, busy) => LEAST_S - (lane.gapS / busy) * Math.log(1 - lane.random());

/** Let the next car onto a lane whose cars come from out of sight. */
function letIn(lane, timeS, busy) {
  if (lane.from?.lane.awake || lane.startSeen || timeS < lane.nextS) return;
  lane.coming ??= dressed(lane.random, lane.weight);
  const half = SHAPES[lane.coming.shape].lengthM / 2;
  const first = lane.cars[0];
  const gap = first ? rear(first) - half : Infinity;
  const v = Math.min(lane.mps[0], first ? first.v + 2 : Infinity);
  if (gap < DRIVER.standM + v * LEAST_S) return;
  lane.cars.unshift(carOn(lane, 0, lane.coming, v));
  lane.coming = null;
  lane.nextS = timeS + (2 * half) / v + gapAfter(lane, busy);
}

/** Clear a lane that is out of reach. */
function sleep(lane) {
  lane.awake = false;
  lane.cars.length = 0;
}

/** Whether a car `half` long each way may be put at `d` before the run: not on a crossing, nor where another lane's cars might be. */
function freeAt(lane, d, half) {
  const { stops, from, into, beside } = lane;
  if (stops.some((stop) => d + half > stop.at - 2 && d - half < stop.to)) return false;
  if (from && d - half < from.besideM) return false;
  if (into && d + half > lane.lengthM - into.besideM) return false;
  return !beside.some(({ starts, ends }) => d + half > starts && d - half < ends);
}

/**
 * Note which lanes start or stop in view. Some roads do: at an underpass, a tunnel, or the edge of what is drawn.
 * No car comes onto such a lane while its start is in view, and the ones on their way off it queue at its end
 * until the train has gone by, as if for a red light, so that none appears or vanishes in front of the camera.
 */
function markOpenEnds(lanes, seen) {
  for (const lane of lanes) {
    if (!lane.awake) continue;
    lane.startSeen = !lane.from && seen(pointOn(lane, 0, openEnd));
    lane.endSeen = !lane.into && seen(pointOn(lane, lane.lengthM, openEnd));
  }
}

/** Fill a lane that has come within reach with cars already on their way. */
function wake(lane, timeS, busy) {
  lane.awake = true;
  lane.nextS = timeS;
  for (let d = lane.lengthM; ; ) {
    const look = dressed(lane.random, lane.weight);
    const half = SHAPES[look.shape].lengthM / 2;
    const v = speedAt(lane, Math.max(d, 0));
    d -= half + gapAfter(lane, busy) * v;
    if (d < half) return;
    if (freeAt(lane, d, half)) {
      const car = carOn(lane, d, look, v * 0.8);
      car.ageS = 10; // it did not just appear
      lane.cars.unshift(car);
    }
    d -= half;
  }
}

/**
 * The traffic on a set of lanes.
 * @param {object[]} raws the lanes and @param {object[]} crossings where they cross, from road_traffic.json
 * @param {(timeS: number) => number} busyAt how busy the roads are at a time of day, 0 to 1
 */
export function createFlow(raws, crossings, busyAt = () => 1) {
  const { lanes, places } = connected(raws, crossings);
  let step = null; // which step of the clock the cars are at
  let settling = false; // still driving the first SETTLE_S, a few steps a call (advance mostSteps)

  function advanceOne() {
    const timeS = step * STEP_S;
    const busy = busyAt(timeS);
    for (const place of places) place.inside.fill(0);
    for (const lane of lanes) for (const { box } of lane.cars) if (box) box.place.inside[box.turn] += 1;
    for (const lane of lanes) if (lane.awake) for (let k = 0; k < lane.cars.length; k++) lane.cars[k].a = drive(lane.cars[k], k, timeS);
    for (const lane of lanes) for (const car of lane.cars) move(car);
    for (const lane of lanes) if (lane.awake) handOver(lane);
    for (const lane of lanes) if (lane.awake) letIn(lane, timeS, busy);
    step += 1;
  }

  return {
    lanes,
    places,
    /** True until the cars have driven their first SETTLE_S: they run ahead of the clock's pace, so they are not to be shown. */
    get settling() {
      return settling;
    },
    /**
     * Drive every car near `eye` on to the time `timeS`. `seen` tells whether the camera can see a point.
     * Gives the share of a step the clock is past the last one, for shownD().
     * `mostSteps` caps the steps driven in this call: settling behind the loading screen, the rest come in the next.
     * `reachM`: lanes within it are driven, so it lies beyond the furthest a car is drawn, else a lane fills in view.
     */
    advance(timeS, eye, seen = () => false, mostSteps = Infinity, reachM = REACH_M) {
      const due = Math.floor(timeS / STEP_S);
      // A clock set back by less than JUMP_S just holds the cars; while settling they are behind by SETTLE_S on purpose.
      const afresh = step === null || Math.abs(due - step) > (JUMP_S + (settling ? SETTLE_S : 0)) / STEP_S;
      if (afresh) {
        lanes.forEach(sleep);
        step = due - SETTLE_S / STEP_S;
        settling = true;
      }
      for (const lane of lanes) {
        const off = lane.box.distanceToPoint(eye);
        if (!lane.awake && off < reachM) wake(lane, step * STEP_S, busyAt(timeS));
        else if (lane.awake && off > reachM * 1.15) sleep(lane);
      }
      if (step < due) markOpenEnds(lanes, settling ? () => false : seen);
      for (let n = 0; step < due && n < mostSteps; n++) advanceOne();
      if (step >= due) settling = false;
      return Math.min(Math.max(timeS / STEP_S - step, 0), 1);
    },
  };
}

/** How much of a moving car shows, 0 to 1: it comes on over a second where its road begins, and goes over the last second of one that just ends. */
export function shownOf({ ageS, d, v, exit, lane }) {
  const leftS = lane.into || exit ? 1 : (lane.lengthM - d) / Math.max(v, SLOWEST_OUT_MPS);
  return Math.max(0, Math.min(1, ageS, leftS));
}

/** How far along its lane to show a car, `share` of the way from its last step but one to its last, so it glides between steps. */
export const shownD = (car, share) => car.d - car.went * (1 - share);

const back = new Vector3();
const ahead = new Vector3();
const roof = new Vector3();

/**
 * Stand one part of a vehicle (partsOf in trafficPlacement.js) on the road with the vehicle's middle at `d`. Both
 * ends of the part follow the road, so a semi bends at its hitch, and it leans to the side as the road does. Gives null where the road is too short to say which way it points.
 */
export function standOnWay(matrix, car, d, part) {
  pointOnWay(car, d + part.back, back);
  pointOnWay(car, d + part.front, ahead);
  if (ahead.distanceToSquared(back) < 0.01) return null;
  const held = (part.hold - part.back) / (part.front - part.back); // 0 at its back point, 1 at its front one
  const x = back.x + (ahead.x - back.x) * held;
  const y = back.y + (ahead.y - back.y) * held;
  const z = back.z + (ahead.z - back.z) * held;
  ahead.sub(back).normalize();
  // The roof tips away from the side that is higher. The left is (ahead.z, -ahead.x) east and south.
  const lean = onWay(leanOn, car, d + (part.back + part.front) / 2) / Math.max(Math.sqrt(ahead.x * ahead.x + ahead.z * ahead.z), 1e-6);
  roof.set(-ahead.z * lean, 1, ahead.x * lean);
  return stand(matrix, back.set(x, y, z).addScaledVector(ahead, -part.hold), ahead, roof);
}
