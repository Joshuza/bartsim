// Where Trackside's other angles can stand along the Red Line, written to src/views/anglesTable.js: beside the train
// (low and side on), behind it (looking after it) and across (from the far side of the track, or high up). Each place every
// STEP_M is tried in every way below against all the models, and the first way that is clear is kept: room round the camera,
// no ground over it, no other track's train through it, nothing between it and the train, no wall right in front of the lens,
// and the train itself in sight, not behind a wall or trees.
//
//   node scripts/camera-angles.mjs          measures both directions and writes the table: a few minutes, no browser
//
// Run it again after a station, a wall or a bridge has changed. test/tracksideAngles.test.js checks what the view does with it.
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { AUDIO } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createSpaces } from '../src/outsideView.js';
import { createTrack, loadChained, ownArclength, sectionsAlong } from '../src/track.js';
import { AIM_ALONG, WAYS } from '../src/views/angles.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES, tracksBeside } from './intrusions.mjs';
import { ASSETS, json, roomRound } from './room-round.mjs';
import { blocked, inParts, worldFor } from './train-in-sight.mjs';
import { besideCar } from './tunnel-places.mjs';

export const STEP_M = 25;
const ROOM_M = { open: 0.9, platform: 0.9, tunnel: 0.4 };
const SIGHT_ROOM_M = 0.3; // round the straight line from the camera to the train
const LENS = { yaws: [-0.6, -0.35, 0, 0.35, 0.6], nearM: 1, farM: 3.4, stepM: 0.6 }; // no wall across the picture this near
const GROUND_M = 1.2; // the least from the ground up to the camera
const OTHER_TRAIN_M = 2.3; // from another track's centre: half a car and room for the lens
const CELL_M = 25;
const BESIDE_CAR_M = 0.3; // from a passing car's side, its middle and ends hanging out in curves too
const SHOWS_AT = { side: [-0.6, -0.4, -0.2, 0, 0.2], behind: [20, 30, 40, 50, 60, 70, 80, 90] }; // where along the train it is looked for: from beside it, times how far off it is
const MAY_HIDE = 1; // of those places, behind a mast or a column

/** The highest ground at each point (x, y, z in a flat array), or -Infinity where there is none. */
async function groundAt(at) {
  const n = at.length / 3;
  const top = new Float32Array(n).fill(-Infinity);
  const cells = new Map();
  for (let i = 0; i < n; i++) {
    const key = `${Math.floor(at[3 * i] / CELL_M)},${Math.floor(at[3 * i + 2] / CELL_M)}`;
    if (cells.has(key)) cells.get(key).push(i);
    else cells.set(key, [i]);
  }
  const index = await json('sf/models.json');
  for (const { url } of index.models.filter((m) => m.kind === 'terrain' && !m.url.includes('far_'))) {
    eachTriangle(readGlb(new URL(url, ASSETS)), (a, b, c) => {
      const flat = (b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2]);
      if (Math.abs(flat) < 1e-9) return;
      const range = (k) => [Math.floor(Math.min(a[k], b[k], c[k]) / CELL_M), Math.floor(Math.max(a[k], b[k], c[k]) / CELL_M)];
      const [[x0, x1], [z0, z1]] = [range(0), range(2)];
      for (let x = x0; x <= x1; x++) for (let z = z0; z <= z1; z++) for (const i of cells.get(`${x},${z}`) ?? []) {
        const [px, pz] = [at[3 * i] - a[0], at[3 * i + 2] - a[2]];
        const u = (px * (c[2] - a[2]) - (c[0] - a[0]) * pz) / flat;
        const v = ((b[0] - a[0]) * pz - px * (b[2] - a[2])) / flat;
        if (u >= 0 && v >= 0 && u + v <= 1) top[i] = Math.max(top[i], a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1]));
      }
    }, { instanced: true });
  }
  return top;
}

const flat = (points) => Float32Array.from(points.flatMap(({ x, y, z }) => [x, y, z]));

/** Every way to stand at every place of one direction, in the order they are tried: {kind, code, s, eye, aim, space}. */
async function triesOn(centerline, way) {
  const data = await loadChained(`/sf/${centerline}`, json);
  const track = createTrack(data);
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const spaces = createSpaces(sections, openStretches(sections, data), track.stations, [track.start, track.length]);
  const points = createTrackPoints(track);
  const world = (s, place) => points.at(s, place, new THREE.Vector3());
  const tries = [];
  const own = track.modelDir < 0 ? ownArclength(data.points) : (m) => m;
  const [m0, m1] = [track.modelS(track.start), track.modelS(track.length)].toSorted((p, q) => p - q);
  for (let k = Math.ceil(m0 / STEP_M); k * STEP_M < m1; k++) {
    const s = own(k * STEP_M);
    if (s > track.length - 60) continue;
    const station = track.stations.find((st) => s >= st.s_platform_start + 2 && s <= st.s_platform_end - 2);
    const covered = spaces.openness(s) === 0;
    const space = station ? 'platform' : covered ? 'tunnel' : 'open';
    const side = station?.platform_side === 'right' ? -1 : 1;
    for (const [kind, ways] of Object.entries(WAYS)) ways.forEach(([where, l, h], code) => {
      if (where !== space && !(where === 'open' && space === 'platform' && !covered && kind === 'across')) return;
      if (kind === 'across' && where === 'platform' && covered) return; // the far side of the track is behind the station's wall, which has no back to be seen by
      const at = [0, l * (where === 'platform' ? side : 1), h]; // as angles.js places it
      const eye = world(s, at);
      const aim = world(s + AIM_ALONG[kind](Math.abs(l)), [0, kind === 'behind' ? 0 : Math.sign(at[1]) * 1.75, 2]);
      tries.push({ way, kind, code, k, s, at, eye, aim, space, covered, points, track });
    });
  }
  return tries;
}

/** Points of every track there is, to keep the camera out of the trains on them. */
async function otherTracks() {
  const near = new Map();
  const add = (track, name) => {
    for (let s = track.start; s < track.length; s += 2) {
      const [x, y, z] = track.at(s);
      const key = `${Math.floor(x / 5)},${Math.floor(z / 5)}`;
      if (!near.has(key)) near.set(key, []);
      near.get(key).push([x, y, z, name]);
    }
  };
  for (const { centerlines } of LINES) for (const name of centerlines) add(createTrack(await loadChained(`/sf/${name}`, json)), name);
  for (const { track, name } of tracksBeside()) add(track, name);
  return ({ x, y, z }) => {
    let least = Infinity;
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const p of near.get(`${Math.floor(x / 5) + i},${Math.floor(z / 5) + j}`) ?? []) {
      if (y - p[1] > -1 && y - p[1] < 4.2) least = Math.min(least, Math.hypot(p[0] - x, p[2] - z));
    }
    return least;
  };
}

/** The points on the way to the train, and those just in front of the lens. */
function looksThrough({ eye, aim, space }) {
  const out = [];
  const dir = aim.clone().sub(eye);
  const m = dir.length();
  dir.normalize();
  for (let d = 0.8; d < m; d += 0.8) out.push(eye.clone().addScaledVector(dir, d));
  const sight = out.length;
  if (space !== 'tunnel') for (const yaw of LENS.yaws) {
    const ray = dir.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
    for (let d = LENS.nearM; d <= Math.min(LENS.farM, m); d += LENS.stepM) out.push(eye.clone().addScaledVector(ray, d));
  }
  return { points: out, sight };
}

const allTries = async () => (await Promise.all(LINES.find((line) => line.route === 'red').centerlines.map((name, i) => triesOn(name, i ? 'south' : 'north')))).flat();
const nameOf = ({ way, kind, k, code }) => `${way} ${kind} ${k} ${code}`;

/** Whether the train shows from there: its near side, or for the view behind it its end, driving off. In a tunnel that one may lose it round a bend. */
function shows({ kind, s, at, eye, space, points }, { solid, leaves }) {
  if (kind === 'behind' && space === 'tunnel') return true;
  const ray = new THREE.Ray(eye, new THREE.Vector3());
  const to = new THREE.Vector3();
  const spots = kind === 'behind' ? SHOWS_AT.behind.map((d) => [d, 0, 2.4]) : SHOWS_AT.side.map((share) => [share * Math.abs(at[1]), Math.sign(at[1]) * 1.6, 2.4]);
  const hidden = spots.filter(([d, l, h]) => {
    const far = ray.direction.subVectors(points.at(s + d, [0, l, h], to), eye).length();
    ray.direction.divideScalar(far);
    return blocked(solid, leaves, ray, far - 0.3);
  });
  return hidden.length <= MAY_HIDE;
}

/** The ways between these two metres of the line from which the train does not show. */
async function blindIn(m0, m1) {
  const { world } = await worldFor(m0, m1);
  return (await allTries()).filter((t) => t.k * STEP_M >= m0 && t.k * STEP_M < m1 && !shows(t, world)).map(nameOf);
}

export async function measure() {
  let tries = await allTries();
  const count = tries.length;
  tries = tries.filter(({ track, space, s, at }) => space !== 'tunnel' || besideCar(track, s, at[1]) >= BESIDE_CAR_M);
  const toTrack = await otherTracks();
  tries = tries.filter(({ space, kind, eye, code }) => space === 'tunnel' || toTrack(eye) > (WAYS[kind][code][3] ?? OTHER_TRAIN_M));
  const eyes = flat(tries.map(({ eye }) => eye));
  const [{ room }, top] = await Promise.all([roomRound(eyes, 1, 0.3), groundAt(eyes)]);
  tries = tries.filter(({ space, covered, eye }, i) => room[i] >= ROOM_M[space] && (covered || eye.y - top[i] >= GROUND_M));
  const blind = new Set(await inParts(import.meta.url));
  tries = tries.filter((t) => !blind.has(nameOf(t)));
  console.log(`${count} ways, ${tries.length} with room and the train in sight`);
  const sights = tries.map(looksThrough);
  const all = flat(sights.flatMap(({ points }) => points));
  const [seen, hills] = await Promise.all([roomRound(all, SIGHT_ROOM_M, SIGHT_ROOM_M), groundAt(all)]);
  let i = 0;
  const good = tries.filter(({ covered }, t) => {
    let clear = true;
    for (let p = 0; p < sights[t].points.length; p++, i++) if (seen.room[i] < SIGHT_ROOM_M || (!covered && hills[i] > all[3 * i + 1])) clear = false;
    return clear;
  });
  console.log(`${good.length} of them see the train`);
  return good;
}

/** One letter for each place, '.' where there is nowhere to stand. */
function letters(good, way, kind) {
  const own = good.filter((g) => g.way === way && g.kind === kind);
  const ks = good.filter((g) => g.way === way).map(({ k }) => k);
  const [first, last] = [ks.reduce((a, b) => Math.min(a, b)), ks.reduce((a, b) => Math.max(a, b))];
  const row = Array(last - first + 1).fill('.');
  for (const { k, code } of own.toSorted((p, q) => q.code - p.code)) row[k - first] = String.fromCharCode(97 + code);
  return { first, row: row.join('') };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  if (process.argv.length > 3) {
    process.stdout.write(JSON.stringify(await blindIn(Number(process.argv[2]), Number(process.argv[3]))), () => process.exit(0));
    await new Promise(() => {});
  }
  const good = await measure();
  const lines = ['// Written by scripts/camera-angles.mjs from the models. Change the script, not this file.',
    '// For each direction and angle one letter every `every` metres of the forward line, from `from` times that on: which of WAYS (angles.js)',
    '// is clear there, or a dot where none is.', 'export const ANGLES = {', `  every: ${STEP_M},`];
  for (const way of ['north', 'south']) {
    const rows = Object.keys(WAYS).map((kind) => [kind, letters(good, way, kind)]);
    lines.push(`  ${way}: {`, `    from: ${rows[0][1].first},`, ...rows.map(([kind, { row }]) => `    ${kind}: '${row}',`), '  },');
    for (const [kind, { row }] of rows) console.log(way, kind, `${row.replaceAll('.', '').length} of ${row.length}`);
  }
  writeFileSync(new URL('../src/views/anglesTable.js', import.meta.url), [...lines, '};', ''].join('\n'));
}
