// Finds more places beside the line for Trackside, where the next one of views/placesTable.js would show no train, or a dot, for too long,
// and how far those see that have something in front of them. Looks through the models as scripts/train-in-sight.mjs does.
//   node scripts/near-places.mjs        writes src/views/nearPlaces.js, about a minute
// Run it again after something beside the line, or views/placesTable.js or tunnelPlaces.js, has changed.
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { openStretches } from '../src/environment.js';
import { createSpaces } from '../src/outsideView.js';
import { platformEnd } from '../src/track.js';
import { NEAR_PLACES } from '../src/views/nearPlaces.js';
import { createPlaces } from '../src/views/places.js';
import { createTracksideView, NEARER_LEAD_M, PLAIN_M } from '../src/views/trackside.js';
import { blocked, inParts, partOf, rideAlong, within, worldFor } from './train-in-sight.mjs';
import { besideCar, lineFor, longWaits } from './tunnel-places.mjs';

const LONG_S = 1; // a wait to do something about
const EVERY_M = 10;
const FAR_M = 450; // the farthest a spot is from the train when the view goes there
const LEAST_SEES_M = 60;
const LEAST_GAIN_S = 0.3;
const SPARE_M = 3;
const CHAIN = 5; // waits, one after another
const CHAIN_M = 600; // from one to the next
const PASSES = 3; // over the whole line, for the waits where two parts of it meet
const ROOM_M = 0.4; // clear round the camera
const BESIDE_CAR_M = 0.3;
const OPEN = [[-4.2, 3], [2.05, 3], [-6, 4.5]]; // [left, up], as camera-places.mjs tries them
const TUNNEL = [[2.4, 2.8], [2.1, 2.2], [2.2, 2.4], [1.95, 2.2], [-2.1, 2.2], [-2.2, 2.4]];
const TRACKSIDE = ['trackside', 1];

/** How far off the coming train is in sight from this place, metres: not through walls or trees, but a mast hides only a step. */
export function seesFrom({ points }, { solid, leaves }, s, [l, h], most = PLAIN_M) {
  const eye = points.at(s, [0, l, h], new THREE.Vector3());
  const ray = new THREE.Ray(eye, new THREE.Vector3());
  const to = new THREE.Vector3();
  const clear = (d, up) => {
    const far = ray.direction.subVectors(points.at(s - d, [0, 0, up], to), eye).length();
    ray.direction.divideScalar(far);
    return !blocked(solid, leaves, ray, far - 0.3);
  };
  let sees = 0;
  for (let d = EVERY_M * 2; d <= most && d - sees <= EVERY_M * 2; d += EVERY_M) if (clear(d, 1.6) && clear(d, 2.8)) sees = d;
  return sees;
}

export function bestAt(line, world, open, s) {
  const tree = world.solid.geometry.boundsTree;
  const eye = new THREE.Vector3();
  const tries = open.some(([a, b]) => s > a && s < b) ? OPEN : TUNNEL;
  return tries.filter(([l, h]) => besideCar(line.track, s, l) >= BESIDE_CAR_M && !within(tree, line.points.at(s, [0, l, h], eye), ROOM_M))
    .map((place) => ({ s, place, sees: seesFrom(line, world, s, place) }))
    .reduce((a, b) => (b.sees > a.sees ? b : a), { sees: 0 });
}

export async function solve(m0, m1) {
  const { lines, world } = await worldFor(m0, m1);
  const found = [];
  for (const [way, line] of Object.entries(lines)) {
    const range = partOf(line, m0, m1);
    if (!range) continue;
    const { track } = line;
    const table = NEAR_PLACES[way];
    const atPlatform = (s) => track.stations.some((st) => s > st.s_platform_start - EVERY_M && s < platformEnd(st) + EVERY_M); // passengers stand there
    const open = openStretches(line.sections, line.data);
    const m = (s) => Math.round(track.modelS(s));
    const ride = () => {
      const used = new Set();
      const { gone } = rideAlong(line, world, TRACKSIDE, ...range, { each: ({ cameras }) => used.add(m(cameras.s)) });
      return { used, waits: gone.filter(({ seconds }) => seconds >= LONG_S) };
    };
    const total = ({ waits }) => waits.reduce((sum, { seconds }) => sum + seconds, 0);
    const set = ({ places, sees }) => {
      table.places.splice(0, Infinity, ...places);
      table.sees.splice(0, Infinity, ...sees);
    };
    const here = { places: [...table.places], sees: [...table.sees] };
    // The spots that see less than the view would think.
    const spaces = createSpaces(line.sections, open, track.stations, [track.start, track.length]);
    const { spots, nearer } = createPlaces(track, line.data);
    const known = [...here.sees];
    for (const spot of [...spots, ...nearer]) {
      if (spot.platform || spot.s < range[0] || spot.s >= range[1] || known.some(([at]) => at === m(spot.s))) continue;
      const front = spot.s - FAR_M - SPARE_M;
      const alone = createTracksideView(line.points, [spot], spaces);
      alone.place({ s: front });
      alone.start();
      const far = seesFrom(line, world, spot.s, spot.at.slice(1), FAR_M);
      if (far < Math.min(spot.s - front - alone.unseenM(), FAR_M)) known.push([m(spot.s), Math.max(far, EVERY_M)]);
    }
    let best = { places: [...here.places], sees: known };
    set(best);
    best = { ...best, ...ride() };
    const waited = best.waits;
    /** The table with places for this wait, of all there are only the ones the view goes to. */
    const placesFor = ({ places, sees }, { from, spot }) => {
      const far = spot.platform || sees.some(([at]) => at === m(spot.s)) ? PLAIN_M : seesFrom(line, world, spot.s, spot.at.slice(1));
      const seen = far < Math.min(spot.sees ?? PLAIN_M, PLAIN_M) ? [...sees, [m(spot.s), Math.max(far, EVERY_M)]] : sees;
      const more = [];
      for (let s = Math.ceil((from + NEARER_LEAD_M) / EVERY_M) * EVERY_M; s < spot.s - 5; s += EVERY_M) {
        if (atPlatform(s) || places.some(([at]) => at === m(s))) continue;
        const place = bestAt(line, world, open, s);
        if (place.sees >= LEAST_SEES_M) more.push([m(s), ...place.place, place.sees]);
      }
      set({ places: [...places, ...more], sees: seen });
      const { used } = ride();
      const next = { places: [...places, ...more.filter(([at]) => used.has(at))], sees: seen };
      set(next);
      return { ...next, ...ride() };
    };
    const tried = new Set();
    for (let wait; (wait = best.waits.find(({ from }) => !tried.has(Math.round(from)))); ) {
      tried.add(Math.round(wait.from));
      // A place for one wait moves the ones after it, so those are seen to before it is judged.
      let now = best;
      let better = null;
      for (let step = 0; wait && step < CHAIN; step++) {
        const { from } = wait;
        now = placesFor(now, wait);
        if (total(now) < total(better ?? best) - LEAST_GAIN_S) better = now;
        wait = now.waits.find((next) => next.from > from + 1 && next.from < from + CHAIN_M);
      }
      best = better ?? best;
      set(best);
    }
    // And where the player chooses it at any other place, as test/tracksideInSight.test.js does.
    const { view, track: own } = await lineFor(way);
    const late = longWaits({ view, track: own }, EVERY_M / 2).late.filter((s) => s >= range[0] && s < range[1]);
    const sight = new Map();
    const placeAt = (s) => sight.get(s) ?? sight.set(s, atPlatform(s) ? { sees: 0 } : bestAt(line, world, open, s)).get(s);
    const inSight = (front, s) => placeAt(s).sees >= s - front + SPARE_M;
    const left = new Set(late);
    const steps = [...new Set(late.flatMap((front) => Array.from({ length: PLAIN_M / EVERY_M }, (_, i) => Math.ceil((front + NEARER_LEAD_M + SPARE_M) / EVERY_M + i) * EVERY_M)))].filter((s) => s < track.length - 5);
    while (left.size) {
      const counted = steps.map((s) => [s, [...left].filter((front) => s - front >= NEARER_LEAD_M + SPARE_M && inSight(front, s))]);
      const [s, fronts] = counted.reduce((a, b) => (b[1].length > a[1].length ? b : a), [0, []]);
      if (!fronts.length) break;
      best.places.push([m(s), ...placeAt(s).place, placeAt(s).sees]);
      fronts.forEach((front) => left.delete(front));
    }
    set(best);
    best.waits = ride().waits;
    const asRow = ({ from, to, seconds }) => [from, to, seconds];
    found.push({ way, places: best.places.slice(here.places.length), sees: best.sees.slice(here.sees.length), before: waited.map(asRow), after: best.waits.map(asRow) });
  }
  return found;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  if (process.argv.length > 3) {
    console.log(JSON.stringify(await solve(Number(process.argv[2]), Number(process.argv[3]))));
    process.exit(0);
  }
  const sorted = (rows) => rows.sort((p, q) => p[0] - q[0]);
  const wrapped = (rows) => Array.from({ length: Math.ceil(rows.length / 8) }, (_, i) => `      ${rows.slice(i * 8, i * 8 + 8).map((row) => `[${row.join(', ')}]`).join(', ')},`);
  const write = (table) => writeFileSync(new URL('../src/views/nearPlaces.js', import.meta.url), [
    '// Written by scripts/near-places.mjs from the models. Change the script, not this file.',
    '// places: for Trackside where the next spot of placesTable.js would show no train, or a dot: [forward arclength, metres left, metres over the rail,',
    '// how far off the coming train is in sight]. sees: the spots of placesTable.js that have something in front of them: [forward arclength, the same].',
    'export const NEAR_PLACES = {',
    ...['north', 'south'].flatMap((way) => [`  ${way}: {`, '    places: [', ...wrapped(sorted(table[way].places)), '    ],', '    sees: [', ...wrapped(sorted(table[way].sees)), '    ],', '  },']),
    '};', ''].join('\n'));
  const table = { north: { places: [], sees: [] }, south: { places: [], sees: [] } };
  write(table);
  for (let pass = 1; pass <= PASSES; pass++) {
    const found = await inParts(import.meta.url);
    for (const way of ['north', 'south']) {
      const all = (key) => sorted(found.filter((f) => f.way === way).flatMap((f) => f[key]));
      for (const key of ['places', 'sees']) for (const row of all(key)) if (!table[way][key].some(([m]) => m === row[0])) table[way][key].push(row);
      for (const key of ['before', 'after']) console.log(`pass ${pass} ${way} ${key}: ${all(key).map(([from, to, seconds]) => `${seconds.toFixed(1)} s ${from.toFixed(0)}..${to.toFixed(0)}`).join('  ')}`);
    }
    write(table);
    if (!found.some(({ places, sees }) => places.length || sees.length)) break;
  }
}
