// Where do lift, stair and other tall blocks stand on and beside each Red Line platform? A headlight's light would
// otherwise go through them: no light casts a shadow, and the walls of src/tubeWallsData.js are only the long ones beside a
// track. Every metre along each platform, and 40 m past its ends, it looks to both sides at three heights through the station
// models, sees every face out to 14 m (so a block across the island is seen from both tracks) and writes the solid stretches
// that stand at all three heights to src/tubeBlocksData.js. Run again when a station changes:
//   node scripts/tube-blocks.mjs [out.js]
import { readFileSync, writeFileSync } from 'node:fs';
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { createTrack, loadChained } from '../src/track.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { eachTriangle, readGlb } from './clearance.mjs';

if (process.argv[2]?.startsWith('-')) {
  console.log('usage: node scripts/tube-blocks.mjs [out.js]   (default: src/tubeBlocksData.js)');
  process.exit(process.argv[2] === '--help' ? 0 : 2);
}
const ASSETS = new URL('../../assets/', import.meta.url);
const CENTERLINES = ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']; // NORTH and SOUTH, as tube-walls.mjs
const HEIGHTS_M = [1.5, 2, 2.6]; // over the rail, as tube-walls.mjs: a block stands at all three, a bench or a railing does not
const FAR_M = 14; // beyond the other track's far wall at the widest stations
const PAST_ENDS_M = 40;
const STEP_M = 0.02;
const NEAR_M = [3.2, 9]; // nearer is the track's own tube wall (tube-walls.mjs); further, behind the other track
const THICK_M = 0.6; // thinner are signs, glass and the back wall's pilasters
const LONG_M = [1.5, 40]; // shorter are columns; longer are walls
const SAME_M = 0.5; // a face this close to the one a metre before is the same block
const json = async (url) => JSON.parse(readFileSync(new URL(url.replace(/^\//, ''), ASSETS)));
const median = (list) => [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];

const ways = [];
for (const centerline of CENTERLINES) {
  const track = createTrack(await loadChained(`/sf/${centerline}`, json));
  const points = createTrackPoints(track);
  const places = [];
  for (const station of track.stations) {
    const [from, to] = [station.s_platform_start, station.s_platform_end].sort((a, b) => a - b);
    for (let s = Math.ceil(from - PAST_ENDS_M); s <= to + PAST_ENDS_M; s++) {
      const eyes = HEIGHTS_M.map((h) => points.at(s, [0, 0, h], new THREE.Vector3()));
      places.push({ s, eyes, left: points.left.clone(), faces: Array.from({ length: 2 * HEIGHTS_M.length }, () => []) });
    }
  }
  ways.push(places);
}

// Every face each side ray meets: [metres, +1 where it faces the track (into something), -1 where it faces away (out of it)].
const ray = new THREE.Ray();
const toSide = new THREE.Vector3();
for (const { url, kind, route } of (await json('sf/models.json')).models) {
  if (!(kind === 'station' || url.startsWith('sf/stations/')) || (route && route !== 'red')) continue; // open-air ones are above_ground
  const corners = [];
  eachTriangle(readGlb(new URL(url, ASSETS)), (a, b, c) => corners.push(...a, ...b, ...c), { instanced: true });
  if (!corners.length) continue;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(corners), 3));
  geometry.computeBoundingBox();
  const box = geometry.boundingBox.clone().expandByScalar(FAR_M);
  const near = ways.flat().filter(({ eyes }) => box.containsPoint(eyes[0]));
  if (!near.length) continue;
  const tree = new MeshBVH(geometry, { indirect: true });
  for (const { eyes, left, faces } of near) for (let k = 0; k < faces.length; k++) {
    toSide.copy(left).multiplyScalar(k < HEIGHTS_M.length ? 1 : -1);
    ray.set(eyes[k % HEIGHTS_M.length], toSide);
    for (let at = 0, hit; (hit = tree.raycastFirst(ray, THREE.DoubleSide, at, FAR_M)); at = hit.distance + STEP_M) {
      faces[k].push([hit.distance, hit.face.normal.dot(toSide) < 0 ? 1 : -1]);
    }
  }
}

/** The solid stretches along one side ray: from a face looking at the track to the next one looking away. */
function solid(faces) {
  const spans = [];
  let into = null;
  for (const [d, facing] of [...faces].sort((a, b) => a[0] - b[0])) {
    if (facing > 0) into = d;
    else if (into !== null) spans.push([into, d]), (into = null);
  }
  return spans;
}

/** What stands solid at every height on one side of a place: [near, far] in metres from the track's middle. */
function tall(faces, side) {
  const [first, ...rest] = [0, 1, 2].map((h) => solid(faces[side * HEIGHTS_M.length + h]));
  const found = [];
  for (let [near, far] of first) {
    for (const spans of rest) {
      const met = spans.filter(([a, b]) => a < far && b > near);
      if (!met.length) { far = near; break; }
      near = Math.max(near, Math.min(...met.map(([a]) => a)));
      far = Math.min(far, Math.max(...met.map(([, b]) => b)));
    }
    if (far - near >= THICK_M && near >= NEAR_M[0] && near <= NEAR_M[1]) found.push([near, far]);
  }
  return found;
}

/** The blocks on one side of a track: [from s, to s, near, far], following each solid stretch from metre to metre. */
function blocks(places, side) {
  const done = [];
  let open = [];
  for (const { s, faces } of places) {
    const next = [];
    for (const [near, far] of tall(faces, side)) {
      const run = open.find((r) => r.to === s - 1 && Math.abs(r.near.at(-1) - near) < SAME_M) ?? { from: s, near: [], far: [] };
      open = open.filter((r) => r !== run);
      run.to = s;
      run.near.push(near);
      run.far.push(far);
      next.push(run);
    }
    done.push(...open);
    open = next;
  }
  done.push(...open);
  return done
    .filter(({ from, to }) => to - from + 1 >= LONG_M[0] && to - from + 1 <= LONG_M[1])
    .map(({ from, to, near, far }) => [from - 0.5, to + 0.5, +median(near).toFixed(2), +median(far).toFixed(2)]);
}

/** Both sides as one list in order along the track, the sides told apart by sign: [from s, to s, from, to metres to the left]. */
const listOf = (places) => [
  ...blocks(places, 0).map(([from, to, near, far]) => [from, to, near, far]),
  ...blocks(places, 1).map(([from, to, near, far]) => [from, to, -far, -near]),
].sort((a, b) => a[0] - b[0]);

const text = ways.map((places, w) => `export const ${['NORTH', 'SOUTH'][w]} = [
${listOf(places).map((block) => `  [${block.join(', ')}],\n`).join('')}];
`).join('\n');
writeFileSync(process.argv[2] ?? new URL('../src/tubeBlocksData.js', import.meta.url), `// Made by scripts/tube-blocks.mjs: the lift, stair and other tall blocks on and beside each Red Line platform, seen from the track
// a train runs on NORTH (to Richmond) or SOUTH (to Millbrae): [from s, to s, from, to metres to the left of the track's middle],
// s along that track; a block on the right has both numbers below zero.
${text}`);
