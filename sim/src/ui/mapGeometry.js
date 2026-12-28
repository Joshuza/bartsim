// The arithmetic behind the HUD's track-ahead strip (ui/trackAhead.js) and route map
// (ui/minimap.js), with no DOM, so node tests it (test/hud.test.js).
//
// The strip lays the track out straight, left to right in the direction of travel, with the
// train near the left edge, the way Train Sim World's track monitor shows the next 2 km of
// speed changes, and the way a track chart draws a line. Distances are metres of arclength
// along the centerline (assets/sf/centerline.json).

/** Window lengths the strip can show, widest first, in metres of track. */
export const ZOOMS = [2000, 1000, 500, 250];

/** The share of the window behind the train's front, so the train itself shows. */
export const BEHIND_SHARE = 0.12;

const STOP_MARGIN_M = 30; // when the stopping mark is in reach, the window shows this much past it
const BRAKING_SPANS = 4; // between stations, the window shows this many service-braking distances
const AT_PLATFORM_M = 500; // standing at a platform: the platform, the train and the start of the next leg

/**
 * The window the strip shows on its own: closing in on the stopping mark as the train runs in,
 * otherwise long enough to see four service stops ahead at the present speed.
 * @param {number} v the train's speed, m/s
 * @param {number | null} toStopM metres from the train's front to the next stopping mark, or null after the last
 * @param {boolean} atPlatform the train stands at a platform
 * @param {number} brakeRate the service brake, m/s²
 * @returns {number} one of ZOOMS
 */
export function stripWindow(v, toStopM, atPlatform, brakeRate) {
  if (atPlatform) return AT_PLATFORM_M;
  const aheadShare = 1 - BEHIND_SHARE;
  const stopInReach = toStopM != null && toStopM > -STOP_MARGIN_M && toStopM + STOP_MARGIN_M <= ZOOMS[0] * aheadShare;
  const needM = stopInReach ? toStopM + STOP_MARGIN_M : (BRAKING_SPANS * v * v) / (2 * brakeRate);
  const fits = ZOOMS.filter((zoom) => zoom * aheadShare >= needM);
  return fits.at(-1) ?? ZOOMS[0];
}

/** The next zoom step in or out from `zoom`, staying within ZOOMS. */
export function stepZoom(zoom, direction) {
  const i = ZOOMS.indexOf(zoom);
  return ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, (i === -1 ? 0 : i) + direction))];
}

/**
 * A round length that is at most `maxM` metres, in the player's units:
 * { metres, label }, for example { metres: 152.4, label: '500 ft' }.
 */
export function scaleBar(maxM, units) {
  const FOOT_M = 0.3048;
  const steps = [1, 2, 5];
  const unitM = units === 'metric' ? 1 : FOOT_M;
  const max = maxM / unitM;
  let best = 1;
  for (let power = 1; power <= max; power *= 10) for (const step of steps) if (step * power <= max) best = step * power;
  const label = units === 'metric' ? (best >= 1000 ? `${best / 1000} km` : `${best} m`) : best >= 5280 ? `${best / 5280} mi` : `${best} ft`;
  return { metres: best * unitM, label };
}

/**
 * The ticks of the strip's distance scale: a round step that gives about four across the
 * window ahead, from the train's front. The last labelled tick carries the unit.
 * @returns {{m: number, label: string}[]} m is metres ahead of the train's front
 */
export function distanceTicks(windowM, units) {
  const aheadM = windowM * (1 - BEHIND_SHARE);
  const step = scaleBar(aheadM / 4, units).metres;
  const count = Math.floor(aheadM / step + 1e-6);
  const [unit, per] = units === 'metric' ? (count * step >= 1000 ? ['km', 1000] : ['m', 1]) : ['ft', 0.3048];
  return Array.from({ length: count + 1 }, (_, i) => {
    const value = Number(((i * step) / per).toFixed(1)).toLocaleString('en-US');
    return { m: i * step, label: i === count ? `${value} ${unit}` : value };
  });
}

/**
 * The stretch [s0, s1] as runs of tunnel and open air: [{ from, to, open }].
 * @param {(s: number) => string} kindAt the track's kind at s (track.js kindAt: 'tunnel', 'cut', 'at_grade', ...)
 * @param {number} stepM how finely to sample
 */
export function sectionRuns(kindAt, s0, s1, stepM = 10) {
  const runs = [];
  for (let s = s0; s < s1; s += stepM) {
    const open = kindAt(s) !== 'tunnel';
    const to = Math.min(s + stepM, s1);
    if (runs.at(-1)?.open === open) runs.at(-1).to = to;
    else runs.push({ from: s, to, open });
  }
  return runs;
}

/**
 * The stretch [s0, s1] cut into `parts` equal pieces, each with its mean grade (rise over run).
 * @param {(s: number) => number} heightAt the height of the rail at s, metres
 */
export function gradeSections(heightAt, s0, s1, parts) {
  const length = (s1 - s0) / parts;
  return Array.from({ length: parts }, (_, i) => {
    const from = s0 + i * length;
    const to = from + length;
    return { from, to, grade: (heightAt(to) - heightAt(from)) / length };
  });
}

/** A grade in words, as a percentage: "2.1% up", "1.4% down", or "Level" under half a percent. */
export function gradeWords(grade) {
  if (Math.abs(grade) < 0.005) return 'Level';
  return `${(Math.abs(grade) * 100).toFixed(1)}% ${grade > 0 ? 'up' : 'down'}`;
}

/**
 * The trains on the other track, on the player's arclengths: [{ id, front, rear, cars, standing }].
 * The other track runs the other way, so a train's front is at the smaller arclength.
 * @param {{train: {trip: {id: string}, lengthM: number}, s: number, standing: boolean}[]} running schedule.running(t)
 * @param {(s: number) => number} sMainAt the player's arclength beside a point of the other track
 */
export function otherTrainSpans(running, sMainAt) {
  return running.map(({ train, s, standing }) => ({
    id: train.trip.id,
    front: sMainAt(s),
    rear: sMainAt(s - train.lengthM),
    cars: train.trip.cars,
    standing,
  }));
}

/**
 * BART's short station names, as its own map writes them (the everyday map on bart.gov/system-map, 2026-10:
 * https://www.bart.gov/sites/default/files/2026-10/BART-system-map-everyday-until-9pm.png): "16th St Mission",
 * "19th St/Oakland", "Civic Center/UN Plaza", "Powell St". The Play map writes them the same (pipeline/build_play_map.py).
 */
export function shortName(name) {
  return name
    .replace('San Francisco International Airport', 'SFO Airport')
    .replace('Del Norte', 'del Norte') // as bart.gov/stations/deln writes it; the feed's name stays the key in the data
    .replace(/ Street\b/, ' St')
    .replace(/^(\d+th St) \/ Mission$/, '$1 Mission') // the two Mission stations go without a slash on BART's map
    .replace('19th St Oakland', '19th St/Oakland') // and 19th St with one
    .replace(' / ', '/');
}
