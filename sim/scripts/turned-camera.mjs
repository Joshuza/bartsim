// Rides Outside along the whole Red Line, both ways, with the camera turned to several angles as a player might leave it, and lists where
// the train is out of sight for long: behind a bank, a wall or a row of houses that src/views/longWalls.js has no entry for.
//   node scripts/turned-camera.mjs [SECONDS]     stretches as long as this or longer, 4 unless given; about 25 s, in four processes
import * as THREE from 'three';
import { createCameras } from '../test/cameraStage.js';
import { TRAIN } from '../src/config.js';
import { nearestTrackS } from '../src/outsideView.js';
import { createEye, inParts, LEAD_M, partOf, worldFor } from './train-in-sight.mjs';

const HZ = 20;
const LOOK_EVERY = 5; // frames
const CRUISE = 0.96; // of the speed limit
const TURNS = [0, 65, 120, 180, 230, 290]; // degrees from the usual angle, over the left side and round
const TILTS = [0, 20]; // and up
const LEAST = 2; // the train is in sight when this many places along it are
const TOGETHER_M = 40;
const HEIGHT_PX = 900;

function ride({ data, track, sections, points }, world, turn, tilt, [from, to]) {
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: HEIGHT_PX });
  const cameras = createCameras(canvas, track, sections, data, { now: () => t, calm: () => false });
  const { camera } = cameras;
  camera.aspect = 1.6;
  camera.updateProjectionMatrix();
  cameras.keepOver(() => [world.ground]);
  const placesSeen = createEye({ track, points }, world.solid);
  const first = Math.max(from - LEAD_M, track.start + TRAIN.lengthM + 5);
  cameras.update(first);
  cameras.show('outside');
  cameras.update(first);
  cameras.look((turn / 360) * HEIGHT_PX, (tilt / 360) * HEIGHT_PX);
  const gone = [];
  const eye = new THREE.Vector3();
  let frame = 0;
  for (let s = first; s < Math.min(to, track.length - 5); frame++) {
    s += (CRUISE * track.limitAt(s)) / HZ;
    t += 1 / HZ;
    cameras.update(s);
    if (s < from || frame % LOOK_EVERY || Number(canvas.style.opacity || 1) < 0.5 || placesSeen(camera, s) >= LEAST) continue;
    eye.copy(camera.position);
    const beside = nearestTrackS(track, eye, s - TRAIN.lengthM / 2, 400);
    const [left, up] = points.off(eye, beside);
    const last = gone.at(-1);
    const run = last && s - last.to < TOGETHER_M ? last : null;
    if (!run) gone.push({ from: s, to: s, eye0: beside, eye1: beside, left, up, seconds: LOOK_EVERY / HZ });
    else Object.assign(run, { to: s, eye0: Math.min(run.eye0, beside), eye1: Math.max(run.eye1, beside), seconds: run.seconds + LOOK_EVERY / HZ });
  }
  return gone;
}

if (process.argv.length > 3) {
  const [m0, m1] = process.argv.slice(2).map(Number);
  const { lines, world } = await worldFor(m0, m1);
  const found = [];
  for (const [way, line] of Object.entries(lines)) {
    const range = partOf(line, m0, m1);
    if (range) for (const turn of TURNS) for (const tilt of TILTS) for (const run of ride(line, world, turn, tilt, range)) found.push({ way, turn, tilt, ...run });
  }
  console.log(JSON.stringify(found));
  process.exit(0);
}
const least = Number(process.argv[2] ?? 4);
const found = (await inParts(import.meta.url)).filter(({ seconds }) => seconds >= least).sort((p, q) => p.way.localeCompare(q.way) || p.eye0 - q.eye0);
for (const { way, turn, tilt, seconds, eye0, eye1, left, up } of found) console.log(`${way} ${eye0.toFixed(0)} to ${eye1.toFixed(0)}  ${left > 0 ? 'left' : 'right'} ${Math.abs(left).toFixed(1)}, up ${up.toFixed(1)}  ${seconds.toFixed(1)} s  turned ${turn}, tilted ${tilt}`);
console.log(`${found.length} stretches of ${least} s or more`);
