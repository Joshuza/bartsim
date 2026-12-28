// Trackside is never a black screen for seconds while the train leaves.
// The next spot Trackside goes to can stand farther than 400 m from the middle of the train, which cameras.js once took for a
// camera lost where nothing is drawn: it faded out and back to the same spot every frame until the train came near.
// Here the train leaves every stop of both lines as a train does, in Trackside, and the picture is never dark for longer
// than one change of spot takes.
// Run with: node --test test/tracksideNeverDark.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { AUDIO, MODELS, TRAIN } from '../src/config.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 30;
const LEAVE_S = 40;
const ACCELERATION = 0.9; // m/s2, up to
const TOP_SPEED = 31; // m/s, 70 mph
const LONGEST_DARK_S = 0.25; // one fade is under a tenth of a second below 0.3 (views/moves.js DARKEN_S, LIGHTEN_S)

/** How far the front is past the stop t seconds after the train starts. */
const gone = (t) => {
  const topAt = TOP_SPEED / ACCELERATION;
  return t < topAt ? (ACCELERATION * t * t) / 2 : (ACCELERATION * topAt * topAt) / 2 + TOP_SPEED * (t - topAt);
};

test('leaving any stop, Trackside is never dark for longer than a change of spot', { skip: !haveAssets && 'no models' }, async () => {
  const { createCameras } = await import('../src/cameras.js');
  const { LINES } = await import('../scripts/intrusions.mjs');
  const { json } = await import('../scripts/room-round.mjs');
  const bad = [];
  let departures = 0;
  for (const name of LINES.flatMap(({ centerlines }) => centerlines)) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    for (const station of track.stations) {
      const mark = track.stopPoint(station);
      if (mark + gone(LEAVE_S) > track.length - 1) continue; // the end of the line: no train leaves it forward
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const frame = (s) => ((clock.t += 1 / HZ), cameras.update(Math.max(Math.min(s, track.length - 1), track.start + TRAIN.lengthM)));
      frame(mark);
      cameras.show('trackside');
      for (let i = 0; i < HZ * 3; i++) frame(mark);
      let [dark, longest, at, ahead] = [0, 0, 0, 0];
      for (let t = 0; t < LEAVE_S; t += 1 / HZ) {
        frame(mark + gone(t));
        dark = Number(canvas.style.opacity || 1) < 0.3 ? dark + 1 : 0;
        if (dark > longest) [longest, at] = [dark, gone(t)];
        ahead = Math.max(ahead, cameras.s - (mark + gone(t)));
      }
      departures += 1;
      if (longest / HZ > LONGEST_DARK_S) bad.push(`${name} ${station.name}: dark ${(longest / HZ).toFixed(2)} s, ${at.toFixed(0)} m past the stop`);
      if (ahead > MODELS.showAheadM) bad.push(`${name} ${station.name}: the camera stood ${ahead.toFixed(0)} m ahead, past the ${MODELS.showAheadM} m drawn`);
    }
  }
  assert.ok(departures > 55, `${departures} departures`);
  assert.deepEqual(bad, []);
});
