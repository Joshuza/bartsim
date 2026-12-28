// Trackside's view from behind the train: it moves on before a bend, a wall or a bridge hides the train, and does
// not change place again a moment after it did.
// Run with: node --test test-models/tracksideBehind.test.js
import assert from 'node:assert/strict';
import { test } from 'node:test';
import '../test/cameraStage.js'; // stands in for the browser
import { PerspectiveCamera } from 'three';
import { MODELS, setCars, TRAIN } from '../src/config.js';
import { lineFor } from '../scripts/tunnel-places.mjs';
import { createAngles } from '../src/views/angles.js';
import { BEHIND_SEES } from '../src/views/behindTable.js';
import { createTracksideView } from '../src/views/trackside.js';

const STEP_M = 2;
const CRUISE = 0.96;
const camera = new PerspectiveCamera();

/** The view with the train's front at s, with E pressed until it looks after the train, or null where it cannot. */
function behindAt({ track, spaces, points, spots, nearer }, angles, s, { pressed = false } = {}) {
  const view = createTracksideView(points, spots, spaces, angles, track.stations.map((station) => track.stopPoint(station)), nearer);
  view.place({ s });
  view.start();
  if (pressed && view.keptM) return null; // shown by itself, without E
  for (let i = 0; i < 3 && !view.keptM; i++) view.again(); // only the view from behind has keptM
  return view.keptM ? view : null;
}

test('the view behind the train moves on before the train is out of sight', async () => {
  const late = [];
  let watched = 0;
  for (const way of ['north', 'south']) {
    const line = await lineFor(way);
    const angles = createAngles(line.track);
    const start = line.track.start + TRAIN.lengthM + 60;
    const view = behindAt(line, angles, start);
    for (let s = start; s < line.track.length - 250; s += STEP_M) {
      view.place({ s });
      view.due()?.();
      const eye = view.pose(camera, { s });
      const rear = s - TRAIN.lengthM;
      const place = view.keptM && angles.near('behind', eye - 1, eye + 1, eye);
      const loses = place && BEHIND_SEES[way][place.k];
      if (!loses) continue;
      watched += 1;
      if (rear - eye > loses + 2 * STEP_M && angles.near('behind', rear, s - 30, rear + 40)) late.push(`${way} ${s.toFixed(0)}`);
    }
  }
  assert.ok(watched > 1000, `${watched} looks at places that lose the train`);
  assert.deepEqual(late, []);
});

test('the view behind the train stays where it is for a while', async () => {
  const LEAST_S = 1.9; // riding on
  const LEAST_PRESSED_S = 1; // after E, unless the train is lost sooner
  const short = [];
  for (const way of ['north', 'south']) {
    const line = await lineFor(way);
    const { track } = line;
    const angles = createAngles(track);
    /** Ride on from s for so long: [front, seconds it stood] at each change of place. */
    const changes = (view, s, seconds) => {
      const out = [];
      let last = view.pose(camera, { s });
      for (let t = 0, since = 0; s < track.length - 250 && t < seconds; ) {
        t += STEP_M / (CRUISE * track.limitAt(s));
        s += STEP_M;
        view.place({ s });
        view.due()?.();
        const eye = view.pose(camera, { s });
        if (eye === last) continue;
        out.push([s, t - since]);
        [last, since] = [eye, t];
      }
      return out;
    };
    const start = track.start + TRAIN.lengthM + 60;
    for (const [s, stood] of changes(behindAt(line, angles, start), start, Infinity).slice(1)) if (stood < LEAST_S) short.push(`${way} ${s.toFixed(0)}, ridden: ${stood.toFixed(1)} s`);
    for (let s = start; s < track.length - 400; s += 25) {
      const view = behindAt(line, angles, s, { pressed: true });
      if (!view) continue;
      const eye = view.pose(camera, { s });
      const place = angles.near('behind', eye - 1, eye + 1, eye);
      const [change] = changes(view, s, LEAST_PRESSED_S);
      if (change && !(change[0] - TRAIN.lengthM - place.s > place.losesM)) short.push(`${way} ${s.toFixed(0)}, after E`);
    }
  }
  assert.deepEqual(short, []);
});

test('the views beside a long train move on in time after E, inside what is kept behind it', async () => {
  const KEPT_M = MODELS.showBehindM - 70; // cameras.js: farther behind the front than this, the view starts again
  const far = [];
  setCars(10);
  for (const way of ['north', 'south']) {
    const line = await lineFor(way);
    const { track, spaces, points, spots, nearer } = line;
    const angles = createAngles(track);
    for (let s0 = track.start + TRAIN.lengthM + 60; s0 < track.length - 400; s0 += 10) for (const presses of [1, 2, 3]) {
      const view = createTracksideView(points, spots, spaces, angles, track.stations.map((station) => track.stopPoint(station)), nearer);
      view.place({ s: s0 });
      view.start();
      for (let i = 0; i < presses; i++) view.again();
      for (let s = s0; s < s0 + 60; s += STEP_M) {
        view.place({ s });
        view.due()?.();
        if (s - view.pose(camera, { s }) < (view.keptM ?? KEPT_M)) continue;
        far.push(`${way} ${s0}, E ${presses} times`);
        break;
      }
    }
  }
  setCars(8);
  assert.deepEqual(far, []);
});
