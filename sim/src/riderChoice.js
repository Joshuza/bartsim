// Who rides in a car and where (riders.js): on which seats, and when the seats are all taken, where the rest stand.
// No three.js or DOM here, so node tests it (test-models/riders.test.js).

// GUESS: cars of one train are not equally full; each car's load is the train's times a number between these
const CAR_SPREAD = [0.75, 1.25];

/**
 * Riders per car on a trip at a time of day: the average of the legs it rides, from assets/people/rider_load.json
 * (pipeline/rider_load.py: BART's own load per car on the Red line, spread over the legs by its ridership).
 * @param {{north: Record<string, number[]>, south: Record<string, number[]>}} load riders per car leaving each station, by hour
 * @param {string[]} stations the trip's stations in the order it calls at them
 * @param {'north'|'south'} way
 * @param {number} hours time of day in hours, 17.5 for 17:30
 */
export function tripLoad(load, stations, way, hours) {
  const hour = ((Math.floor(hours) % 24) + 24) % 24;
  const legs = stations.slice(0, -1).map((name) => load[way]?.[name]?.[hour]).filter((n) => n != null);
  return legs.length ? legs.reduce((sum, n) => sum + n, 0) / legs.length : 0;
}

/**
 * Riders per car in a train of `cars` cars, when BART counted `base` a car in its own trains of `bartCars`: the
 * same people board whatever the length, so a shorter train is fuller. Without BART's length, `base` as counted.
 */
export const perCarLoad = (base, bartCars, cars) => (bartCars ? (base * bartCars) / cars : base);

/** How much fuller or emptier than the train's average one car is, drawn once for the car. */
export const carSpread = (random) => CAR_SPREAD[0] + (CAR_SPREAD[1] - CAR_SPREAD[0]) * random();

/** How many ride in one car of a train whose cars carry `base` on average. */
export const carLoad = (base, random) => Math.round(base * carSpread(random));

/**
 * Riders per car on the stretch a train sets off along from `station` at a time of day, from
 * assets/people/rider_load.json: each hour's figure taken as that hour's middle and blended toward the next.
 * @param {{north: Record<string, number[]>, south: Record<string, number[]>}} load
 * @param {string} station
 * @param {'north'|'south'} way
 * @param {number} hours time of day in hours, 17.5 for 17:30
 */
export function legLoad(load, station, way, hours) {
  const hourly = load[way]?.[station];
  if (!hourly) return 0;
  const from = hours - 0.5;
  const h = Math.floor(from);
  const part = from - h;
  const at = (k) => hourly[((k % 24) + 24) % 24] ?? 0;
  return at(h) * (1 - part) + at(h + 1) * part;
}

/**
 * Which stretch's riders the cars carry as the run goes. Arriving at a station they keep the stretch behind;
 * while the doors are open, the fewer of that and the stretch ahead (riders step off before others step on); once the
 * doors shut, or if the train moves on without opening them, the stretch ahead. Changes `state` in place (it runs
 * every frame) and returns it; pass null at first.
 * @param {{at: number, before: number, next: number, base: number, opened: boolean} | null} state
 * @param {{at: number, doors: string, moving: boolean}} now at: the station the train stands at or last left
 * @param {(at: number) => number} ahead riders per car on the stretch from station `at`
 */
export function legState(state, now, ahead) {
  if (!state) {
    const base = ahead(now.at);
    return { at: now.at, before: base, next: base, base, opened: false };
  }
  if (now.at !== state.at) Object.assign(state, { at: now.at, before: state.base, next: ahead(now.at), opened: false });
  if (now.doors !== 'closed') {
    state.opened = true;
    state.base = Math.min(state.before, state.next);
  } else if (state.opened || now.moving) state.base = state.next;
  return state;
}

// A car's riders change one at a time, each only once no picture has had them in sight for this long: whoever steps on
// or off at a station is there or gone by the time anyone looks, and in sight the car keeps who it has. Before,
// all who boarded came on at once as the doors shut, in front of the passenger's seat.
export const OUT_OF_SIGHT_S = 0.25;
const LONGEST_STEP_S = 0.1; // of a hitch, only this much counts toward OUT_OF_SIGHT_S (sightClock)

/**
 * The clock that out of sight is timed by: it runs as the frames come, but a hitch moves it on by LONGEST_STEP_S at most.
 * After a hitch the first picture drawn is often a window's or a mirror's (saloonGlass.js), which does not have a rider in
 * sight whom the player does: timed by the wall clock they were gone from it for longer than OUT_OF_SIGHT_S, and changed
 * before the player's own picture came (one just taken on lost their full body, and half of them showed).
 * @returns {(nowS: number) => number} called with the wall clock in seconds, each picture
 */
export function sightClock() {
  let clock = 0;
  let last = null;
  return (nowS) => {
    clock += last === null ? 0 : Math.min(Math.max(nowS - last, 0), LONGEST_STEP_S);
    last = nowS;
    return clock;
  };
}
const AT_ONCE = 24; // riders of a car looked at for each picture, from where its count stands

/**
 * How many of a car's riders show: the count moves toward `want`, in the order the car fills, past each rider only once
 * no picture drawn has had them in sight for OUT_OF_SIGHT_S. The first time a car is filled, it is filled at once.
 * @param {{shown?: number, want?: number, since?: Map<number, number>}} car kept from frame to frame: since, by rider,
 *   when they were last in sight or first looked at
 * @param {number} want how many the stretch asks for (legState)
 * @param {number} nowS the time, in seconds
 * @param {(i: number) => boolean} inSight whether rider i is in the picture being drawn
 * @returns {number}
 */
export function showOutOfSight(car, want, nowS, inSight) {
  if (car.shown === undefined) Object.assign(car, { shown: want, want, since: new Map() });
  if (want !== car.want) {
    car.want = want;
    car.since.clear();
  }
  const step = Math.sign(want - car.shown);
  const pending = Math.min(AT_ONCE, Math.abs(want - car.shown));
  const first = step > 0 ? car.shown : car.shown - 1; // the next to come on, or the last to step off
  for (let k = 0; k < pending; k++) {
    const i = first + step * k;
    if (!car.since.has(i) || inSight(i)) car.since.set(i, nowS);
  }
  let moved = 0;
  while (moved < pending && nowS - car.since.get(first + step * moved) >= OUT_OF_SIGHT_S) moved++;
  car.shown += step * moved;
  return car.shown;
}

// A boarder whom the picture has in sight at the end of their walk is not let go there, in front of whoever looks: they
// stay in the car as one of its riders, standing where they stopped once nobody else stands there (people.js settle,
// riders.js takeOn). Let go, they vanished in front of the passenger's seat.
export const STAND_CLEAR_M = 0.55; // two people standing keep this far apart, middle to middle, in plan
export const ONWARD_M = 2.5; // a boarder walks on along the car at most this far to a place where nobody stands

/**
 * Whether a point of a car's floor (x, z in its frame) is clear of every rider it shows, in plan.
 * @param {{riders: {at: {elements: number[]}}[], shown: number}} car
 */
export function clearIn(car, x, z) {
  for (let r = 0; r < car.shown; r++) {
    const e = car.riders[r].at.elements;
    if (Math.hypot(e[12] - x, e[14] - z) < STAND_CLEAR_M) return false;
  }
  return true;
}

export const PASS_M = 0.4; // one walking along a car passes the riders it shows no nearer than this, middle to middle, in plan

/**
 * Whether a walk in a straight line over the car's floor, from (x0, z0) to (x1, z1), keeps PASS_M from every rider it
 * shows and from `others` standing there ({ x, z } on its floor), or from one already nearer, gets no nearer to them:
 * boarders walked straight through those standing.
 */
export function wayClearIn(car, x0, z0, x1, z1, others = []) {
  const [dx, dz] = [x1 - x0, z1 - z0];
  const long = dx * dx + dz * dz;
  const passes = (x, z) => {
    const k = long ? Math.max(0, Math.min(1, ((x - x0) * dx + (z - z0) * dz) / long)) : 0;
    return Math.hypot(x - x0 - k * dx, z - z0 - k * dz) >= Math.min(PASS_M, Math.hypot(x - x0, z - z0) - 1e-6);
  };
  for (let r = 0; r < car.shown; r++) if (!passes(car.riders[r].at.elements[12], car.riders[r].at.elements[14])) return false;
  return others.every((o) => passes(o.x, o.z));
}

/**
 * The nearest of the car's standing places that it does not show, within ONWARD_M of (x, z), clear of those it does and
 * fine by `fits` (x, z): its index among the car's riders, or -1.
 * @param {{riders: {at: {elements: number[]}, kind: string}[], shown: number}} car
 */
export function onwardPlace(car, x, z, fits = () => true) {
  let best = -1;
  let far = ONWARD_M;
  for (let r = car.shown; r < car.riders.length; r++) {
    const { at, kind } = car.riders[r];
    if (kind === 'sitting') continue;
    const e = at.elements;
    const d = Math.hypot(e[12] - x, e[14] - z);
    if (d < far && clearIn(car, e[12], e[14]) && fits(e[12], e[14])) [best, far] = [r, d];
  }
  return best;
}

const AISLE_STEP_M = 0.25;
/**
 * In a full car, where nobody stands along the aisle from (x, z), within ONWARD_M and inside [lo, hi] along the car: those
 * boarding through one door all end their walk at the same point of the aisle, so the second finds the first there.
 * @returns {number | null} z there, or null
 */
export function aisleSpot(car, x, z, fits = () => true, [lo, hi] = [-Infinity, Infinity]) {
  for (let d = AISLE_STEP_M; d <= ONWARD_M; d += AISLE_STEP_M) {
    for (const along of [z - d, z + d]) if (along > lo && along < hi && clearIn(car, x, along) && fits(x, along)) return along;
  }
  return null;
}

/** How far the nearest rider a car shows stands from (x, z) of its floor, in plan; Infinity with none. */
function roomAt(car, x, z) {
  let room = Infinity;
  for (let r = 0; r < car.shown; r++) {
    const e = car.riders[r].at.elements;
    room = Math.min(room, Math.hypot(e[12] - x, e[14] - z));
  }
  return room;
}

/**
 * In a car with nowhere clear along the aisle within ONWARD_M of (x, z) (aisleSpot gave null): the spot there furthest
 * from every rider it shows, the nearer of two as roomy, inside [lo, hi] and fine by `fits`. A boarder in sight
 * stands there, close as a packed car's riders stand, and is not let go in front of the picture.
 * @returns {number | null} z there, or null if `fits` allows none
 */
export function roomiestSpot(car, x, z, fits = () => true, [lo, hi] = [-Infinity, Infinity]) {
  let best = null;
  let most = -1;
  for (let d = 0; d <= ONWARD_M + 1e-9; d += AISLE_STEP_M) {
    for (const along of d ? [z - d, z + d] : [z]) {
      if (along <= lo || along >= hi || !fits(x, along)) continue;
      const room = roomAt(car, x, along);
      if (room > most + 1e-9) [best, most] = [along, room];
    }
  }
  return best;
}

const REACH_STEPS = 20;
/**
 * How far along a straight walk over the car's floor, from (x0, z0) toward (x1, z1), one gets before it would take them
 * nearer a rider, or one of `others`, than wayClearIn allows: a share of the way, 1 for all of it, to a twentieth.
 */
export function reachIn(car, x0, z0, x1, z1, others = []) {
  let k = REACH_STEPS;
  while (k > 0 && !wayClearIn(car, x0, z0, x0 + ((x1 - x0) * k) / REACH_STEPS, z0 + ((z1 - z0) * k) / REACH_STEPS, others)) k--;
  return k / REACH_STEPS;
}

const AISLE_HALF_STEP_M = 0.125; // a roomiest spot nearer than this is where they stand already
/**
 * Where a boarder who stopped at (x, z) of a car's floor stands as one of its riders (riders.js standingFor): 'here'
 * where nobody stands; else a place to walk on to first, the car's own (its index among the riders) or a spot along the
 * aisle, which they reach without walking through anyone; else crowded: the roomiest spot within reach, close as
 * a packed car's riders stand, or where they are.
 * @param {(x: number, z: number) => boolean} fits clear of the eye and of those about to stand
 * @param {(x: number, z: number) => boolean} away clear of the eye only
 * @returns {{to: 'here' | {place: number} | {z: number}, crowded?: true}}
 */
export function standingPlace(car, x, z, fits, away) {
  if (clearIn(car, x, z) && fits(x, z)) return { to: 'here' };
  const reached = (ok) => (x1, z1) => ok(x1, z1) && wayClearIn(car, x, z, x1, z1);
  const place = onwardPlace(car, x, z, reached(fits));
  if (place >= 0) return { to: { place } };
  const along = aisleSpot(car, x, z, reached(fits), car.zRange);
  if (along !== null) return { to: { z: along } };
  const roomy = roomiestSpot(car, x, z, reached(fits), car.zRange) ?? roomiestSpot(car, x, z, reached(away), car.zRange);
  if (roomy === null || Math.abs(roomy - z) < AISLE_HALF_STEP_M) return { to: 'here', crowded: true };
  return { to: { z: roomy }, crowded: true };
}

/**
 * Of the riders who could get off (indices into car.riders, nearest the door first), the one whose look nobody else
 * shown in the car has nearer: one walked off past a seated copy of herself, same top. A full car seats every
 * look a few times, so a copy is somewhere; this keeps it furthest off, and off the platform at the door too. -1 for none.
 * @param {{riders: {at: {elements: number[]}}[], shown: number}} car
 * @param {number[]} candidates
 * @param {(rider: object) => string} lookOf their look, the same sitting or standing
 * @param {(look: string) => number} [outside] how far from the door the nearest of that look stands outside the car
 */
export function leastTwinned(car, candidates, lookOf, outside = () => Infinity) {
  const apart = (a, b) => Math.hypot(a.at.elements[12] - b.at.elements[12], a.at.elements[14] - b.at.elements[14]);
  const copyOff = (r) => {
    const look = lookOf(car.riders[r]);
    let near = outside(look);
    for (let j = 0; j < car.shown; j++) if (j !== r && lookOf(car.riders[j]) === look) near = Math.min(near, apart(car.riders[r], car.riders[j]));
    return near;
  };
  let [best, far] = [-1, -1];
  for (const r of candidates) {
    const off = copyOff(r);
    if (off > far) [best, far] = [r, off];
  }
  return best;
}

/**
 * Take one more rider into a car, shown from now on: like the others they step off again only out of sight
 * (showOutOfSight). The standing places it does not show yet where they now stand are theirs: nobody steps on into them.
 */
export function takeInto(car, rider) {
  const [x, z] = [rider.at.elements[12], rider.at.elements[14]];
  const theirs = (r, i) => i >= car.shown && r.kind !== 'sitting' && Math.hypot(r.at.elements[12] - x, r.at.elements[14] - z) < STAND_CLEAR_M;
  car.riders = car.riders.filter((r, i) => !theirs(r, i));
  car.riders.splice(car.shown, 0, rider);
  car.shown += 1;
  car.since.clear(); // the riders after them have each moved up one
}

// Behind a place by the wall (pipeline/rider_standing.py): the wall is this far at hip height, and from there up it leans in.
const WALL_BEHIND_M = 0.307, HIP_M = 1.01, LEAN = 0.205;
const OFF_WALL_M = 0.01;

/**
 * How far forward someone with their back to the car's wall has to stand for their back, or the backpack on it, not to go through.
 * @param {ArrayLike<number>} points x, height over the floor and z of every point of the body, facing z, feet at 0
 */
export function offTheWall(points) {
  let through = 0;
  for (let i = 0; i < points.length; i += 3) {
    const wall = WALL_BEHIND_M - OFF_WALL_M - LEAN * Math.max(0, points[i + 1] - HIP_M);
    through = Math.max(through, -points[i + 2] - wall);
  }
  return through;
}

/** The first n of a list of the numbers below `size`, in a random order. */
function draw(n, size, random) {
  const all = Array.from({ length: size }, (_, i) => i);
  for (let i = 0; i < n; i++) {
    const j = i + Math.floor(random() * (size - i));
    [all[i], all[j]] = [all[j], all[i]];
  }
  return all.slice(0, n);
}

/**
 * The seats come two by two and along the car, as seatsInPairs lists them. Nobody sits down beside a stranger while
 * another pair is empty.
 * @param {number} seats how many the car has
 * @param {number} share 0 to 1
 * @param {() => number} random
 * @returns {number[]} the seats taken, in the order the car fills; who sits there comes after (peoplePlacement.js looksApart)
 */
export function chooseSeats(seats, share, random) {
  // Known limit: with an odd count the last seat is never taken (the D car's lone sideways seat, which seatsInPairs puts
  // last); give it its own draw if a lone seat must fill
  const half = Math.floor(seats / 2);
  const pairs = draw(half, half, random);
  const side = pairs.map(() => Math.floor(random() * 2));
  return Array.from({ length: Math.min(Math.round(seats * share), 2 * half) }, (_, i) => {
    const k = i % pairs.length;
    return 2 * pairs[k] + (i < pairs.length ? side[k] : 1 - side[k]);
  });
}

const BESIDE_M = 0.6; // two seats facing the same way this near, centre to centre, are one pair (they are 0.42 to 0.48 apart)

/**
 * A car's seats ([x, y, z, yaw] each, flat, as the car model lists them) put in the pairs chooseSeats counts on: each
 * seat next to the one beside it, the pairs in their order along the car, and lone seats last. The D car lists a
 * lone sideways seat among the pairs, so every pair after it was split across two real pairs and their riders could
 * look the same.
 * @param {number[]} row
 * @returns {number[]}
 */
export function seatsInPairs(row) {
  const seats = Array.from({ length: row.length / 4 }, (_, i) => row.slice(4 * i, 4 * i + 4));
  const taken = new Set();
  const pairs = [];
  seats.forEach((a, i) => {
    if (taken.has(i)) return;
    const k = seats.findIndex((b, j) => j > i && !taken.has(j) && Math.abs(a[3] - b[3]) < 0.1 && Math.hypot(a[0] - b[0], a[2] - b[2]) < BESIDE_M);
    if (k < 0) return;
    taken.add(i).add(k);
    pairs.push([a, seats[k]]);
  });
  const along = ([a, b]) => a[2] + b[2]; // twice the pair's place along the car
  pairs.sort((p, q) => along(p) - along(q) || p[0][0] - q[0][0]); // and across it, for two pairs level with each other
  return [...pairs.flat(), ...seats.filter((_, i) => !taken.has(i))].flat();
}
