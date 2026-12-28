// As the train leaves a station in Trackside, the picture does not fade to black and come back to the same view.
// A dark moment leads to a new place, away from the station the train is leaving.
// Run with: node --test test/tracksideLeaves.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { AUDIO } from '../src/config.js';
import { createTrack, loadChained, platformEnd, sectionsAlong } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 30;
const GAINS = 1.3; // m/s each second, as the trains do
const FASTEST = 22;
const SAME_M = 5;
const DARK_S = 1; // a change takes about a third of this
// The line ends here, so no trip leaves this way.
const NO_OTHER_PLACE = ['centerline_red_millbrae.json Richmond, angle 2'];

test('leaving a station, Trackside goes dark only for a new place away from it', { skip: !haveAssets && 'no models' }, async () => {
  const { createCameras } = await import('../src/cameras.js');
  const { json } = await import('../scripts/room-round.mjs');
  const bad = [];
  for (const name of ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    for (const station of track.stations) for (const angle of [0, 1, 2]) {
      const mark = track.departurePoint(station);
      if (mark + 600 > track.length) continue;
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const frame = (s) => (clock.t += 1 / HZ, cameras.update(s));
      const stand = (seconds) => { for (let i = 0; i < seconds * HZ; i++) frame(mark); };
      stand(0.2);
      cameras.choose('trackside');
      stand(2);
      for (let i = 0; i < angle; i++) (cameras.nextSpot(), stand(1));
      let from = null;
      let since = 0;
      for (let s = mark, v = 0; s < mark + 500; s += v / HZ) {
        const eye = cameras.camera.position.clone();
        v = Math.min(v + GAINS / HZ, FASTEST);
        frame(s);
        const dark = canvas.style.opacity !== '' && canvas.style.opacity !== undefined;
        if (dark && !from) [from, since] = [eye, clock.t];
        if (!dark && from) {
          const at = `${name} ${station.name}, angle ${angle}`;
          if (from.distanceTo(cameras.camera.position) < SAME_M) bad.push(`${at}: the same view again, ${(s - mark).toFixed(0)} m on`);
          else if (cameras.s < platformEnd(station) && !NO_OTHER_PLACE.includes(at)) bad.push(`${at}: the same platform again, ${(s - mark).toFixed(0)} m on`);
          from = null;
        }
      }
      if (from && clock.t - since > DARK_S) bad.push(`${name} ${station.name}, angle ${angle}: still dark`);
    }
  }
  assert.deepEqual(bad, []);
});
