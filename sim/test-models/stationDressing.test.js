// The small things in the stations (stationDressing.js): each touches the wall, ceiling or floor of its station's own
// model, stands clear of the train, the yellow strip, the doors and the cameras, and the people's floor map knows of it.
// Fails after a station model changes under its things: run pipeline/place_dressing.py, then pipeline/people_floors.py, for it.
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { readGlb } from '../scripts/clearance.mjs';
import { keepClear } from '../scripts/platform-keep-clear.mjs';
import { readStation } from '../scripts/stationProbeSpots.mjs';
import { dressedStations } from '../src/dressingPlaces.js';
import { LOWER_LEVEL } from '../src/peoplePlacement.js';
import { asset, redStation, routeOf } from './peopleStage.js';

const PLACES = asset('/sf/dressing.json');
const WALKS = asset('/sf/pigeons.json'); // where the pigeons walk (pipeline/pigeon_walks.py)
const BIRD_MOST_TRIANGLES = 3500;
const BOXES = boxes();
const STANDING = /^(bench_|cone|wet_floor|bin_|cart|belt|bicycle|pigeon|newspaper|cup|mark_under_)/; // a bench's shadow stands on the floor as the bench does (blender/bench_shadows.py)
const ON_CEILING = /^(camera|ceiling)_/;
const ACROSS = ' (toward Millbrae)'; // the platform on the other track, where each track has its own
const OTHER = ' (other platform)'; // the one across the tracks, which no floor map knows: its edges are in dressing.json
const BENCH_GAP_M = 0.01; // a bench is on its floor this well
const STRIP_M = 0.61; // the yellow strip, 2 ft
const BENCH_WAY_M = 0.9; // and leaves a wheelchair's width to the yellow strip (ADA 403.5.1: 0.915 m, less the centimetres of a curve)
const GAP_M = 0.012; // a person sees a bigger gap than this under something, or behind it
const JOINT_M = 0.05; // how deep a joint in a wall a mark may lie across: it has no edge to show the gap
const DOWNLOAD_BYTES = 2e6; // the most all of it may add to the download
const CAR_HALF_M = 1.6; // half the width of a car, 3.2 m (BART Facilities Standards), from the middle of its track
const DOOR_HALF_M = 0.7; // half of a door
const DOOR_DEEP_M = 1; // and how far in front of it must be empty
const STAND_M = 1.5; // around a camera's place, as people.js keeps it free of people

/** Each kind's lowest and highest corner. */
function boxes() {
  const { json } = readGlb(new URL('../../assets/sf/dressing.glb', import.meta.url));
  return Object.fromEntries(json.nodes.map(({ name, mesh }) => {
    const { min, max } = json.accessors[json.meshes[mesh].primitives[0].attributes.POSITION];
    return [name, new THREE.Box3(new THREE.Vector3(...min), new THREE.Vector3(...max))];
  }));
}

/** How far a ray goes from `eye` along `way` before it meets a triangle. */
function firstHit(triangles, eye, way) {
  let nearest = Infinity;
  const [u, v, from, p, q] = Array.from({ length: 5 }, () => new THREE.Vector3());
  for (const t of triangles) {
    u.fromArray(t.u), v.fromArray(t.v);
    p.crossVectors(way, v);
    const det = u.dot(p);
    if (Math.abs(det) < 1e-12) continue;
    from.set(eye.x - t.a[0], eye.y - t.a[1], eye.z - t.a[2]);
    const a = from.dot(p) / det;
    if (a < -1e-6 || a > 1 + 1e-6) continue;
    q.crossVectors(from, u);
    const b = way.dot(q) / det, far = v.dot(q) / det;
    if (b >= -1e-6 && a + b <= 1 + 1e-6 && far > 0 && far < nearest) nearest = far;
  }
  return nearest;
}

/** The triangles within `reach` of a point. */
const nearTo = (triangles, at, reach) => triangles.filter(({ a, u, v }) => [0, 1, 2].every((k) => {
  const x = at.getComponent(k), ends = [a[k], a[k] + u[k], a[k] + v[k]];
  return Math.min(...ends) < x + reach && Math.max(...ends) > x - reach;
}));

const stations = dressedStations(PLACES, WALKS);

/** A pigeon, and the same bird at both ends of the strip it walks; anything else as it is. */
const withWalks = (things) => things.flatMap((thing) => {
  if (!thing.walk) return [thing];
  const [tx, tz, back, ahead] = thing.walk;
  const at = new THREE.Vector3().setFromMatrixPosition(thing.matrix);
  return [thing, ...[-back, ahead].map((far) => ({ kind: thing.kind, matrix: thing.matrix.clone().setPosition(at.clone().add(new THREE.Vector3(tx * far, 0, tz * far))) }))];
});
const fileOf = Object.fromEntries(Object.entries(asset('/people/floors.json').stations).map(([name, { model }]) => [name, model[0]]));

/** Metres along the Red north frame and toward the platform, of a point in the world (keepClear's frame). */
function onTrack(point, name) {
  const own = name.replace(LOWER_LEVEL, '').replace(ACROSS, '');
  const track = routeOf(own === name ? 'north' : 'south');
  const station = track.stations.find((st) => st.name === own);
  const back = own !== name || station.reverse;
  let best = { far: Infinity };
  for (let s = station.s_center - 130; s <= station.s_center + 130; s += 1) {
    const [x, , z] = track.at(s);
    const far = Math.hypot(x - point.x, z - point.z);
    if (far < best.far) best = { far, s, rail: track.at(s) };
  }
  return { s: redStation(own).s_center + (back ? -1 : 1) * (best.s - station.s_center), l: best.far, rail: best.rail };
}

test('all of it is a small download', () => {
  const bytes = ['dressing.glb', 'dressing.webp', 'dressing.json', 'pigeon.glb', 'pigeons.json'].map((file) => statSync(new URL(`../../assets/sf/${file}`, import.meta.url)).size);
  assert.ok(bytes.reduce((a, b) => a + b) < DOWNLOAD_BYTES, `${bytes}`);
});

test('every Red Line platform has its things, and no two stations the same', () => {
  const names = routeOf('north').stations.map((st) => st.name);
  for (const name of names) assert.ok((stations.find((st) => st.name === name)?.things.length ?? 0) > 30, `${name} is bare`);
  const mixes = stations.map(({ things }) => JSON.stringify(things.map(({ kind }) => kind).filter((kind) => !kind.startsWith('mark_')).sort()));
  assert.equal(new Set(mixes).size, mixes.length);
});

for (const { name, at, things } of stations) {
  test(`${name}: everything touches what it stands or hangs on`, () => {
    const { triangles } = readStation(new URL(`../../assets/sf/stations/${fileOf[name]}`, import.meta.url));
    const faults = [];
    for (const { kind, matrix } of withWalks(things)) {
      const inWorld = matrix.clone().setPosition(new THREE.Vector3().setFromMatrixPosition(matrix).add(at));
      const box = BOXES[kind];
      // the way to what it touches, and the points that touch it: the foot, the back, or the top of what hangs from a ceiling
      const toward = STANDING.test(kind) ? [0, -1, 0] : ON_CEILING.test(kind) ? [0, 1, 0] : [0, 0, -1];
      const way = new THREE.Vector3(...toward).transformDirection(inWorld);
      const middle = new THREE.Vector3().setFromMatrixPosition(inWorld);
      const near = nearTo(triangles, middle, 2);
      const half = ON_CEILING.test(kind) || kind === 'mark_shadow' ? 0 : kind.startsWith('mark_under_') ? 0.6 : 0.8; // a shadow runs in under the wall beside its thing
      for (const [x, y] of [[0, 0], [-half, -half], [half, -half], [-half, half], [half, half]]) {
        const across = x * (x < 0 ? -box.min.x : box.max.x);
        const point = STANDING.test(kind) ? new THREE.Vector3(across, 0, y * (y < 0 ? -box.min.z : box.max.z)) : new THREE.Vector3(across, kind.startsWith('pipe') || ON_CEILING.test(kind) ? 0.05 * Math.sign(y) : y * (y < 0 ? -box.min.y : box.max.y), 0);
        if (kind.startsWith('pipe')) point.x = 0;
        if (ON_CEILING.test(kind)) point.set(0, 0, 0);
        const start = point.applyMatrix4(inWorld).addScaledVector(way, -0.05);
        const gap = firstHit(near, start, way) - 0.05;
        const most = kind.startsWith('bench_') ? BENCH_GAP_M : GAP_M;
        if (gap < -most || gap > (kind.startsWith('mark_') ? JOINT_M : most)) faults.push(`${kind} at ${middle.toArray().map((v) => v.toFixed(2))}: ${gap.toFixed(3)} m off`);
      }
    }
    assert.deepEqual(faults, []);
  });
}

for (const key of Object.keys(PLACES.stations).filter((name) => !name.endsWith(OTHER))) {
  test(`${key}: nothing is in the way of the train, the doors or a camera`, () => {
    const { platform, stands, doors } = keepClear(key.replace(ACROSS, ''));
    const { at, things } = PLACES.stations[key];
    const faults = [];
    const ends = (WALKS.stations[key] ?? []).flatMap(([thing, tx, tz, back, ahead]) => [-back, ahead].map((far) => {
      const [k, x, y, z] = things[thing];
      return [k, x + tx * far, y, z + tz * far];
    }));
    for (const [k, x, y, z] of [...things, ...ends]) {
      const kind = PLACES.kinds[k];
      if (kind.startsWith('mark_')) continue;
      const { s, l } = onTrack(new THREE.Vector3(x + at[0], y + at[1], z + at[2]), key);
      const box = BOXES[kind];
      const bench = kind.startsWith('bench_'); // long, and along the track: its depth counts toward the tracks
      const long = bench ? box.max.x : 0;
      const reach = bench ? Math.max(-box.min.z, box.max.z) : STANDING.test(kind) ? Math.hypot(Math.max(-box.min.x, box.max.x), Math.max(-box.min.z, box.max.z)) : box.max.z;
      const island = platform.kind !== 'side';
      const far = island && l > platform.centre;
      const fromTrack = far ? 2 * platform.centre - l : l;
      const say = (what) => faults.push(`${kind} at s ${s.toFixed(1)} l ${l.toFixed(1)} ${what}`);
      if (fromTrack - reach < CAR_HALF_M + 0.3) say('is in the way of the train');
      if (!STANDING.test(kind)) continue;
      if (fromTrack - reach < platform.strip) say('is on the yellow strip');
      if (bench && fromTrack - reach < platform.strip + BENCH_WAY_M) say('narrows the way along the strip');
      if (fromTrack - reach < platform.strip + DOOR_DEEP_M && doors[far ? 'far' : 'near'].some((door) => Math.abs(door - s) < DOOR_HALF_M + Math.max(reach, long))) say('is in front of a door');
      if (stands.some((stand) => Math.hypot(Math.max(Math.abs(stand.s - s) - long, 0), Math.max(Math.abs(stand.l - l) - (bench ? reach : 0), 0)) < STAND_M)) say('is at a camera');
    }
    assert.deepEqual(faults, []);
  });
}

for (const [key, { at, things, edges }] of Object.entries(PLACES.stations).filter(([name]) => name.endsWith(OTHER))) {
  test(`${key}: what stands and hangs there keeps clear of its tracks and their yellow strips`, () => {
    const [low, high, tracks] = edges;
    const station = routeOf('north').stations.find((st) => st.name === key.replace(OTHER, ''));
    const track = routeOf('north');
    const faults = [];
    for (const [k, x, y, z] of things) {
      const kind = PLACES.kinds[k];
      if (kind.startsWith('mark_')) continue;
      const point = new THREE.Vector3(x + at[0], y + at[1], z + at[2]);
      const { s } = onTrack(point, station.name);
      const [here, next] = [track.at(s), track.at(s + 1)];
      const [hx, hz] = [next[0] - here[0], next[2] - here[2]];
      const l = (((point.x - here[0]) * hz - (point.z - here[2]) * hx) / Math.hypot(hx, hz)) * (station.platform_side === 'right' ? -1 : 1);
      const onFloor = STANDING.test(kind);
      const fromEdge = (tracks === 'both' ? Math.min(l - low, high - l) : l - low) - (onFloor ? Math.max(-BOXES[kind].min.z, BOXES[kind].max.z) : 0);
      if (fromEdge < STRIP_M + (onFloor ? BENCH_WAY_M : 0.1) || (onFloor && l > high) || l > high + 1) faults.push(`${kind} at s ${s.toFixed(1)} l ${l.toFixed(1)}: ${fromEdge.toFixed(2)} m from the edge`);
    }
    assert.deepEqual(faults, []);
  });
}

test('every bench has a shadow of its own shape right where it stands', () => {
  const benches = stations.flatMap(({ name, things }) => things.flatMap(({ kind, matrix }, k) => (kind.startsWith('bench_') ? [{ name, kind, matrix, next: things[k + 1] }] : [])));
  assert.ok(benches.length > 50);
  for (const { name, kind, matrix, next } of benches) assert.ok(next?.kind === `mark_under_${kind}` && next.matrix.equals(matrix), `${name}: ${kind}`);
});

test('no bench runs into another, or into one of the station model', () => {
  const faults = [];
  for (const { name, at, things } of stations) {
    const benches = things.filter(({ kind }) => kind.startsWith('bench_'));
    if (!benches.length) continue;
    const { triangles } = readStation(new URL(`../../assets/sf/stations/${fileOf[name]}`, import.meta.url));
    const down = new THREE.Vector3(0, -1, 0);
    for (const bench of benches) {
      const inWorld = bench.matrix.clone().setPosition(new THREE.Vector3().setFromMatrixPosition(bench.matrix).add(at));
      const { min, max } = BOXES[bench.kind];
      const middle = new THREE.Vector3().setFromMatrixPosition(inWorld);
      const near = nearTo(triangles, middle, 3);
      // from just above it down to 2 cm over the floor, or to the underside of a ledge that hangs: the wall's skirting runs under that
      for (const x of [-1, -0.5, 0, 0.5, 1]) {
        for (const z of [0, 0.5, 1]) {
          const eye = new THREE.Vector3(x * max.x, max.y + 0.1, min.z + z * (max.z - min.z)).applyMatrix4(inWorld);
          if (firstHit(near, eye, down) < max.y + 0.1 - Math.max(0.02, min.y)) faults.push(`${name}: ${bench.kind} at ${middle.toArray().map((v) => v.toFixed(1))} has something of the station in it`);
        }
      }
      for (const y of [0.15, 0.3, 0.6].filter((high) => high > min.y)) { // a fence or a fare gate, which stands on edge and hides from the rays above; a ledge hangs over the skirting
        for (let k = 0; k <= 20; k += 1) {
          const along = new THREE.Vector3((k / 10 - 1) * max.x, y, min.z).applyMatrix4(inWorld);
          const across = new THREE.Vector3(min.x, y, min.z + (k / 20) * (max.z - min.z)).applyMatrix4(inWorld);
          const [front, right] = [[0, 0, 1], [1, 0, 0]].map((way) => new THREE.Vector3(...way).transformDirection(inWorld));
          if (firstHit(near, along, front) < max.z - min.z || firstHit(near, across, right) < max.x - min.x) faults.push(`${name}: ${bench.kind} at ${middle.toArray().map((v) => v.toFixed(1))} has a fence or a gate through it`);
        }
      }
      const inverse = bench.matrix.clone().invert();
      for (const other of benches) {
        if (other === bench) continue;
        const p = new THREE.Vector3().setFromMatrixPosition(other.matrix).applyMatrix4(inverse);
        const far = BOXES[other.kind].max;
        if (Math.abs(p.x) < max.x + far.x && Math.abs(p.z) < max.z + Math.max(far.z, 0.3) && Math.abs(p.y) < 2) faults.push(`${name}: two benches at ${middle.toArray().map((v) => v.toFixed(1))}`);
      }
    }
  }
  assert.deepEqual([...new Set(faults)], []);
});

test('no notice stands on the platform: they hang on walls and piers', () => {
  assert.deepEqual(PLACES.kinds.filter((kind) => kind.startsWith('stand_')), []);
});

test('the brick wall benches of 12th and 19th St are about 3 m long, as in the photos', () => {
  for (const kind of ['bench_brick', 'bench_brick_blue']) assert.ok(Math.abs(BOXES[kind].max.x - BOXES[kind].min.x - 3.09) < 0.1, kind);
});

test('the game draws what the list names', () => {
  for (const kind of PLACES.kinds) assert.ok(BOXES[kind], `${kind} is not in dressing.glb`);
  assert.match(readFileSync(new URL('../src/game.js', import.meta.url), 'utf8'), /stationDressing\??\.update\(/);
});

test('every pigeon knows where it may walk, and the bird is light and carries the weights it moves by', () => {
  for (const [key, { things }] of Object.entries(PLACES.stations)) {
    const birds = things.flatMap(([kind], k) => (PLACES.kinds[kind].startsWith('pigeon') ? [k] : []));
    assert.deepEqual((WALKS.stations[key] ?? []).map(([thing]) => thing), birds, `${key}: run pipeline/pigeon_walks.py after place_dressing.py`);
  }
  const { json } = readGlb(new URL('../../assets/sf/pigeon.glb', import.meta.url));
  const [part] = json.meshes[0].primitives;
  for (const name of ['POSITION', 'NORMAL', 'COLOR_0', 'TEXCOORD_0', 'TEXCOORD_1']) assert.ok(name in part.attributes, `pigeon.glb has no ${name}`);
  assert.ok(json.accessors[part.indices].count / 3 < BIRD_MOST_TRIANGLES);
});

test('somebody at the yellow strip sees each bench', () => {
  const faults = [];
  for (const [key, placed] of Object.entries(PLACES.stations).filter(([name]) => !name.endsWith(OTHER))) {
    const [{ name, at, things }] = dressedStations({ kinds: PLACES.kinds, stations: { [key]: placed } });
    const benches = things.filter(({ kind }) => kind.startsWith('bench_'));
    if (!benches.length) continue;
    const { triangles } = readStation(new URL(`../../assets/sf/stations/${fileOf[name]}`, import.meta.url));
    const { platform } = keepClear(key.replace(ACROSS, ''));
    for (const { kind, matrix } of benches) {
      const bench = new THREE.Vector3().setFromMatrixPosition(matrix).add(at);
      const { l, rail } = onTrack(bench, key);
      const far = platform.kind !== 'side' && l > platform.centre;
      const way = new THREE.Vector3(rail[0] - bench.x, 0, rail[2] - bench.z).normalize().multiplyScalar(far ? -1 : 1);
      const toStrip = (far ? 2 * platform.centre - l : l) - platform.strip;
      const eye = bench.clone().addScaledVector(way, toStrip).setY(bench.y + 0.8);
      const hit = firstHit(nearTo(triangles, bench, toStrip + 1), eye, way.clone().negate());
      if (hit < toStrip) faults.push(`${key}: ${kind} at l ${l.toFixed(2)}, something ${hit.toFixed(2)} m from the strip hides it`);
    }
  }
  assert.deepEqual(faults, []);
});

test('a bench with a back has it to the wall, not to the track', () => {
  const faults = [];
  for (const { name, at, things } of stations) {
    const benches = things.filter(({ kind }) => kind === 'bench_back' || kind === 'bench_slat');
    if (!benches.length) continue;
    const { triangles } = readStation(new URL(`../../assets/sf/stations/${fileOf[name]}`, import.meta.url));
    for (const { kind, matrix } of benches) {
      const middle = new THREE.Vector3().setFromMatrixPosition(matrix).add(at);
      const eye = middle.clone().setY(middle.y + 0.6);
      const near = nearTo(triangles, middle, 6);
      const front = new THREE.Vector3(0, 0, 1).transformDirection(matrix);
      if (firstHit(near, eye, front.clone().negate()) >= firstHit(near, eye, front)) faults.push(`${name}: ${kind} at ${middle.toArray().map((v) => v.toFixed(1))}`);
    }
  }
  assert.deepEqual(faults, []);
});
