// How far ahead of the train the opening move starts at each Red Line station, both ways (src/views/opening.js),
// measured in the models. It tries AHEAD_M in turn, and the first that fits goes into src/views/openingRoom.js,
// which the game reads; a station where none fits has no opening. A start fits when
//   - the camera has ROOM_M free all along its path until it is in the cab (OPEN_ROOM_M over the first START_M in the
//     open air): the train itself is not among the models, and the path keeps in front of it until it reaches the
//     operator's windshield,
//   - nothing stands between the start and the front of the lead car, which it looks at,
//   - under a roof every part of the first picture meets a model within UNDER_M (no void past the end of the models),
//     and in the open air whatever looks down meets the ground within OPEN_M,
//   - and across the middle of the first picture nothing stands within NEAR_M of the lens.
// It also prints the nearest thing across the middle of the picture as the view turns, which is not held against it:
// in a tunnel, looking sideways shows its wall.
// The rays meet the stations' small things too (assets/sf/dressing.json: stands, bins, cabinets), as boxes; floor marks
// and pigeons are left out.
//   node scripts/opening-room.mjs   (in sim/, a few minutes; prints every station and why)
import { writeFileSync } from 'node:fs';
import * as THREE from 'three';
import { eachTriangle, readGlb } from './clearance.mjs';
import { ASSETS, json, roomRound } from './room-round.mjs';
import { LINES } from './intrusions.mjs';
import { AUDIO, CAB, CAR } from '../src/config.js';
import { noseDirection } from '../src/consist.js';
import { openStretches } from '../src/environment.js';
import { createSpaces } from '../src/outsideView.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { OPENING, inCab, pathFrom, poseAt } from '../src/views/opening.js';
import { createPlaces } from '../src/views/places.js';

const AHEAD_M = [12, 10, 8]; // about half a car length or less ("start closer to the train")
const STEP_P = 0.004; // between the places measured along the path, as a share of it (under 0.12 m at 24 m)
const REACH_M = 3;
const ROOM_M = 0.5;
const OPEN_ROOM_M = 1; // in the open air a start skimming a wall fills half the picture with it (Colma)
const START_M = 2; // OPEN_ROOM_M holds over this much of the path from its start, the first picture; after it ROOM_M
// is room enough, as under a roof (a handrail 0.8 m beside SFO's eye line as the camera comes in)
const SIGHT_SHORT_M = 1; // the line to the front of the train may end this short of it
const UNDER_M = 150;
const OPEN_M = 400;
const NEAR_M = 3;
// Starts counted as under a roof where the picture's rays that meet no model go out to the sky, which is drawn there:
// looked at in a film of the move, so the void rule does not hold them back.
const SKY_SEEN = {
  'Balboa Park north': 'the canopy leaves the sky open over the tracks (film of 2026-12-21)',
};
const TURNING = [0.3, 0.45, 0.6, 0.75]; // shares of the path where the turning view is looked along, for the print
const TURNING_FAR_M = 30;
const OPEN_SKY = [-55, 5]; // open sky over this much track, from the front of the train, makes a start in the open air
const ASPECT = 16 / 9;
const GRID = [[-0.9, 0, 0.9], [-0.9, -0.45, 0, 0.45, 0.9]]; // across the picture, as shares of its half height and half width
const AHEAD = [Math.PI, 0]; // the cab view looking straight ahead, as [yaw, pitch]

/** The camera at `p` of the path, in the world: where it is, and its picture's rays. */
function pictureAt(path, p, rig) {
  const { place, yaw, pitch, lensDeg } = poseAt(p, path, CAR.eye, AHEAD, CAB.fovDeg);
  const turn = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, yaw, 0, 'YXZ'));
  turn.premultiply(rig.getWorldQuaternion(new THREE.Quaternion()));
  const tall = Math.tan(THREE.MathUtils.degToRad(lensDeg) / 2);
  const rays = GRID[0].flatMap((up) => GRID[1].map((across) => ({ middle: up === 0, d: new THREE.Vector3(across * tall * ASPECT, up * tall, -1).normalize().applyQuaternion(turn) })));
  return { from: rig.localToWorld(new THREE.Vector3(...place)), rays };
}

/**
 * How far each ray goes before it meets a model (terrain too), or Infinity within its `far`.
 * @param {{o: THREE.Vector3, d: THREE.Vector3, far: number}[]} rays
 */
async function firstHits(rays) {
  const CELL_M = 8;
  const SAMPLE_M = 2; // along each ray; every point of it is within 1 m of a sample, so triangles are padded by 1 m
  const cellOf = (x, y, z) => ((x + 32768) * 65536 + z + 32768) * 256 + y + 128;
  const cell = (v) => Math.floor(v / CELL_M);
  const cells = new Map();
  rays.forEach(({ o, d, far }, i) => {
    for (let m = 0; m <= far + SAMPLE_M; m += SAMPLE_M) {
      const key = cellOf(cell(o.x + d.x * m), cell(o.y + d.y * m), cell(o.z + d.z * m));
      const list = cells.get(key);
      if (!list) cells.set(key, [i]);
      else if (list.at(-1) !== i) list.push(i);
    }
  });
  const hit = new Float64Array(rays.length).fill(Infinity);
  const seen = new Int32Array(rays.length).fill(-1);
  const ray = new THREE.Ray();
  const [a, b, c, out] = [0, 0, 0, 0].map(() => new THREE.Vector3());
  let count = 0;
  const meet = (pa, pb, pc) => {
    count += 1;
    const lo = [0, 1, 2].map((k) => cell(Math.min(pa[k], pb[k], pc[k]) - 1));
    const hi = [0, 1, 2].map((k) => cell(Math.max(pa[k], pb[k], pc[k]) + 1));
    let set = false;
    for (let x = lo[0]; x <= hi[0]; x++) for (let z = lo[2]; z <= hi[2]; z++) for (let y = lo[1]; y <= hi[1]; y++) {
      const list = cells.get(cellOf(x, y, z));
      if (!list) continue;
      if (!set) {
        a.fromArray(pa);
        b.fromArray(pb);
        c.fromArray(pc);
        set = true;
      }
      for (const i of list) {
        if (seen[i] === count) continue;
        seen[i] = count;
        ray.set(rays[i].o, rays[i].d);
        if (!ray.intersectTriangle(a, b, c, false, out)) continue;
        const m = out.distanceTo(rays[i].o);
        if (m <= rays[i].far && m < hit[i]) hit[i] = m;
      }
    }
  };
  const index = await json('sf/models.json');
  for (const { url } of index.models.filter((m) => !m.url.includes('far_') && (!m.route || m.route === 'red'))) {
    eachTriangle(readGlb(new URL(url, ASSETS)), meet, { instanced: true });
  }
  for (const [a0, b0, c0] of dressingTriangles(await json('sf/dressing.json'))) meet(a0, b0, c0);
  return hit;
}

/** The boxes of the stations' small things, as triangles in the world. */
function dressingTriangles({ kinds, stations }) {
  const glb = readGlb(new URL('sf/dressing.glb', ASSETS));
  const boxes = Object.fromEntries(glb.json.nodes.filter(({ mesh }) => mesh != null).map(({ name, mesh }) => {
    const { min, max } = glb.json.accessors[glb.json.meshes[mesh].primitives[0].attributes.POSITION];
    return [name, [min, max]];
  }));
  const FACES = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];
  const out = [];
  for (const { at, things } of Object.values(stations)) {
    for (const [kind, x, y, z, qx, qy, qz, qw, size, tall] of things) {
      const box = boxes[kinds[kind]];
      if (!box || /^(mark_|pigeon)/.test(kinds[kind])) continue;
      const matrix = new THREE.Matrix4().compose(new THREE.Vector3(x + at[0], y + at[1], z + at[2]), new THREE.Quaternion(qx, qy, qz, qw).normalize(), new THREE.Vector3(size, size * tall, size));
      const corners = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => new THREE.Vector3(box[i & 1][0], box[(i >> 1) & 1][1], box[(i >> 2) & 1][2]).applyMatrix4(matrix).toArray());
      for (const [p, q, r, t] of FACES) out.push([corners[p], corners[q], corners[r]], [corners[p], corners[r], corners[t]]);
    }
  }
  return out;
}


const places = [];
const rays = [];
const starts = [];
for (const centerline of LINES.find((line) => line.route === 'red').centerlines) {
  const data = await loadChained(`/sf/${centerline}`, json);
  const track = createTrack(data);
  const way = track.modelDir < 0 ? 'south' : 'north'; // as cameras.js names it
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const spaces = createSpaces(sections, openStretches(sections, data), track.stations, [track.start, track.length]);
  const stops = createPlaces(track, data);
  for (const station of track.stations) {
    const s = track.departurePoint(station); // where a trip starts: at SFO the train has turned round
    const under = !spaces.sky.some(([a, b]) => a < s + OPEN_SKY[0] && b > s + OPEN_SKY[1]);
    const rig = new THREE.Object3D(); // posed as car.js placeOnTrack poses the lead car
    rig.position.fromArray(track.at(s, [0, 0, 0]));
    rig.lookAt(new THREE.Vector3().fromArray(noseDirection(track, s, CAR.headingSpanM)).add(rig.position));
    rig.updateMatrixWorld();
    for (const aheadM of AHEAD_M) {
      const path = pathFrom(aheadM);
      const start = { key: `${station.name} ${way}`, aheadM, under, first: places.length, rays: rays.length };
      for (let p = 0; p <= 1; p += STEP_P) {
        const { place } = poseAt(p, path, CAR.eye, AHEAD, CAB.fovDeg);
        if (inCab(place)) break;
        places.push({ local: place.map((v) => Number(v.toFixed(2))), world: rig.localToWorld(new THREE.Vector3(...place)) });
      }
      start.last = places.length;
      const first = pictureAt(path, 0, rig);
      const front = rig.localToWorld(new THREE.Vector3(...OPENING.look));
      rays.push({ o: first.from, d: front.clone().sub(first.from).normalize(), far: first.from.distanceTo(front) - SIGHT_SHORT_M, sight: true });
      for (const { middle, d } of first.rays) {
        if (under) rays.push({ o: first.from, d, far: UNDER_M, mustHit: true, middle });
        else if (d.y < -0.05) rays.push({ o: first.from, d, far: OPEN_M, mustHit: true, middle });
        else if (middle) rays.push({ o: first.from, d, far: NEAR_M, middle });
      }
      start.firstEnd = rays.length;
      for (const p of TURNING) {
        const turning = pictureAt(path, p, rig);
        for (const { middle, d } of turning.rays) if (middle) rays.push({ o: turning.from, d, far: TURNING_FAR_M });
      }
      start.raysEnd = rays.length;
      starts.push(start);
    }
  }
}
const { room, what } = await roomRound(Float32Array.from(places.flatMap(({ world }) => world.toArray())), REACH_M);
const hits = await firstHits(rays);
const table = {};
const lines = [];
for (const start of starts) {
  const need = (i) => (start.under || places[i].local[2] < start.aheadM - START_M ? ROOM_M : OPEN_ROOM_M);
  let least = start.first;
  for (let i = start.first; i < start.last; i++) if (room[i] - need(i) < room[least] - need(least)) least = i;
  const roomy = room[least] >= need(least);
  const mine = rays.slice(start.rays, start.firstEnd).map((ray, k) => ({ ...ray, hit: hits[start.rays + k] }));
  const blocked = mine.find(({ sight, hit }) => sight && hit !== Infinity);
  const empty = mine.filter(({ mustHit, hit }) => mustHit && hit === Infinity).length;
  const near = mine.filter(({ middle, hit }) => middle && hit < NEAR_M).map(({ hit }) => hit);
  const turning = Math.min(...hits.slice(start.firstEnd, start.raysEnd));
  const ok = roomy && !blocked && (!empty || start.key in SKY_SEEN) && !near.length;
  if (ok && !(start.key in table)) table[start.key] = start.aheadM;
  const why = [
    `${room[least].toFixed(2)} m free at ${places[least].local.join(', ')}: ${what(least)}`,
    blocked ? `the front hidden ${blocked.hit.toFixed(1)} m out of ${(blocked.far + SIGHT_SHORT_M).toFixed(1)}` : 'the front in view',
    empty ? `${empty} of ${mine.filter(({ mustHit }) => mustHit).length} picture rays meet nothing${start.key in SKY_SEEN ? `, the sky: ${SKY_SEEN[start.key]}` : ''}` : 'no void',
    near.length ? `something ${Math.min(...near).toFixed(1)} m before the lens` : 'nothing close',
    `turning, the nearest thing ahead ${turning === Infinity ? `past ${TURNING_FAR_M}` : turning.toFixed(1)} m`,
  ].join('; ');
  lines.push(`${ok ? 'yes' : 'no '}  ${start.key}  ${start.aheadM} m${start.under ? ' (under a roof)' : ''}  ${why}`);
}
console.log(lines.join('\n'));
const keys = [...new Set(starts.map(({ key }) => key))];
console.log(`${Object.keys(table).length} of ${keys.length} have room; none at ${keys.filter((key) => !(key in table)).join(', ') || 'no station'}`);
const body = Object.entries(table).map(([key, metres]) => `  ${JSON.stringify(key)}: ${metres},`).join('\n');
writeFileSync(new URL('../src/views/openingRoom.js', import.meta.url), `// Written by scripts/opening-room.mjs: how far ahead of the train the opening move starts at each station, in
// metres, by the way the train faces. A station missing here has no opening. Run the script again after a station's
// model or the move changes.
export const AHEAD_AT = {
${body}
};
`);
