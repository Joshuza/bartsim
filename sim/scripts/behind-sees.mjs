// How far down the line Trackside's view from behind keeps the train in sight, for the places in views/anglesTable.js where a bend, a wall
// or a bridge hides it before the view would move on by itself. Written to src/views/behindTable.js.
//   node scripts/behind-sees.mjs        about half a minute, in four processes; run it again after scripts/camera-angles.mjs
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { setCars, TRAIN } from '../src/config.js';
import { ANGLES } from '../src/views/anglesTable.js';
import { createAngles } from '../src/views/angles.js';
import { TAIL_M } from '../src/views/trackside.js';
import { createEye, inParts, partOf, worldFor } from './train-in-sight.mjs';

const EVERY_M = 5;
const LEAST = { places: 2, size: 0.01 }; // so much of the train shows; the long lens (trackside.js) makes it far bigger than here
const CARS = 3; // the shortest train: a long one may still show its front
const LOOKS_M = 5; // along the train from its rear, as trackside.js aims once it is past

/** [direction, place, metres] between these two metres of the line. */
async function seenIn(m0, m1) {
  const { lines, world } = await worldFor(m0, m1);
  setCars(CARS);
  const out = [];
  for (const [way, line] of Object.entries(lines)) {
    const range = partOf(line, m0, m1);
    if (!range) continue;
    const angles = createAngles(line.track, ANGLES, {});
    const placesSeen = createEye(line, world.solid, LEAST.size, world.leaves);
    const camera = new THREE.PerspectiveCamera(40, 1.6, 0.1, 5000);
    const aim = new THREE.Vector3();
    const done = new Set();
    for (let s = range[0]; s < range[1]; s += ANGLES.every / 2) {
      const place = angles.near('behind', s - ANGLES.every / 2, s + ANGLES.every / 2, s);
      if (!place || done.has(place.k)) continue;
      done.add(place.k);
      line.points.at(place.from, place.at, camera.position);
      let sees = TAIL_M.most;
      for (let d = TAIL_M.least; d <= TAIL_M.most && place.s + d + TRAIN.lengthM < line.track.length; d += EVERY_M) {
        camera.lookAt(line.points.at(place.s + d + LOOKS_M, [0, 0, 1.8], aim));
        camera.updateMatrixWorld();
        if (placesSeen(camera, place.s + d + TRAIN.lengthM) >= LEAST.places) continue;
        sees = Math.max(TAIL_M.least, d - EVERY_M);
        break;
      }
      if (sees < TAIL_M.most) out.push([way, place.k, sees]);
    }
  }
  return out;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  if (process.argv.length > 3) {
    process.stdout.write(JSON.stringify(await seenIn(Number(process.argv[2]), Number(process.argv[3]))), () => process.exit(0));
    await new Promise(() => {});
  }
  const found = await inParts(import.meta.url);
  const row = (way) => Object.fromEntries(found.filter(([w]) => w === way).map(([, k, sees]) => [k, sees]).sort((p, q) => p[0] - q[0]));
  const text = (way) => JSON.stringify(row(way)).replaceAll('"', "'").replaceAll(':', ': ').replaceAll(',', ', ').replace('{', '{ ').replace('}', ' }');
  writeFileSync(new URL('../src/views/behindTable.js', import.meta.url), `// Written by scripts/behind-sees.mjs from the models. Change the script, not this file.
// The places of the view from behind (anglesTable.js, by their number there) from which the train is lost sooner than trackside.js TAIL_M.most: how far past it is then, in metres.
export const BEHIND_SEES = {
  north: ${text('north')},
  south: ${text('south')},
};
`);
  console.log(found.length, 'places');
}
