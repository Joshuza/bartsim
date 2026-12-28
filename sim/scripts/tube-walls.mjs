// Where does a solid wall stand close beside each Red Line track? Every metre it looks to both sides, at three heights
// over the platform, through the tunnel and station models, and writes the long walls to src/tubeWallsData.js, which keeps a
// train's headlight in its own tube (src/tubeWalls.js). Run again when a tunnel or a station's end changes:
//   node scripts/tube-walls.mjs [out.js]
import { readFileSync, writeFileSync } from 'node:fs';
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { createTrack, loadChained } from '../src/track.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES } from './intrusions.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const HEIGHTS_M = [1.5, 2, 2.6]; // over the rail: above a platform's floor (about 1 m), under a tunnel's roof
const FAR_M = 7;
const TUBE_M = 3.6; // a tube's own wall is nearer than this; a station's columns stand at 3.7 m and more
const WIDER_M = 5.3; // end rooms and wider stretches that go on from a tube's wall count too, up to here
const PIECE_M = 3; // if they are at least this long
const WALL_M = 20; // shorter ones are columns, stairs and lifts
const GAP_M = 4; // and shorter gaps are doors and niches
const json = async (url) => JSON.parse(readFileSync(new URL(url.replace(/^\//, ''), ASSETS)));
const sorted = (list) => [...list].sort((a, b) => a - b);
const median = (list) => sorted(list)[Math.floor(list.length / 2)];

const ways = [];
for (const centerline of LINES.find((line) => line.route === 'red').centerlines) {
  const track = createTrack(await loadChained(`/sf/${centerline}`, json));
  const points = createTrackPoints(track);
  const places = [];
  for (let s = Math.ceil(track.start) + 1; s < track.length - 1; s++) {
    const eyes = HEIGHTS_M.map((h) => points.at(s, [0, 0, h], new THREE.Vector3()));
    places.push({ s, eyes, left: points.left.clone(), far: new Float32Array(2 * HEIGHTS_M.length).fill(FAR_M) });
  }
  ways.push(places);
}

const ray = new THREE.Ray();
const toSide = new THREE.Vector3();
for (const { url, kind, route } of (await json('sf/models.json')).models) {
  if (!['station', 'tunnel'].includes(kind) || (route && route !== 'red')) continue;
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
  for (const { eyes, left, far } of near) for (let k = 0; k < far.length; k++) {
    toSide.copy(left).multiplyScalar(k < HEIGHTS_M.length ? 1 : -1);
    ray.set(eyes[k % HEIGHTS_M.length], toSide);
    far[k] = tree.raycastFirst(ray, THREE.DoubleSide, 0, far[k])?.distance ?? far[k];
  }
}

/** The long walls on one side of a track: [from s, to s, metres from the track's middle]. */
function walls(places, side) {
  const free = places.map(({ far }) => median(far.slice(side * HEIGHTS_M.length, (side + 1) * HEIGHTS_M.length)));
  const about = (i, reach) => median(free.slice(Math.max(0, i - reach), i + reach + 1));
  const runs = [];
  for (let i = 0; i < places.length; i++) {
    if (about(i, 2) >= TUBE_M) continue;
    const last = runs.at(-1);
    if (last && i - last[1] <= GAP_M) last[1] = i;
    else runs.push([i, i]);
  }
  const wall = ([i, j], most) => {
    const wide = sorted(Array.from({ length: j - i + 1 }, (_, k) => median(free.slice(Math.max(i, i + k - 7), Math.min(j, i + k + 7) + 1))));
    return [places[i].s, places[j].s, +Math.min(most, wide[Math.floor(wide.length * 0.95)]).toFixed(2)];
  };
  const kept = runs.filter(([i, j]) => j - i >= WALL_M);
  /** Where the wall goes on, wider, from place i the way `step`; it stops at the next tube. */
  const goesOn = (i, step) => {
    let k = i;
    while (about(k + step, 1) < WIDER_M && places[k + step] && !kept.some(([from, to]) => k + step >= from && k + step <= to)) k += step;
    return k;
  };
  const all = [];
  for (const [i, j] of kept) {
    const before = goesOn(i, -1);
    if (i - before >= PIECE_M && before > (all.at(-1)?.[3] ?? -1)) all.push([...wall([before, i - 1], WIDER_M), i - 1]);
    all.push([...wall([i, j], TUBE_M), j]);
    const after = goesOn(j, 1);
    if (after - j >= PIECE_M) all.push([...wall([j + 1, after], WIDER_M), after]);
  }
  return all.map((run) => run.slice(0, 3));
}

const text = ways.map((places, w) => `export const ${['NORTH', 'SOUTH'][w]} = [${[0, 1].map((side) => `
  [ // on the ${['left', 'right'][side]}
${walls(places, side).map((run) => `    [${run.join(', ')}],\n`).join('')}  ],`).join('')}
];
`).join('\n');
writeFileSync(process.argv[2] ?? new URL('../src/tubeWallsData.js', import.meta.url), `// Made by scripts/tube-walls.mjs: the walls close beside each Red Line track, on the left and the right of a train that runs
// NORTH (to Richmond) or SOUTH (to Millbrae): [from s, to s, metres from the track's middle], s along that track.
${text}`);
