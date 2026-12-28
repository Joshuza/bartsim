// Finds places in the tunnels from which Trackside sees the train at once, where the next spot of views/placesTable.js is
// round a bend and would show an empty tunnel. Measured in the models, without a browser.
//   node scripts/tunnel-places.mjs            writes src/views/tunnelPlaces.js, about 5 minutes
//   node scripts/tunnel-places.mjs aside     moves the tunnel spots of views/placesTable.js that stand too near the cars, then run it without a word
//   node scripts/tunnel-places.mjs waits      only says how often Trackside, chosen anywhere on the Red Line, shows no train
// Run it again after a tunnel, its fittings or views/placesTable.js has changed.
import { readFileSync, statSync, writeFileSync } from 'node:fs';
import * as THREE from 'three';
import '../test/cameraStage.js'; // stands in for the browser
import { AUDIO } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createSpaces } from '../src/outsideView.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { createPlaces } from '../src/views/places.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { createTracksideView, NEARER_LEAD_M } from '../src/views/trackside.js';
import { eachTriangle, readGlb } from './clearance.mjs';
import { ASSETS, json } from './room-round.mjs';

const CHOSEN_EVERY_M = 5; // the view is tried from the train at every one of these: at 25, gaps of 10 m between places went unseen
const LONG_WAIT_S = 2;
const CRUISE = 0.96; // of the speed limit
const PLACE_EVERY_M = 10;
const SPARE_M = 3; // a front between two of the steps is seen too
const ROOM_M = 0.4; // clear round the camera
const CAR = { half: 1.6, clearM: 0.3, trucksM: 15.2, longM: 22 }; // nearer than clearM the picture cuts into the car's side
const TRIES = [[2.4, 2.8], [2.1, 2.2], [2.2, 2.4], [1.95, 2.2], [-2.1, 2.2], [-2.2, 2.4], [-1.95, 2.2], [2.3, 2.6], [-2.3, 2.6]]; // [left, up]
const SIGHTS_M = [35, 40, 45, 50, 55, 60, 70, 80, 90, 100, 120, 140, 170, 200, 240]; // how far off the train is looked for
const FACE_UP_M = 2.2; // the middle of the train's face
const PART_M = 5000; // of line measured at a time
const NOT_A_TUNNEL = /open_air|far_|ground_red|street|skirt/;
const TOO_LARGE = 150e6; // bytes; no tunnel is this large
const CELL_M = 20;

const cell = (v) => Math.floor(v / CELL_M);
function addTo(grid, item, { x, z }) {
  const key = `${cell(x)},${cell(z)}`;
  if (!grid.has(key)) grid.set(key, new Set());
  grid.get(key).add(item);
}
/** What the grid has within `reach` of a box. */
function within(grid, box, reach) {
  const found = new Set();
  for (let x = cell(box.min.x - reach); x <= cell(box.max.x + reach); x++)
    for (let z = cell(box.min.z - reach); z <= cell(box.max.z + reach); z++) for (const item of grid.get(`${x},${z}`) ?? []) found.add(item);
  return found;
}

/** One direction of the Red Line, and Trackside on it. */
export async function lineFor(way, nearer) {
  const data = await loadChained(LINES.find((line) => line.id === 'red').directions[way === 'north' ? 0 : 1].centerlineUrl, json);
  const track = createTrack(data);
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const spaces = createSpaces(sections, openStretches(sections, data), track.stations, [track.start, track.length]);
  const points = createTrackPoints(track);
  const places = createPlaces(track, data);
  const view = createTracksideView(points, places.spots, spaces, undefined, [], nearer ?? places.nearer);
  return { track, spaces, points, spots: places.spots, nearer: places.nearer, view };
}

/** Where on the line the view, chosen there, shows no train for too long: {tried, late: the train's fronts}. */
export function longWaits({ track, view }, every = CHOSEN_EVERY_M) {
  const late = [];
  let tried = 0;
  for (let s = track.start + 175; s < track.length - 250; s += every) {
    view.place({ s });
    view.start();
    tried += 1;
    if (view.unseenM() > LONG_WAIT_S * CRUISE * track.limitAt(s)) late.push(s);
  }
  return { tried, late };
}

/** The models' triangles near these points, nine numbers each. */
function trianglesNear(models, near) {
  const [a, b, c, box] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Box3()];
  const found = [];
  for (const { url } of models) {
    const path = new URL(url, ASSETS);
    if (statSync(path).size > TOO_LARGE) continue;
    eachTriangle(readGlb(path), (p, q, r) => {
      box.setFromPoints([a.fromArray(p), b.fromArray(q), c.fromArray(r)]);
      if (cell(box.max.x) - cell(box.min.x) <= CELL_M && cell(box.max.z) - cell(box.min.z) <= CELL_M && within(near, box, 0).size) found.push(...p, ...q, ...r);
    }, { instanced: true });
  }
  return found;
}

/** Calls visit(item, triangle, its box) for every item of the grid near each triangle. */
function forEachNear(triangles, grid, reach, visit) {
  const triangle = new THREE.Triangle();
  const box = new THREE.Box3();
  for (let i = 0; i < triangles.length; i += 9) {
    triangle.a.fromArray(triangles, i);
    triangle.b.fromArray(triangles, i + 3);
    triangle.c.fromArray(triangles, i + 6);
    box.setFromPoints([triangle.a, triangle.b, triangle.c]);
    for (const item of within(grid, box, reach)) visit(item, triangle, box);
  }
}

/** Metres from a camera this far to a side to the side of a car passing s. In a curve its middle hangs in, and its ends out as far. */
export function besideCar(track, s, l) {
  const at = (m) => track.at(THREE.MathUtils.clamp(m, track.start, track.length), []);
  let bow = 0;
  for (let mid = s - CAR.longM / 2; mid <= s + CAR.longM / 2; mid += 1) {
    const [a, b, c] = [at(mid - CAR.trucksM / 2), at(mid), at(mid + CAR.trucksM / 2)];
    bow = Math.max(bow, Math.hypot((a[0] + c[0]) / 2 - b[0], (a[2] + c[2]) / 2 - b[2]));
  }
  return Math.abs(l) - CAR.half - bow;
}
const besideCars = (track, s, l) => besideCar(track, s, l) >= CAR.clearM;

/** The best place at each of these arclengths: {s, m, l, h, sees, room}. */
function measure({ track, points }, at, models) {
  const world = (s, place) => points.at(s, place, new THREE.Vector3());
  const near = new Map();
  for (const s of at) for (let d = -CELL_M; d <= SIGHTS_M.at(-1) + CELL_M; d += CELL_M / 2) addTo(near, s, world(s - d, [0, 0, 0]));
  const triangles = trianglesNear(models, near);
  const hit = new THREE.Vector3();

  const eyes = at.flatMap((s) => TRIES.filter(([l]) => besideCars(track, s, l)).map(([l, h]) => ({ s, l, h, eye: world(s, [0, l, h]), room: Infinity })));
  const eyeGrid = new Map();
  for (const place of eyes) addTo(eyeGrid, place, place.eye);
  forEachNear(triangles, eyeGrid, 1, (place, triangle, box) => {
    if (box.distanceToPoint(place.eye) < place.room) place.room = Math.min(place.room, triangle.closestPointToPoint(place.eye, hit).distanceTo(place.eye));
  });

  const clear = eyes.filter(({ room }) => room >= ROOM_M);
  const lines = new Map();
  for (const place of clear) {
    place.looks = SIGHTS_M.map((d) => {
      const way = world(place.s - d, [0, 0, FACE_UP_M]).sub(place.eye);
      const look = { ray: new THREE.Ray(place.eye, way.clone().normalize()), length: way.length() - 3, blocked: false }; // 3 m: the face itself
      for (let along = 0; along <= way.length(); along += CELL_M / 4) addTo(lines, look, look.ray.at(along, hit));
      return look;
    });
  }
  forEachNear(triangles, lines, 0.5, (look, { a, b, c }) => {
    if (!look.blocked && look.ray.intersectTriangle(a, b, c, false, hit)) look.blocked = hit.distanceTo(look.ray.origin) < look.length;
  });

  const best = new Map();
  for (const { s, l, h, room, looks } of clear) {
    const first = looks.findIndex(({ blocked }) => blocked);
    const sees = SIGHTS_M[(first < 0 ? looks.length : first) - 1] ?? 0;
    if (sees > (best.get(s)?.sees ?? -1)) best.set(s, { s, m: track.modelS(s), l, h, sees, room });
  }
  return [...best.values()];
}

/** The fewest places from which the train is seen from all of these fronts, as far as it can be. */
function fewest(places, fronts) {
  const sees = (p, front) => p.s - front >= NEARER_LEAD_M + SPARE_M && p.s - front <= p.sees - SPARE_M;
  const left = new Set(fronts);
  const taken = [];
  for (;;) {
    const counted = places.map((p) => ({ p, seen: [...left].filter((front) => sees(p, front)) }));
    const best = counted.reduce((a, b) => (b.seen.length > a.seen.length ? b : a), { seen: [] });
    if (!best.seen.length) return taken.sort((a, b) => a.s - b.s);
    taken.push(best.p);
    best.seen.forEach((front) => left.delete(front));
  }
}

async function placesFor(way, models) {
  const line = await lineFor(way, []);
  const fronts = longWaits(line).late;
  const at = [];
  for (let s = Math.ceil(line.track.start / PLACE_EVERY_M) * PLACE_EVERY_M; s < line.track.length - 2; s += PLACE_EVERY_M)
    if ((line.spaces.openness(s) <= 0.9 || line.spaces.underCover(s)) && fronts.some((front) => s - front >= NEARER_LEAD_M && s - front <= SIGHTS_M.at(-1))) at.push(s);
  const found = [];
  for (let from = line.track.start; from < line.track.length; from += PART_M) {
    const part = at.filter((s) => s >= from && s < from + PART_M);
    if (!part.length) continue;
    const ends = [line.track.modelS(part[0]), line.track.modelS(part.at(-1))].sort((a, b) => a - b);
    found.push(...measure(line, part, models.filter(({ url, s0, s1 }) => !NOT_A_TUNNEL.test(url) && (s0 == null || (s1 >= ends[0] - 300 && s0 <= ends[1] + 300)))));
  }
  return fewest(found, fronts);
}

/** The tunnel spots of placesTable.js that a car passes too near, each with a better place at the same metre: {m, was, now}. */
async function aside(way, models) {
  const line = await lineFor(way, []);
  const near = line.spots.filter(({ s, at: [, l], platform }) => !platform && line.spaces.openness(s) <= 0.9 && !besideCars(line.track, s, l));
  const better = new Map(measure(line, near.map(({ s }) => s), models.filter(({ url }) => !NOT_A_TUNNEL.test(url))).map((p) => [p.s, p]));
  return near.map(({ s, at: [, l, h] }) => ({ m: Math.round(line.track.modelS(s)), was: [l, h], now: better.get(s) }));
}

const isMain = process.argv[1]?.split('/').pop() === 'tunnel-places.mjs';
if (isMain && process.argv[2] === 'aside') {
  const { models } = await json('sf/models.json');
  const file = new URL('../src/views/placesTable.js', import.meta.url);
  let [head, north, south] = readFileSync(file, 'utf8').split(/(?=^ {2}(?:north|south): \{)/m);
  const move = (table, moves, way) => moves.reduce((text, { m, was, now }) => {
    const row = `[${m}, ${was.join(', ')}]`;
    if (!now || !text.includes(row)) throw new Error(`${way} ${row}: ${now ? 'not in the table' : 'no better place'}`);
    return text.replace(row, `[${m}, ${now.l}, ${now.h}]`);
  }, table);
  const moves = { north: await aside('north', models), south: await aside('south', models) };
  writeFileSync(file, head + move(north, moves.north, 'north') + move(south, moves.south, 'south'));
  console.log(`moved: ${moves.north.length} north, ${moves.south.length} south`);
} else if (isMain && process.argv[2] !== 'waits') {
  const { models } = await json('sf/models.json');
  const lines = [];
  for (const way of ['north', 'south']) {
    const rows = (await placesFor(way, models)).map(({ m, l, h, sees }) => `[${Math.round(m)}, ${l}, ${h}, ${sees}]`);
    lines.push(`  ${way}: [`);
    for (let i = 0; i < rows.length; i += 6) lines.push(`    ${rows.slice(i, i + 6).join(', ')},`);
    lines.push('  ],');
    console.log(`${way}: ${rows.length} places`);
  }
  writeFileSync(new URL('../src/views/tunnelPlaces.js', import.meta.url), [
    '// Written by scripts/tunnel-places.mjs from the models. Change the script, not this file.',
    '// Places in the tunnels nearer the train than the next spot of placesTable.js, for where that one would show an empty tunnel:',
    '// [forward arclength, metres left, metres over the rail, how far off the coming train is in sight].',
    'export const TUNNEL_PLACES = {', ...lines, '};', ''].join('\n'));
} else if (isMain) {
  for (const way of ['north', 'south']) for (const [name, nearer] of [['without them', []], ['with them', undefined]]) {
    const { tried, late } = longWaits(await lineFor(way, nearer));
    console.log(`${way}, ${name}: chosen at ${tried} places, no train for over ${LONG_WAIT_S} s at ${late.length}`);
  }
}
