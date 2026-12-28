/**
 * How a walker on the platform keeps clear of the others: optimal reciprocal collision avoidance (ORCA).
 * Each walker looks HORIZON_S ahead and picks the velocity nearest the one it wants that keeps it from touching
 * anyone in that time, given how the others are moving. Each takes a share of the turn: half when two walkers meet,
 * all of it round someone standing or on a stair, and all of it round a rider getting off, who has right of way and
 * goes straight on past those walking till one is close. Held up, a walker squeezes closer; held up face to face with no way round, it
 * goes on slowly. Someone standing dead ahead only slows a walker down; held up behind a rider waiting there, it asks
 * them to step aside (people.js).
 *
 * Ported from the agent half of RVO2 (Agent.cc: computeNewVelocity and linearProgram1 to 3), Copyright 2008
 * University of North Carolina at Chapel Hill, Apache License 2.0: https://github.com/snape/RVO2. Walls and columns
 * stay with the floor map (peopleFloor.js), so the obstacle half is left out. Rewritten to work on preallocated
 * typed arrays: nothing is allocated per walker or per frame.
 *
 * Velocities are in metres a second along the platform (s) and across it (l).
 */

export const KEEP_M = 0.4; // how far apart two walkers' middles keep, inside steer()'s 0.55 m
// held up, a walker squeezes past: this close to those walking, and closer still to those standing, who step
// aside; through a gap of 0.59 m between two waiting at El Cerrito del Norte. peopleDoors.test.js counts 0.25 m as touching.
export const SQUEEZE_M = 0.3;
export const SQUEEZE_STANDING_M = 0.28;
export const HORIZON_S = 1.2; // how far ahead a walker looks
// held to under this share of their pace by those they keep clear of, a walker stands and waits this long before it
// tries again (people.js step()); waiting by the frame, they flickered between standing and walking
export const WAITS_PACE = 0.15;
export const WAIT_S = 0.5;
const DODGES_M = 1.5; // with a rider getting off this near they do not stand still: the slow step may be their way out of its path
export const RANGE_M = 3; // who is near enough to look at
export const MOST_NEAR = 10; // and at most this many of them, the nearest

const EPSILON = 1e-5;
const MOST_LINES = MOST_NEAR;
// a line is a point and a unit direction; the allowed velocities lie to its left
const lines = new Float64Array(MOST_LINES * 4);
const flat = new Float64Array(MOST_LINES * 4); // the lines of the fallback program, projected onto one line
const result = new Float64Array(2);
// those a walker looks at, nearest first: where they are, how they move, the share of the turn this walker takes
const nearS = new Float64Array(MOST_NEAR);
const nearL = new Float64Array(MOST_NEAR);
const nearVs = new Float64Array(MOST_NEAR);
const nearVl = new Float64Array(MOST_NEAR);
const share = new Float64Array(MOST_NEAR);
const gaps = new Float64Array(MOST_NEAR);
const keeps = new Float64Array(MOST_NEAR); // how far apart the walker and each of them keep
const before = new Float64Array(2);
// what the programs below aim for: the velocity wanted (0, 1) and the most speed (2). Numbers pass between functions
// through arrays like these, never as arguments: a number worked out and handed to a function V8 does not inline is
// boxed, a little garbage each time, for every walker in every frame.
const goal = new Float64Array(3);

function det(ax, ay, bx, by) {
  return ax * by - ay * bx;
}

/** Best velocity on line `no`, within the speed circle and left of lines 0..no-1. False if there is none. */
function program1(set, no, direction) {
  const optX = goal[0];
  const optY = goal[1];
  const radius = goal[2];
  const px = set[no * 4];
  const py = set[no * 4 + 1];
  const dx = set[no * 4 + 2];
  const dy = set[no * 4 + 3];
  const dot = px * dx + py * dy;
  const disc = dot * dot + radius * radius - (px * px + py * py);
  if (disc < 0) return false; // the speed circle lies wholly on the wrong side of this line
  const root = Math.sqrt(disc);
  let tLeft = -dot - root;
  let tRight = -dot + root;
  for (let i = 0; i < no; i++) {
    const ix = set[i * 4];
    const iy = set[i * 4 + 1];
    const idx = set[i * 4 + 2];
    const idy = set[i * 4 + 3];
    const denominator = det(dx, dy, idx, idy);
    const numerator = det(idx, idy, px - ix, py - iy);
    if (Math.abs(denominator) <= EPSILON) {
      if (numerator < 0) return false; // parallel, and line i leaves nothing of this one
      continue;
    }
    const t = numerator / denominator;
    if (denominator >= 0) tRight = Math.min(tRight, t);
    else tLeft = Math.max(tLeft, t);
    if (tLeft > tRight) return false;
  }
  let t;
  if (direction) t = optX * dx + optY * dy > 0 ? tRight : tLeft;
  else t = Math.min(tRight, Math.max(tLeft, dx * (optX - px) + dy * (optY - py)));
  result[0] = px + t * dx;
  result[1] = py + t * dy;
  return true;
}

/** Velocity nearest (optX, optY) within the speed circle and left of all `count` lines; returns the line it fails on, or count. */
function program2(set, count, direction) {
  const optX = goal[0];
  const optY = goal[1];
  const radius = goal[2];
  const speed = Math.sqrt(optX * optX + optY * optY);
  if (direction) {
    result[0] = optX * radius;
    result[1] = optY * radius;
  } else if (speed > radius) {
    result[0] = (optX / speed) * radius;
    result[1] = (optY / speed) * radius;
  } else {
    result[0] = optX;
    result[1] = optY;
  }
  for (let i = 0; i < count; i++) {
    if (det(set[i * 4 + 2], set[i * 4 + 3], set[i * 4] - result[0], set[i * 4 + 1] - result[1]) <= 0) continue;
    before[0] = result[0];
    before[1] = result[1];
    if (!program1(set, i, direction)) {
      result[0] = before[0];
      result[1] = before[1];
      return i;
    }
  }
  return count;
}

/** With no velocity that keeps clear of everyone, the one that breaks the lines least, from line `from` on. */
function program3(count, from) {
  let distance = 0;
  for (let i = from; i < count; i++) {
    const px = lines[i * 4];
    const py = lines[i * 4 + 1];
    const dx = lines[i * 4 + 2];
    const dy = lines[i * 4 + 3];
    if (det(dx, dy, px - result[0], py - result[1]) <= distance) continue;
    let n = 0;
    for (let j = 0; j < i; j++) {
      const jx = lines[j * 4];
      const jy = lines[j * 4 + 1];
      const jdx = lines[j * 4 + 2];
      const jdy = lines[j * 4 + 3];
      const determinant = det(dx, dy, jdx, jdy);
      let qx;
      let qy;
      if (Math.abs(determinant) <= EPSILON) {
        if (dx * jdx + dy * jdy > 0) continue; // parallel and the same way
        qx = 0.5 * (px + jx);
        qy = 0.5 * (py + jy);
      } else {
        const t = det(jdx, jdy, px - jx, py - jy) / determinant;
        qx = px + t * dx;
        qy = py + t * dy;
      }
      const ex = jdx - dx;
      const ey = jdy - dy;
      const len = Math.sqrt(ex * ex + ey * ey) || 1;
      flat[n * 4] = qx;
      flat[n * 4 + 1] = qy;
      flat[n * 4 + 2] = ex / len;
      flat[n * 4 + 3] = ey / len;
      n++;
    }
    before[0] = result[0];
    before[1] = result[1];
    // already feasible by construction; a failure here is rounding, and the last result stands
    goal[0] = -dy;
    goal[1] = dx;
    if (program2(flat, n, true) < n) {
      result[0] = before[0];
      result[1] = before[1];
    }
    distance = det(dx, dy, px - result[0], py - result[1]);
  }
}

/**
 * The velocity a walker takes to keep clear of the first `count` in the near lists, aiming for goal; into result.
 * @param {{s: number, l: number, vs: number, vl: number}} person the walker
 * @param {boolean} going whether its last velocity is still fresh, else it counts as standing
 * @param {number} count how many of the near lists to use, at most MOST_NEAR
 * @param {number} dt seconds this frame
 */
function avoid(person, going, count, dt) {
  const s = person.s;
  const l = person.l;
  const vs = going ? person.vs : 0;
  const vl = going ? person.vl : 0;
  const n = Math.min(count, MOST_LINES);
  const inv = 1 / HORIZON_S;
  for (let i = 0; i < n; i++) {
    const both = keeps[i];
    const bothSq = both * both;
    const rx = nearS[i] - s;
    const ry = nearL[i] - l;
    const vx = vs - nearVs[i];
    const vy = vl - nearVl[i];
    const distSq = rx * rx + ry * ry;
    let dx;
    let dy;
    let ux;
    let uy;
    if (distSq > bothSq) {
      const wx = vx - inv * rx;
      const wy = vy - inv * ry;
      const wSq = wx * wx + wy * wy;
      const dot = wx * rx + wy * ry;
      if (dot < 0 && dot * dot > bothSq * wSq) {
        // nearest way out is round the end of the cone
        const w = Math.sqrt(wSq);
        dx = wy / w;
        dy = -wx / w;
        ux = (both * inv - w) * (wx / w);
        uy = (both * inv - w) * (wy / w);
      } else {
        // nearest way out is past one side of the cone
        const leg = Math.sqrt(distSq - bothSq);
        if (det(rx, ry, wx, wy) > 0) {
          dx = (rx * leg - ry * both) / distSq;
          dy = (rx * both + ry * leg) / distSq;
        } else {
          dx = -(rx * leg + ry * both) / distSq;
          dy = -(-rx * both + ry * leg) / distSq;
        }
        const along = vx * dx + vy * dy;
        ux = along * dx - vx;
        uy = along * dy - vy;
      }
    } else {
      // already touching: get apart within this frame
      const invStep = 1 / Math.max(dt, 1e-3);
      const wx = vx - invStep * rx;
      const wy = vy - invStep * ry;
      const w = Math.sqrt(wx * wx + wy * wy) || 1;
      dx = wy / w;
      dy = -wx / w;
      ux = (both * invStep - w) * (wx / w);
      uy = (both * invStep - w) * (wy / w);
    }
    lines[i * 4] = vs + share[i] * ux;
    lines[i * 4 + 1] = vl + share[i] * uy;
    lines[i * 4 + 2] = dx;
    lines[i * 4 + 3] = dy;
  }
  const fail = program2(lines, n, false);
  if (fail < n) program3(n, fail);
}

const ON_FLOOR_M = 0.05; // as in people.js: within this of the floor someone is on the platform, not on a stair
const STAIR_SEEN_M = 1.2; // someone this low on a stair is about to step off it: the walkers below see them coming
const MOVED_S = 0.15; // a velocity older than this is from someone who has since stopped
const STILL_MPS = 0.05; // slower than this, someone counts as standing
const HELD_S = 1; // held to under a third of the pace they want this long, a walker squeezes past
const HELD_PACE = 1 / 3;
const SQUEEZE_S = 2; // and keeps squeezing this long, or the full gap pushes them straight back out
// held up face to face with no way round, two walkers each see the other standing and both wait for good: one held
// up again this soon after squeezing goes on for PUSH_S, leaving out the walkers it has right of way over or no less
// than: they steer too, see it coming and make way. Those standing still (waiting, in a queue) never steer, so it
// still keeps clear of them. Before ORCA everyone went on through everyone this way.
const AGAIN_S = 1;
const PUSH_S = 1;
const PUSH_MPS = 0.4; // slowly, so those it leaves out have time to get clear
const GIVES_WAY_M = 0.6;
const GIVES_LITTLE = 0.25;
const velocity = new Float64Array(2);

// The fields keepClear and moved keep on each person. Made with them already holding fractions, a person has V8 keep
// each in place as a double; added later, or first set to whole numbers, each store boxes a new number, every frame.
// STEERING_SHAPE goes into a person when it is made; STEERING_START sets them for real each time it comes into use.
export const STEERING_SHAPE = { vs: 0.5, vl: 0.5, movedAt: -Infinity, wants: 0.5, held: 0.5, squeezeTill: -Infinity, pushTill: -Infinity, stepPace: 0.5, waitsTill: -Infinity, dodges: false };
export const STEERING_START = { vs: 0, vl: 0, movedAt: -Infinity, wants: 0, held: 0, squeezeTill: -Infinity, pushTill: -Infinity, stepPace: 0, waitsTill: -Infinity, dodges: false };

function isMoving(o, now) {
  return now - o.movedAt < MOVED_S && o.vs * o.vs + o.vl * o.vl > STILL_MPS * STILL_MPS;
}

/**
 * The velocity a walker on the platform floor takes, round the others there. Riders getting off have right of way:
 * everyone else takes the whole turn round them, and they go straight on past those walking till one is within
 * GIVES_WAY_M.
 * @param {object} person the walker: s, l, state, stepPace (metres a second it would go this frame), and vs, vl,
 *   movedAt once it has moved
 * @param {object[]} people everyone at the station
 * @param {{s: number, l: number}} leg where it is walking to, straight on
 * @param {boolean} squeezing held up, it squeezes past: past those standing, and closer to those walking
 * @param {number} now run clock, seconds
 * @param {number} dt seconds
 * @returns {Float64Array} velocity: [0] along, [1] across; the same array each call
 */
export function keepClear(person, people, leg, squeezing, now, dt) {
  const off = person.state === 'alighting';
  const ds = leg.s - person.s;
  const dl = leg.l - person.l;
  const toGo = Math.sqrt(ds * ds + dl * dl) || 1;
  const pace = person.stepPace;
  person.wants = pace;
  // kept count of here as well as in people.js, which counts only on the floor map's own legs
  if (person.held > HELD_S) {
    if (now - person.squeezeTill < AGAIN_S) person.pushTill = now + PUSH_S;
    person.held = 0;
    person.squeezeTill = now + SQUEEZE_S;
  }
  const pushing = now < person.pushTill;
  squeezing ||= now < person.squeezeTill;
  const reach = RANGE_M * RANGE_M;
  let count = 0;
  person.dodges = false;
  for (const o of people) {
    if (o === person || Math.abs(o.h) >= STAIR_SEEN_M) continue;
    const gs = o.s - person.s;
    const gl = o.l - person.l;
    const gap = gs * gs + gl * gl;
    if (gap >= reach || (count === MOST_NEAR && gap >= gaps[count - 1])) continue;
    const moving = isMoving(o, now);
    const theirs = o.state === 'alighting';
    if (theirs && !off && gap < DODGES_M * DODGES_M) person.dodges = true;
    if (pushing && !(theirs && !off) && now - o.movedAt < MOVED_S) continue;
    // right of way: those walking make the whole turn round a rider getting off, who goes straight on past them till
    // one is within GIVES_WAY_M, when it takes a little of the turn too: not all can get clear by a wall or in a line
    if (off && !theirs && moving && gap > GIVES_WAY_M * GIVES_WAY_M) continue;
    let mine = 0.5; // half each between walkers
    if (!moving || (theirs && !off) || Math.abs(o.h) >= ON_FLOOR_M) mine = 1; // all of it round someone standing or on a stair
    else if (off && !theirs) mine = GIVES_LITTLE;
    // keep the nearest MOST_NEAR, nearest first
    let i = count < MOST_NEAR ? count++ : count - 1;
    while (i > 0 && gaps[i - 1] > gap) {
      nearS[i] = nearS[i - 1];
      nearL[i] = nearL[i - 1];
      nearVs[i] = nearVs[i - 1];
      nearVl[i] = nearVl[i - 1];
      gaps[i] = gaps[i - 1];
      share[i] = share[i - 1];
      keeps[i] = keeps[i - 1];
      i--;
    }
    nearS[i] = o.s;
    nearL[i] = o.l;
    nearVs[i] = moving ? o.vs : 0;
    nearVl[i] = moving ? o.vl : 0;
    gaps[i] = gap;
    share[i] = mine;
    keeps[i] = !squeezing ? KEEP_M : moving ? SQUEEZE_M : SQUEEZE_STANDING_M;
  }
  goal[0] = (ds / toGo) * pace;
  goal[1] = (dl / toGo) * pace;
  goal[2] = pushing ? Math.min(pace, PUSH_MPS) : pace;
  avoid(person, isMoving(person, now), count, dt);
  velocity[0] = result[0];
  velocity[1] = result[1];
  return velocity;
}

/**
 * Note how a walker moved this frame, for the others to look at, and whether it is held up.
 * @param {object} person the walker, where it is now
 * @param {{s: number, l: number} | null} was where it was before this frame's step, or null if it stood still
 */
export function moved(person, was, now, dt) {
  if (dt <= 0) return;
  person.vs = was ? (person.s - was.s) / dt : 0;
  person.vl = was ? (person.l - was.l) / dt : 0;
  person.movedAt = now;
  if (!(person.wants > 0)) return; // keepClear did not steer them this frame
  const slow = Math.sqrt(person.vs * person.vs + person.vl * person.vl) < person.wants * HELD_PACE;
  person.held = Math.max(0, person.held + (slow ? dt : -dt)); // a quicker step or two does not end it
  person.wants = 0; // set again by keepClear if it steers them next frame
}
