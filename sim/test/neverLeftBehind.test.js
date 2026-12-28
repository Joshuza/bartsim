// A view chosen at a station must change or follow once the train drives away, before the station is unloaded round it. The world is drawn only MODELS.showBehindM behind the front of the train.
// Here the train stands at every stop of every line and then drives 800 m on, with the view chosen as a player does (no drag),
// from both ends of the train in Outside, and in Trackside. The camera must never be left where nothing is drawn.
// Run with: node --test test/neverLeftBehind.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { AUDIO, MODELS } from '../src/config.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 20;
const CASES = [['outside', 1, 1, false], ['outside', -1, 1, false], ['outside', 1, 1000, false], ['outside', 1, 1, true], ['outside', 1, 1000, true], ['trackside', 1, 1, false]];

test('leaving any stop, Outside and Trackside never stay where nothing is drawn', { skip: !haveAssets && 'no models' }, async () => {
  const { createCameras } = await import('../src/cameras.js');
  const { nearestTrackS } = await import('../src/outsideView.js');
  const { LINES } = await import('../scripts/intrusions.mjs');
  const { json } = await import('../scripts/room-round.mjs');
  const bad = [];
  for (const name of LINES.flatMap(({ centerlines }) => centerlines)) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    // Past a stop where the train turns, the line folds back on itself and the next 800 m are the other way (track.js mirror).
    for (const station of track.stations.filter((st) => !st.reverse)) for (const [view, end, zoom, pan] of CASES) {
      const mark = track.stopPoint(station);
      if (mark + 800 > track.length - 1) continue;
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const frame = (s) => (clock.t += 1 / HZ, cameras.update(s));
      for (let i = 0; i < 5; i++) frame(mark);
      cameras.choose(view);
      for (let i = 0; i < HZ * 2; i++) frame(mark);
      if (end < 0) cameras.nextSpot();
      if (zoom !== 1) cameras.zoom(zoom);
      if (pan) { // a right drag as far as it goes, back along the train
        let x = 700;
        const send = (type) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 2, button: 2, buttons: 2, clientX: x, clientY: 450 }));
        send('pointerdown');
        for (; x < 3700; x += 50) (send('pointermove'), frame(mark));
        send('pointerup');
        for (let i = 0; i < HZ * 3; i++) frame(mark);
      }
      for (let i = 0; i < HZ * 2; i++) frame(mark);
      let farthest = 0;
      for (let gone = 0; gone < 800; gone += 1) { // 20 m/s
        frame(mark + gone);
        const s = mark + gone;
        const stands = nearestTrackS(track, cameras.camera.position, s, 1500); // where the camera itself is along the line
        farthest = Math.max(farthest, s - Math.min(cameras.s, stands));
      }
      // 20 m short of the drawn range: zoomed all the way out on the curves at Balboa Park, MacArthur and Colma the
      // camera reaches 276 m, and pictures there show the station still drawn.
      if (farthest > MODELS.showBehindM - 20) bad.push(`${name} ${station.name}${station.reverse ? ' (turns)' : ''}, ${view} from end ${end}, zoom ${zoom}${pan ? ', panned' : ''}: ${farthest.toFixed(0)} m behind the front`);
    }
  }
  assert.deepEqual(bad, []);
});
