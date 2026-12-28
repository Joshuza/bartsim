// Watched from outside, a train going into a tunnel is seen until its last car is in, however short or long it is, and then the
// view changes at once. It used to change by where the front was at a short tunnel, and up to 2 s late after a drag.
// Run with: node --test test/tunnelMouth.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { after, test } from 'node:test';
import { createCameras } from './cameraStage.js';
import { AUDIO, CAR, setCars, TRAIN } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 60;
const MPS = 18;
const GAP_M = 60; // two covers with less open air than this between them are one (outsideView.js)
const ROOM_M = 30; // a tunnel this much longer than the train hides all of it for a while
const VIEWS = [[1, 1, null], [1, 1, 0.5], [4, 1, null], [9, -1, null], [1000, 1, 0.5]]; // zoom (from far off the other end is north up), the end of the train, and how long before the last car is in a drag ends
const LATEST_S = 1;
const usual = CAR.count;
after(() => setCars(usual));

/** How long after the last car is in the picture goes dark, with a drag that ends dragEndsS before that. */
function darkAfter({ data, track, sections }, mouth, dragEndsS, zoom, end) {
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, track, sections, data, { now: () => t, calm: () => false });
  const tailIn = mouth + TRAIN.lengthM;
  const from = mouth - 20;
  cameras.update(from);
  cameras.show('outside');
  cameras.update(from);
  if (zoom !== 1) cameras.zoom(zoom);
  if (end < 0) cameras.nextSpot();
  for (let i = 0; i < 2 * HZ; i++) (t += 1 / HZ, cameras.update(from));
  const send = (type, x) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1, clientX: x, clientY: 450 }));
  let dragged = dragEndsS === null;
  for (let s = from; s < tailIn + 3 * MPS; s += MPS / HZ) {
    if (!dragged && (tailIn - s) / MPS < dragEndsS) {
      send('pointerdown', 700);
      send('pointermove', 710);
      send('pointerup', 710);
      dragged = true;
    }
    t += 1 / HZ;
    cameras.update(s);
    if (Number(canvas.style.opacity || 1) < 0.02) return (s - tailIn) / MPS;
  }
  return Infinity;
}

for (const direction of LINES.find((line) => line.id === 'red').directions) {
  test(`Outside waits for the last car at every tunnel, on ${direction.centerlineUrl.split('/').pop()}`, { skip: !haveAssets && 'no models' }, async () => {
    const { json } = await import('../scripts/room-round.mjs');
    const data = await loadChained(direction.centerlineUrl, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    const holes = openStretches(sections, data);
    const open = holes.filter(([a, b]) => b - a >= GAP_M);
    const bad = [];
    let mouths = 0;
    for (const cars of [3, 10]) {
      setCars(cars);
      for (const [i, [a, b]] of open.slice(0, -1).entries()) {
        if (b - a < TRAIN.lengthM + 100 || open[i + 1][0] - b < TRAIN.lengthM + ROOM_M) continue; // it starts in the open, and all of it goes in
        mouths++;
        const gap = holes.some(([from]) => from > b && from < open[i + 1][0]); // from far off the train is seen in a small opening on the way
        for (const [zoom, end, drag] of VIEWS) {
          if (gap && zoom > 1) continue;
          const s = darkAfter({ data, track, sections }, b, drag, zoom, end);
          if (s < 0 || s > LATEST_S) bad.push(`${cars} cars, mouth at ${b.toFixed(0)}, zoom ${zoom}, end ${end}, ${drag === null ? 'no drag' : 'dragged'}: ${s.toFixed(1)} s`);
        }
      }
    }
    assert.ok(mouths >= 8, `${mouths} mouths`);
    assert.deepEqual(bad, []);
  });
}
