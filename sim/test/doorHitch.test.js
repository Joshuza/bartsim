// A frame held up across the start of the doors' closing (a hitch) still puts the door thud where the
// leaves meet. The game steps the train through the held time, but the sound cues look once a frame: the chime and the
// closing sound now start as far into themselves as the closing has gone.
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createCues, updateCues } from '../src/audio/cues.js';
import { createRoute } from '../src/audio/route.js';
import { AUDIO, STOP } from '../src/config.js';
import { createRun, stepRun } from '../src/run.js';
import { createTrack } from '../src/track.js';

test('after a held frame the door cues say how far the closing has gone', () => {
  // Arrange: standing at the first station with the doors open, the dwell nearly up.
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const station = (name, start) => ({ name, gtfs_stop_id: name, s_center: start + 107, s_platform_start: start, s_platform_end: start + 214 });
  const centerline = { points, stations: [station('A', 0), station('B', 1500), station('C', 2700)] };
  const track = createTrack(centerline);
  const route = createRoute(track, centerline, null);
  const run = createRun(track, { operation: 'auto' });
  run.phase = 'dwell';
  run.doors = 'open';
  run.phaseTime = AUDIO.doorsClosingLeadS + 0.05;
  const cues = createCues();
  updateCues(cues, run, track, route);
  const dt = 1 / 60;
  for (let t = 0; run.phase === 'dwell' && t < 20; t += dt) {
    stepRun(run, track, dt);
    if (run.phase === 'dwell') updateCues(cues, run, track, route);
  }

  // Act: the frame that saw the closing begin is 0.4 s late; the game steps through it, the cues look once.
  for (let i = 0; i < 24; i++) stepRun(run, track, dt);
  updateCues(cues, run, track, route);

  // Assert
  const gone = STOP.doorCloseS - run.phaseTime;
  assert.ok(gone > 0.35, `the closing is ${gone.toFixed(2)} s in`);
  const chime = cues.events.find((event) => event.type === 'door_chime');
  const close = cues.events.find((event) => event.type === 'doors_close');
  assert.ok(Math.abs(chime.lateS - gone) < 1e-9, `the chime starts ${chime.lateS} s into itself`);
  assert.ok(Math.abs(close.shutInS - (STOP.doorsShutS - gone)) < 1e-9, `the leaves meet in ${close.shutInS} s`);
});
