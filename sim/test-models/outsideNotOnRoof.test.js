// Outside stood just over the roof of the car it rides beside at every northbound stop at Balboa Park, and the roof filled half the
// picture. Here a train goes along the whole Red Line, both ways, watched from both of its ends at the angle nobody has turned:
// the camera is never low over its own cars for longer than it takes to cross them, and never where the train stops.
// Run with: node --test test-models/outsideNotOnRoof.test.js
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { TRAIN } from '../src/config.js';
import { lineOf } from '../scripts/train-in-sight.mjs';
import { createCameras } from '../test/cameraStage.js';

const STEP_M = 6;
const ROOF_M = [3.3, 4.5]; // over the rail: from a car's roof to where it no longer fills the picture
const BESIDE_M = 1.75; // half a car, and a little
const CROSSING_M = 36;
// Left there: into the mouth before 19th Street every place off the roof is behind the portal's wall once the train is inside, and at the
// footbridge north of El Cerrito Del Norte the way off it goes over the bridge, whose deck then hides the train.
const LEFT_THERE = { 'south front': [[18765, 18815], [2840, 3040]], 'south rear': [[2960, 3250]], 'north front': [[39260, 39440]], 'north rear': [[39230, 39600]] }; // the train's front

for (const way of ['north', 'south']) test(`${way}bound, Outside is never left on the train's roof`, async () => {
  const { data, track, sections, points } = await lineOf(way);
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, track, sections, data, { now: () => t, calm: () => true });
  const eye = cameras.camera.position;
  const point = new Vector3();
  const flat = (s) => { points.at(s, [0, 0, 0], point); return Math.hypot(point.x - eye.x, point.z - eye.z); };
  /** Whether Outside stands low over the cars with the front at s. */
  function onRoof(s, end) {
    cameras.show('outside');
    cameras.update(s);
    if (end === 'rear') cameras.nextSpot();
    for (let i = 0; i < 3; i++) { t += 0.5; cameras.update(s); }
    let beside = s;
    for (let q = s; q > s - TRAIN.lengthM; q -= 2) if (flat(q) < flat(beside)) beside = q;
    if (flat(beside) > BESIDE_M + 1) return false;
    const [left, up] = points.off(eye, beside);
    return Math.abs(left) < BESIDE_M && up > ROOF_M[0] && up < ROOF_M[1];
  }
  for (const end of ['front', 'rear']) {
    const found = track.stations.filter((station) => onRoof(track.stopPoint(station), end)).map(({ name }) => `stopped at ${name}`);
    let since = null;
    for (let s = track.start + TRAIN.lengthM; s < track.length; s += STEP_M) {
      if (!onRoof(s, end)) since = null;
      else if (s - (since ??= s) === CROSSING_M && !LEFT_THERE[`${way} ${end}`]?.some(([a, b]) => since >= a && s <= b)) found.push(`from ${since.toFixed(0)}`);
    }
    assert.deepEqual(found, [], `${end} end`);
  }
});
