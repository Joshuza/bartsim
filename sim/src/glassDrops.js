// The drops of rain on one of the cab's panes: where each one is, how large, and how it moves. No three.js here, so
// node tests it (test/glassDrops.test.js); cabRain.js draws what this works out.
//
// A drop lands at a random place and stays, held by the edge of its own contact with the glass. More rain lands on it and it
// grows; when its weight or the air's push beats that hold it breaks loose and runs, taking up the drops in its way, leaving
// water behind, slowing and stopping as it thins. That is why rain on glass is uneven: bare tracks, fresh specks, a few fat drops.
//
// The push is worked out from the physics of drops on glass. Air tears a drop loose at a Weber number of about 8 (White and
// Schmucker, wind tunnel, APS DFD 2012, https://archive.aps.org/dfd/2012/m4/6): 11 m/s for a drop 4 mm wide, 16 m/s for 2 mm.
// So at a stand only fat drops run, and down; near 20 mph the drops hang; faster, they go up the pane and out to its sides,
// large ones first (Hooshanginejad and Lee, https://www.sciencenews.org/?p=3111691). How much rain lands, how a running drop
// wanders and how fast it goes are GUESSES by eye against film from cabs in rain.

const AIR_KG_M3 = 1.2;
const WATER_N_M = 0.072; // water's surface tension
const TEARS_LOOSE = 8; // the Weber number
const AIR_AT_GLASS = 0.7; // the air just off the pane, against the train's speed: the nose slows it
const SHELTER_M = 0.002; // air is slow close to the glass: drops lower than about this mostly hide in it, so specks stay put at any speed
const RUNS_DOWN_M = 0.0024; // a drop of this radius runs down upright glass under its own weight
const KEEPS_RUNNING = 0.55; // a drop on the move stops at this share of the push that set it off
const RUN_MPS = 0.036; // how fast a drop of 2 mm radius runs, for each times its hold the push is
const MOST_MPS = 1.4;
const LARGEST_M = 0.0055;
const SMALLEST_M = 0.0005;
const LANDS_PER_M2_S = 360; // at full rain, at a stand; more at speed, as the pane meets the rain
const MEETS_PER_MPS = 1 / 9; // against the drops' own fall
const TURN_EVERY_M = 0.011; // a running drop finds a new way about this often
const CELL_M = 0.01; // drops are looked up by squares of this size; nothing is drawn by them
const LONGEST_STEP_S = 0.04;
const DRIES_M_S = 0.00005; // the radius a drop loses in a second under cover

/**
 * What pushes a drop of this radius on the pane, in times the hold that keeps it in place: its weight, and the air.
 * @param {number} r metres
 * @param {number} speedMps the train's
 */
export function pushOn(r, speedMps) {
  const air = AIR_AT_GLASS * speedMps;
  const inTheAir = (2 * r) / (r + SHELTER_M); // 1 for the 4 mm drop of the wind tunnel
  return { weight: (r / RUNS_DOWN_M) ** 2, air: (inTheAir * AIR_KG_M3 * air * air * 2 * r) / WATER_N_M / TEARS_LOOSE };
}

/** How many drops land on a square metre in a second: a storm wets the glass more than twice as fast as a steady rain of half its strength. */
export const landsPerM2S = (rain, speedMps) => LANDS_PER_M2_S * rain * (0.44 + 0.56 * rain) * (1 + MEETS_PER_MPS * speedMps);

/** A landing drop's radius from a random number: most are specks, a few are fat. */
export const landingSize = (u) => Math.min(0.0036, 0.00055 + 0.0008 * (-Math.log(1 - 0.999 * u)) ** 1.4);

/**
 * @param {object} pane
 * @param {{u0: number, v0: number, u1: number, v1: number}} pane.box in metres, v up
 * @param {(u: number, v: number) => boolean} pane.has whether there is glass there
 * @param {(u: number, v: number) => number} [pane.keeps] the share of the landing drops that stay there, 0 to 1
 * @param {(u: number, v: number, out: number[]) => void} pane.airAlong writes which way the air goes over the pane there, a unit vector
 * @param {boolean} [pane.wraps] its two ends across meet: a drop that leaves at one comes in at the other
 * @param {number} [pane.beadEveryM] how far a running drop goes, about, before a bead breaks off behind it
 * @param {number} [pane.longestStepS] a longer step is taken in parts of this
 * @param {number} [pane.wastesM_S] the radius a drop loses in a second while it rains, at a stand, and more in the wind: no wiper clears this pane, and it would fill with specks
 * @param {number} most how many drops it holds
 * @param {() => number} random
 */
export function createDrops({ box, has, airAlong, keeps = () => 1, wraps = false, beadEveryM = 0.035, wastesM_S = 0, longestStepS = LONGEST_STEP_S }, most, random = Math.random) {
  const u = new Float32Array(most), v = new Float32Array(most), r = new Float32Array(most);
  const du = new Float32Array(most), dv = new Float32Array(most); // which way it last went
  const speed = new Float32Array(most);
  const long = new Float32Array(most); // how far it is drawn out along its way, 1 round
  const hold = new Float32Array(most); // how hard it is held, about 1: changes as it runs over cleaner and dirtier glass
  const veer = new Float32Array(most); // how far it bears to one side now
  const untilTurn = new Float32Array(most);
  const seed = new Float32Array(most);
  const runs = new Uint8Array(most);
  const next = new Int32Array(most); // the next drop in the same square
  const cols = Math.ceil((box.u1 - box.u0) / CELL_M) + 1, rows = Math.ceil((box.v1 - box.v0) / CELL_M) + 1;
  const first = new Int32Array(cols * rows).fill(-1);
  let count = 0;
  let owed = 0; // the part of a drop still to land
  const all = [u, v, r, du, dv, speed, long, hold, veer, untilTurn, seed, runs];
  const wind = [0, 1];

  const cellOf = (x, y) => Math.min(cols - 1, Math.max(0, Math.floor((x - box.u0) / CELL_M))) + cols * Math.min(rows - 1, Math.max(0, Math.floor((y - box.v0) / CELL_M)));
  function putIn(i) {
    const c = cellOf(u[i], v[i]);
    next[i] = first[c];
    first[c] = i;
  }
  function takeOut(i) {
    const c = cellOf(u[i], v[i]);
    if (first[c] === i) first[c] = next[i];
    else for (let k = first[c]; k >= 0; k = next[k]) if (next[k] === i) { next[k] = next[i]; break; }
  }
  function remove(i) {
    takeOut(i);
    const last = --count;
    if (i === last) return;
    takeOut(last);
    for (let n = 0; n < all.length; n++) all[n][i] = all[n][last];
    putIn(i);
  }
  /** The drop that this one touches, other than itself, or -1. */
  function touched(x, y, size, self) {
    const reach = size + LARGEST_M;
    const c0 = Math.max(0, Math.floor((x - reach - box.u0) / CELL_M)), c1 = Math.min(cols - 1, Math.floor((x + reach - box.u0) / CELL_M));
    const w0 = Math.max(0, Math.floor((y - reach - box.v0) / CELL_M)), w1 = Math.min(rows - 1, Math.floor((y + reach - box.v0) / CELL_M));
    for (let w = w0; w <= w1; w++) for (let c = c0; c <= c1; c++) {
      for (let k = first[c + cols * w]; k >= 0; k = next[k]) {
        if (k === self) continue;
        const near = (size + r[k]) * (self < 0 ? 0.7 : 0.88);
        if ((u[k] - x) ** 2 + (v[k] - y) ** 2 < near * near) return k;
      }
    }
    return -1;
  }
  const wide = box.u1 - box.u0, high = box.v1 - box.v0;
  const landAnywhere = () => {
    const x = box.u0 + random() * wide, y = box.v0 + random() * high;
    if (random() < keeps(x, y)) land(x, y, landingSize(random()));
  };
  const acrossAt = (x) => (wraps ? box.u0 + ((((x - box.u0) % wide) + wide) % wide) : x);
  const joined = (a, b) => Math.min(LARGEST_M, Math.cbrt(a ** 3 + b ** 3));

  function land(x, y, size) {
    if (!has(x, y)) return;
    const k = touched(x, y, size, -1);
    if (k >= 0) { // it joins the drop there, which shifts a little toward it
      const share = Math.min(0.5, (size / Math.max(r[k], size)) ** 3 * 0.5);
      takeOut(k);
      u[k] += (x - u[k]) * share;
      v[k] += (y - v[k]) * share;
      r[k] = joined(r[k], size);
      putIn(k);
      return;
    }
    if (count >= most) { // full: the rain washes some other speck away
      const other = Math.floor(random() * count);
      if (runs[other] || r[other] > size * 1.5) return;
      remove(other);
    }
    const i = count++;
    u[i] = x; v[i] = y; r[i] = size; speed[i] = 0; long[i] = 1; runs[i] = 0; veer[i] = 0; untilTurn[i] = 0;
    hold[i] = 0.75 + 2.6 * random() ** 2; // dirt and scratches hold some far harder than others
    airAlong(x, y, wind); // the way it is drawn out, if the air is strong enough to; no two quite alike
    const turned = (random() + random() - 1) * 0.6;
    du[i] = wind[0] - wind[1] * turned;
    dv[i] = wind[1] + wind[0] * turned;
    seed[i] = random();
    putIn(i);
  }

  /** One running drop's step: false when it is gone. */
  function run(i, dt, speedMps) {
    const { weight, air } = pushOn(r[i], speedMps);
    airAlong(u[i], v[i], wind);
    const pu = wind[0] * air, pv = wind[1] * air - weight;
    const push = Math.sqrt(pu * pu + pv * pv); // Math.hypot leaves garbage, for every drop, every frame
    if (push < hold[i] * (runs[i] ? KEEPS_RUNNING : 1)) {
      runs[i] = 0;
      speed[i] = 0;
      return true;
    }
    runs[i] = 1;
    const wanted = Math.min(MOST_MPS, RUN_MPS * (push / hold[i] - KEEPS_RUNNING * 0.8) * (r[i] / 0.002));
    speed[i] += (wanted - speed[i]) * Math.min(1, dt / 0.09);
    if ((untilTurn[i] -= speed[i] * dt) <= 0) { // over new glass: it bears another way, and is held more or less
      untilTurn[i] = TURN_EVERY_M * (0.4 + 1.4 * random());
      veer[i] = (random() - 0.5) * 1.5 / (1 + 0.5 * push);
      hold[i] = 0.75 + 2.6 * random() ** 2;
    }
    const cu = pu / push - (pv / push) * veer[i], cv = pv / push + (pu / push) * veer[i];
    const c = Math.sqrt(cu * cu + cv * cv);
    const ease = Math.min(1, dt / 0.07);
    du[i] += (cu / c - du[i]) * ease;
    dv[i] += (cv / c - dv[i]) * ease;
    const step = speed[i] * dt;
    takeOut(i);
    u[i] = acrossAt(u[i] + du[i] * step);
    v[i] += dv[i] * step;
    r[i] = Math.cbrt(Math.max(0, r[i] ** 3 - 0.0018 * r[i] * r[i] * step)); // the water it leaves behind
    putIn(i);
    return has(u[i], v[i]) && r[i] >= SMALLEST_M;
  }

  return {
    u, v, r, du, dv, speed, long, seed,
    get count() { return count; },
    land,
    /**
     * @param {number} dt seconds
     * @param {number} rain what lands now, 0 to 1
     * @param {number} speedMps the train's
     */
    step(dt, rain, speedMps) {
      const atOneMm = pushOn(0.001, speedMps);
      for (let rest = dt; rest > 1e-6; rest -= longestStepS) {
        const now = Math.min(rest, longestStepS);
        const wastes = (rain > 0 ? wastesM_S * (1 + speedMps / 12) : DRIES_M_S) * now;
        if (rain > 0) {
          owed += landsPerM2S(rain, speedMps) * wide * high * now; // those off the glass miss
          for (; owed >= 1; owed--) landAnywhere();
        }
        for (let i = count - 1; i >= 0; i--) {
          if (i >= count) continue; // the last ones were taken up by another
          if ((r[i] -= wastes) < SMALLEST_M) { remove(i); continue; }
          const push = r[i] * (atOneMm.air * 1e3 * ((r[i] * (0.001 + SHELTER_M)) / (0.001 * (r[i] + SHELTER_M))) + atOneMm.weight * 1e6 * r[i]);
          const drawnOut = 1 + Math.min(4.5, atOneMm.air * r[i] * 1800) * (0.4 + 1.2 * seed[i]) + Math.min(4, speed[i] * 28); // along the air, and more as it runs
          long[i] += (drawnOut - long[i]) * Math.min(1, now / 0.25);
          if (!runs[i] && push < hold[i]) continue; // held, whichever way the push goes
          if (!run(i, now, speedMps)) { remove(i); continue; }
          if (!runs[i]) continue;
          for (let k = touched(u[i], v[i], r[i], i), n = 0; k >= 0 && n < 6; k = touched(u[i], v[i], r[i], i), n++) {
            r[i] = joined(r[i], r[k]);
            const wasLast = i === count - 1;
            remove(k);
            if (wasLast) i = k; // it was moved into the place of the one it took up
          }
          if (random() < speed[i] * now / beadEveryM && r[i] > 0.0012) { // now and then a bead breaks off behind it
            const back = r[i] * 2.4;
            land(acrossAt(u[i] - du[i] * back + (random() - 0.5) * r[i]), v[i] - dv[i] * back, r[i] * (0.3 + 0.25 * random()));
          }
        }
      }
    },
    /** The rain of this many seconds at once, for a pane first seen when it is already wet. */
    soak(seconds, rain, speedMps) {
      for (let n = Math.min(most * 3, landsPerM2S(rain, speedMps) * wide * high * seconds); n > 0; n--) landAnywhere();
    },
    /** Take away the drops for which this holds: the wiper's blade. */
    clear(gone) {
      for (let i = count - 1; i >= 0; i--) if (gone(u[i], v[i])) remove(i);
    },
    empty() {
      first.fill(-1);
      count = 0;
      owed = 0;
    },
  };
}
