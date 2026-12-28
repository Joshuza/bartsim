// Trackside as the train comes into a station: the view goes dark at most once for a place on the platform and is then still there
// when the train has stopped. At SFO it reached the platform, went dark again 34 m of travel later and came back 25 m along it.
// Every Red Line stop, each angle, short, usual and long trains. The way out is tracksideLeaves.test.js, and that the chosen angle
// is the one on show at the stop is in tracksideAngles.test.js.
// Run with: node --test test/tracksideArrives.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { after, test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { AUDIO, CAR, setCars, TRAIN } from '../src/config.js';
import { createTrack, loadChained, platformEnd, sectionsAlong } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 30;
const BRAKES = 1; // m/s each second
const FASTEST = 22;
const SLOWEST = 0.5; // creeping up to the mark
const SOON_M = 60; // a second dark moment this soon after the first, for a place this near it, shows nearly the same picture
const FROM_M = [700, 600]; // the angle is chosen this far before the stop
const usualCars = CAR.count;
// With 3 cars the view still changes twice here: there is no place for the angle beside so short a train, or none short of the
// platform that sees it until it is beside its place.
const TWICE = { 3: ['north El Cerrito Plaza', 'north MacArthur', 'north South San Francisco', 'north West Oakland', 'south 19th Street Oakland', 'south Colma', 'south Daly City', 'south North Berkeley', 'south San Bruno', 'south West Oakland'] };
after(() => setCars(usualCars));

/** Where the view stood each time the train's picture came back from the dark: [the front before the stop, from, to]. */
function changes(cameras, canvas, frame, mark, from) {
  const found = [];
  let was = null;
  for (let s = mark - from, stood = 0; stood < 4 * HZ; ) {
    const v = Math.max(Math.min(FASTEST, Math.sqrt(2 * BRAKES * (mark - s))), SLOWEST);
    s = Math.min(s + v / HZ, mark);
    if (s === mark) stood += 1;
    const at = cameras.s;
    frame(s);
    const dark = Boolean(canvas.style.opacity);
    if (dark && was === null) was = at;
    if (!dark && was !== null) (found.push([mark - s, was, cameras.s]), (was = null));
  }
  if (was !== null) found.push([0, was, null]);
  return found;
}

for (const cars of [3, usualCars, 10]) test(`coming into a station with ${cars} cars, Trackside changes place on the platform at most once`, { skip: !haveAssets && 'no models' }, async () => {
  const { createCameras } = await import('../src/cameras.js');
  const { json } = await import('../scripts/room-round.mjs');
  setCars(cars);
  const bad = [];
  const twice = new Set();
  let arrivals = 0;
  for (const name of ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    for (const station of track.stations) for (const from of FROM_M) for (const angle of [0, 1, 2, 3]) {
      const mark = track.stopPoint(station);
      if (mark - from - TRAIN.lengthM < track.start) continue;
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const frame = (s) => (clock.t += 1 / HZ, cameras.update(s));
      const stand = (seconds) => { for (let i = 0; i < seconds * HZ; i++) frame(mark - from); };
      stand(0.2);
      cameras.choose('trackside');
      stand(2);
      for (let i = 0; i < angle; i++) (cameras.nextSpot(), stand(1));
      arrivals += 1;
      const onPlatform = (s) => s > station.s_platform_start && s < platformEnd(station);
      const seen = changes(cameras, canvas, frame, mark, from);
      const stop = `${name.includes('toward') ? 'south' : 'north'} ${station.name}`;
      const at = `${stop}, angle ${angle}, from ${from} m`;
      seen.forEach(([left, was, is], i) => {
        if (i && cars !== 3 && seen[i - 1][0] - left < SOON_M && Math.abs(is - was) < SOON_M) bad.push(`${at}: dark again ${(seen[i - 1][0] - left).toFixed(0)} m later for a place ${(is - was).toFixed(0)} m along, ${left.toFixed(0)} m before the stop`);
      });
      for (const [left, was, is] of seen) {
        if (is === null) bad.push(`${at}: still dark`);
        else if (onPlatform(was) && onPlatform(is) && TWICE[cars]?.includes(stop)) twice.add(stop);
        else if (onPlatform(was) && onPlatform(is)) bad.push(`${at}: from the platform to ${(is - was).toFixed(0)} m along it, ${left.toFixed(0)} m before the stop`);
      }
    }
  }
  assert.ok(arrivals > 300, `${arrivals} arrivals`);
  assert.deepEqual(bad, []);
  assert.deepEqual([...twice].sort(), TWICE[cars] ?? [], 'a stop that no longer changes twice comes off the list');
});
