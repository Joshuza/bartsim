// Zooming out in Outside stops at the limit; it never fades to black and jumps back to a closer view. Here Outside is zoomed all the way out and back in with the train at every stop and every 200 m of the Red
// Line, both ways, from both ends of the train. The picture never goes dark. Underground zooming out
// never brings the camera back toward where it began, and in the open it still ends high over the city.
// Run with: node --test test/zoomNeverFades.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { after, test } from 'node:test';
import { createCameras } from './cameraStage.js';
import { AUDIO, CAR_COUNTS, consistLength, TRAIN } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 30;
const EVERY_M = 200;
const BACK_M = 1; // at an underground stop it goes over to a line along the platform on the way out
const CITY_M = 180; // over the rail
const usual = TRAIN.lengthM;
after(() => (TRAIN.lengthM = usual));

for (const { centerlineUrl } of LINES.find((line) => line.id === 'red').directions) for (const cars of [CAR_COUNTS.default, CAR_COUNTS.max]) {
  const name = centerlineUrl.split('/').pop();
  test(`zooming Outside never goes dark or jumps, ${cars} cars on ${name}`, { skip: !haveAssets && 'no models' }, async () => {
    TRAIN.lengthM = consistLength(cars);
    const { json } = await import('../scripts/room-round.mjs');
    const data = await loadChained(centerlineUrl, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    const first = track.start + TRAIN.lengthM + 1;
    const air = openStretches(sections, data);
    const places = track.stations.map((station) => [track.stopPoint(station), station.name]);
    for (let s = first; s < track.length - 1; s += EVERY_M) places.push([s, `s ${s.toFixed(0)}`]);
    const bad = [];
    let high = 0;
    for (const [at, where] of places) for (const end of [1, -1]) {
      const s = Math.max(at, first);
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const railY = track.at(s, [0, 0, 0])[1];
      let nearest = null; // where it stands zoomed all the way in
      let [dark, far, farthest, back] = [0, 0, 0, 0];
      const frames = (n, times = 1) => {
        for (let i = 0; i < n; i++) {
          if (times !== 1) cameras.zoom(times);
          clock.t += 1 / HZ;
          cameras.update(s);
          dark += Boolean(canvas.style.opacity);
          far = nearest ? nearest.distanceTo(cameras.camera.position) : 0;
          farthest = Math.max(farthest, far);
          back = Math.max(back, farthest - far);
        }
      };
      frames(1);
      cameras.show('outside');
      frames(1);
      if (end < 0) cameras.nextSpot();
      frames(HZ);
      frames(60, 0.9); // as near as it goes
      frames(HZ);
      const { position } = cameras.camera;
      nearest = position.clone();
      [dark, farthest, back] = [0, 0, 0];
      frames(100, 1.06);
      frames(2 * HZ);
      const [darkOut, nearer] = [dark, back];
      high += position.y - railY > CITY_M;
      const inOpen = air.some(([a, b]) => a < s && b > s - TRAIN.lengthM); // there a roof or a wall may bring it in
      dark = 0;
      frames(100, 1 / 1.06);
      frames(HZ);
      if (darkOut || dark || (!inOpen && nearer > BACK_M)) bad.push(`${where} from end ${end}: ${darkOut} dark frames on the way out, ${dark} on the way in, ${nearer.toFixed(1)} m nearer while zooming out`);
    }
    assert.deepEqual(bad.slice(0, 20), [], `${bad.length} of ${2 * places.length} zooms`);
    assert.ok(high > 260, `${high} zooms end high over the city`);
  });
}
