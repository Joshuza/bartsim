// Through the I-80 underpass before El Cerrito del Norte, Outside stood still at the mouth for 6 s, with the front of the train long out on
// the other side. Here it rides through every short tunnel, underpass and lid of the Red Line, both ways, at either end of the train.
// Run with: node --test test/shortTunnels.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { createCameras } from './cameraStage.js';
import { AUDIO, TRAIN } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { HIDDEN_M, SHORT_TUNNEL_M } from '../src/outsideView.js';
import { createTrack, loadChained, platformEnd, sectionsAlong } from '../src/track.js';
import { OUT_M } from '../src/views/outside.js';
import { LINES } from '../src/ui/routes.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 60;
const SLOW_MPS = 4;
const GAP_M = 60; // two covers with less open air than this between them are one (outsideView.js)
const BEFORE_M = 30; // the ride begins this far before the cover, past Balboa Park's platform, and ends as far after the view is outside again
const STILL_S = 0.5; // it may stand still this long: the picture is going dark
const ROOM_M = 6; // a cover this much longer than the train takes all of it, and is watched from its mouth until then (tunnelMouth.test.js)
const SHOWN_S = 2; // and what comes between two dark moments shows for this long at the least, at the speed limit

async function lineOf({ centerlineUrl }) {
  const { json } = await import('../scripts/room-round.mjs');
  const data = await loadChained(centerlineUrl, json);
  const track = createTrack(data);
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const open = openStretches(sections, data).filter(([a, b]) => b - a >= GAP_M);
  const atPlatform = ([a, b]) => track.stations.some((st) => st.s_platform_start < b && platformEnd(st) > a);
  const covers = open.slice(1).map(([b], i) => [open[i][1], b]).filter(([a, b]) => b - a <= SHORT_TUNNEL_M && !atPlatform([a, b]));
  return { data, track, sections, covers };
}

/** Ride with Outside at one end of the train while that end goes through the cover: how long it stands still, and the times it is dark. */
function rideThrough({ data, track, sections }, [a, b], end, mps, zoom) {
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, track, sections, data, { now: () => t, calm: () => false });
  const frame = (s) => {
    t += 1 / HZ;
    cameras.update(s);
  };
  const behind = end > 0 ? 0 : TRAIN.lengthM; // of the front, the end it watches
  const from = a - BEFORE_M + behind;
  frame(from);
  cameras.show('outside');
  frame(from);
  if (zoom) cameras.zoom(zoom);
  if (end < 0) cameras.nextSpot();
  for (let i = 0; i < 2 * HZ; i++) frame(from);
  const watchedInM = end > 0 && b - a > TRAIN.lengthM + ROOM_M ? TRAIN.lengthM + ROOM_M + STILL_S * mps : 0;
  const last = cameras.camera.position.clone();
  let [still, longest, dark, farthest] = [0, 0, false, 0];
  const darkAt = [];
  for (let s = from; s < b + OUT_M + BEFORE_M + behind; s += mps / HZ) {
    frame(s);
    const isDark = Number(canvas.style.opacity || 1) < 0.02;
    if (isDark && !dark) darkAt.push(t);
    dark = isDark;
    still = s - a > watchedInM && cameras.camera.position.distanceTo(last) < (0.2 * mps) / HZ ? still + 1 / HZ : 0;
    longest = Math.max(longest, still);
    last.copy(cameras.camera.position);
    if (s - behind > a + watchedInM && s - behind < b) farthest = Math.max(farthest, Math.abs(cameras.s - (s - behind))); // other tunnels may be close before and after it
  }
  return { longest, darkAt, farthest };
}

for (const direction of LINES.find((line) => line.id === 'red').directions) {
  test(`Outside goes along through every short tunnel on ${direction.centerlineUrl.split('/').pop()}`, { skip: !haveAssets && 'no models' }, async () => {
    const line = await lineOf(direction);
    assert.ok(line.covers.length >= 6, `${line.covers.length} covers`);
    for (const cover of line.covers) for (const end of [1, -1]) for (const slow of [false, true]) {
      const mps = slow ? SLOW_MPS : line.track.limitAt(cover[0]);
      const { longest, darkAt, farthest } = rideThrough(line, cover, end, mps);
      const where = `s ${cover.map(Math.round).join(' to ')}, ${end > 0 ? 'front' : 'rear'}, ${mps.toFixed(0)} m/s`;
      assert.ok(longest <= STILL_S, `${where}: it stands still for ${longest.toFixed(1)} s`);
      assert.ok(farthest < 60, `${where}: ${farthest.toFixed(0)} m from the end it watches`);
      assert.ok(darkAt.length <= 2, `${where}: dark ${darkAt.length} times`);
      for (let i = 1; i < darkAt.length; i++) assert.ok(darkAt[i] - darkAt[i - 1] >= SHOWN_S, `${where}: only ${(darkAt[i] - darkAt[i - 1]).toFixed(1)} s between two cuts`);
    }
  });

  // From 36 to 52 m off it was outside again before its camera was, and showed the far side of the I-80 underpass for a moment.
  test(`zoomed out a little it goes in and comes out once, on ${direction.centerlineUrl.split('/').pop()}`, { skip: !haveAssets && 'no models' }, async () => {
    const line = await lineOf(direction);
    const bad = [];
    for (const cover of line.covers) for (const end of [1, -1]) for (const zoom of [1.3, 1.6, 2]) {
      const { darkAt, farthest } = rideThrough(line, cover, end, line.track.limitAt(cover[0]), zoom);
      if (darkAt.length > 2 || farthest > 80) bad.push(`s ${cover.map(Math.round).join(' to ')}, end ${end}, zoom ${zoom}: dark ${darkAt.length} times, ${farthest.toFixed(0)} m from the end it watches`);
    }
    assert.deepEqual(bad, []);
  });

  test(`from 100 m off it goes on over them without a cut, on ${direction.centerlineUrl.split('/').pop()}`, { skip: !haveAssets && 'no models' }, async () => {
    const line = await lineOf(direction);
    const bridged = line.covers.filter(([a, b]) => b - a <= TRAIN.lengthM + HIDDEN_M); // a longer one hides the whole train (tunnelMouth.test.js)
    assert.ok(bridged.length >= 3, `${bridged.length} covers`);
    for (const cover of bridged) {
      const { longest, darkAt } = rideThrough(line, cover, 1, line.track.limitAt(cover[0]), 5);
      assert.deepEqual([longest <= STILL_S, darkAt.length], [true, 0], `s ${cover.map(Math.round).join(' to ')}`);
    }
  });
}
