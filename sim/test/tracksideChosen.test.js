// Trackside shows the train as soon as it is chosen, also just before MacArthur's trees, where the next spot along the line
// sees only 240 m and the train is farther off. Where the train would be out of sight, it is
// shown from beside or across, and E passes over the angle that cannot show it.
// Run with: node --test test/tracksideChosen.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { PerspectiveCamera } from 'three';
import { TRAIN } from '../src/config.js';
import { lineFor } from '../scripts/tunnel-places.mjs';
import { createAngles } from '../src/views/angles.js';
import { createTracksideView } from '../src/views/trackside.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const EVERY_M = 5;
const HIDDEN_M = 20; // the view's own limit is 15; under 0.7 s at 70 mph

test('Trackside, chosen anywhere on the line, shows the train wherever an angle has it in sight', { skip: !haveAssets && 'no models' }, async () => {
  const bad = [];
  const shown = { ahead: 0, side: 0, hidden: 0 };
  for (const way of ['north', 'south']) {
    const { track, spaces, points, spots, nearer } = await lineFor(way);
    const angles = createAngles(track);
    const stops = track.stations.map((station) => track.stopPoint(station));
    const view = createTracksideView(points, spots, spaces, angles, stops, nearer);
    for (let s = track.start + TRAIN.lengthM + 5; s < track.length - 250; s += EVERY_M) {
      view.place({ s });
      view.start();
      const hidden = view.unseenM();
      const stop = stops.find((at) => at - s > -2 && at - s < 60) ?? s; // as the view has it, for a train about to stop
      const others = ['beside', 'across'].some((kind) => angles.standing(kind, stop, TRAIN.lengthM));
      shown[hidden > HIDDEN_M ? 'hidden' : hidden > 0 || view.keptM ? 'ahead' : 'side'] += 1;
      if (hidden > HIDDEN_M && others) bad.push(`${way} ${s.toFixed(0)}: hidden for ${hidden.toFixed(0)} m`);
    }
  }
  assert.deepEqual(bad, [], JSON.stringify(shown));
});

// Which spots a ride stops at depends on where the view was chosen. From some starts none was left near enough in the tunnel at
// 30480 toward Richmond, and the next one had the train as a dot for 5 s.
test('ridden from any start, Trackside never waits long for the train', { skip: !haveAssets && 'no models' }, async () => {
  const LONGEST_S = 3;
  const DOT_M = 240;
  const camera = new PerspectiveCamera();
  const bad = [];
  for (const way of ['north', 'south']) {
    const { track, spaces, points, spots, nearer } = await lineFor(way);
    const angles = createAngles(track);
    const stops = track.stations.map((station) => track.stopPoint(station));
    for (const later of [0, 37, 74, 111, 148]) {
      const view = createTracksideView(points, spots, spaces, angles, stops, nearer);
      const start = track.start + 175 + later;
      let seconds = 0;
      view.place({ s: start });
      view.start();
      for (let s = start; s < track.length - 250; s += 2) {
        view.place({ s });
        view.due()?.();
        const eye = view.pose(camera, { s });
        const waits = view.unseenM() > 0 || eye - s > DOT_M;
        if (!waits && seconds > LONGEST_S) bad.push(`${way}, started ${later} m on: ${seconds.toFixed(1)} s up to ${s.toFixed(0)}`);
        seconds = waits ? seconds + 2 / track.limitAt(s) : 0;
      }
    }
  }
  assert.deepEqual(bad, []);
});
