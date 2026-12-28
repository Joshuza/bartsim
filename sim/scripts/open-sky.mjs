// Where is the sky open over or beside the Red Line's track? From just over the train's roof it looks up and to both
// sides, across the track, through every model the game draws there: ground, tunnels, stations, streets and buildings.
// Prints the stretches. Run: node scripts/open-sky.mjs [out.json]
import { readFileSync, writeFileSync } from 'node:fs';
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { createTrack, loadChained } from '../src/track.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LINES } from './intrusions.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const STEP_M = 5;
const EYE_M = 3.9; // over the rail; the roof is at 3.31
const FAR_M = 80;
const ANGLES = Array.from({ length: 17 }, (_, i) => ((i - 8) * 10 * Math.PI) / 180); // from straight up: 80 degrees to each side
// A tree is no roof. "street" is not a tree: plain /tree/ dropped every street, road and outer skin named *street*.
const LEAVES = /(?<!s)tree|leaf|leaves|foliage|bush|shrub|plant|palm|canop(y|ies)_?(oak|pine)/i;
const json = async (url) => JSON.parse(readFileSync(new URL(url.replace(/^\//, ''), ASSETS)));

const places = [];
for (const centerline of LINES.find((line) => line.route === 'red').centerlines) {
  const track = createTrack(await loadChained(`/sf/${centerline}`, json));
  const points = createTrackPoints(track);
  for (let s = Math.ceil(track.start) + 1; s < track.length - 1; s += STEP_M) {
    const eye = points.at(s, [0, 0, EYE_M], new THREE.Vector3());
    const rays = ANGLES.map((a) => points.at(s, [0, Math.sin(a), EYE_M + Math.cos(a)], new THREE.Vector3()).sub(eye).normalize());
    places.push({ way: track.modelDir < 0 ? 'south' : 'north', s: Math.round(s), m: Math.round(track.modelS(s)), eye, rays, hit: ANGLES.map(() => ''), far: ANGLES.map(() => Infinity) });
  }
}
console.log(places.length, 'places');

const ray = new THREE.Ray();
for (const { url, kind, route } of (await json('sf/models.json')).models) {
  if (url.includes('far_') || (route && route !== 'red')) continue;
  const corners = [];
  const names = [];
  eachTriangle(readGlb(new URL(url, ASSETS)), (a, b, c, name) => {
    if (LEAVES.test(name)) return;
    corners.push(...a, ...b, ...c);
    names.push(name);
  }, { instanced: true });
  if (!names.length) continue;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(corners), 3));
  geometry.computeBoundingBox();
  const box = geometry.boundingBox.clone().expandByScalar(FAR_M);
  const near = places.filter(({ eye }) => box.containsPoint(eye));
  if (!near.length) continue;
  const tree = new MeshBVH(geometry, { indirect: true });
  for (const place of near) place.rays.forEach((way, i) => {
    ray.set(place.eye, way);
    const found = tree.raycastFirst(ray, THREE.DoubleSide, 0, Math.min(FAR_M, place.far[i]));
    if (!found) return;
    place.far[i] = found.distance;
    place.hit[i] = `${kind}/${url.split('/').pop()}/${names[found.faceIndex]}`;
  });
}
const row = ({ way, s, m, hit, far }) => ({ way, s, m, free: hit.filter((h) => !h).length, hit: hit.map((h, i) => (h ? `${h} ${far[i].toFixed(0)}` : '')) });
const rows = places.map(row);
if (process.argv[2]) writeFileSync(process.argv[2], JSON.stringify(rows));
for (const way of ['north', 'south']) {
  let run = null;
  for (const { s, free } of [...rows.filter((r) => r.way === way), { s: NaN, free: -1 }]) {
    const open = free > 0;
    if (run && open === run.open && free >= 0) { run.to = s; run.least = Math.min(run.least, free); run.most = Math.max(run.most, free); continue; }
    if (run) console.log(way, run.from, 'to', run.to, run.open ? `open, ${run.least} to ${run.most} of ${ANGLES.length} rays free` : 'covered');
    run = { open, from: s, to: s, least: free, most: free };
  }
}
