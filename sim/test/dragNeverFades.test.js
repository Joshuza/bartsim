// A drag inside a station never fades the picture to black or cuts to another view.
// Here a train comes into every stop of both lines, both ways, stands and leaves, while the player drags the view all the way
// round, in each of the four views and from both ends of the train. The picture never goes dark and the camera never jumps
// while the camera is still where the world is drawn.
// Run with: node --test test/dragNeverFades.test.js
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import './cameraStage.js'; // stands in for the browser
import { AUDIO, TRAIN } from '../src/config.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const HZ = 20;
const STOP_S = [20, 28]; // it stands from here to here
const RIDE_S = 50;
/** The front from where it stops, metres: 200 m before to 240 m past, or standing on where the train turns round. */
const frontAt = (t, leaves = true) => (t < STOP_S[0] ? -((STOP_S[0] - t) ** 2) / 2 : leaves ? Math.max(t - STOP_S[1], 0) ** 2 / 2 : 0);
// Round to the right and to the left, up and down meanwhile, and to and fro.
const DRAGS = [(t) => [12, 6 * Math.sin(t)], (t) => [-12, 6 * Math.cos(t)], (t) => [25 * Math.sin(t), 5 * Math.cos(t / 2)]];

/** One ride past a stop with the button down. Returns how often it went dark, and the farthest the camera moved on the train or the ground in one frame. */
function ride(cameras, canvas, clock, { mark, first, leaves }, drag, KEPT_M) {
  let [x, y, fades, farthest, light, last] = [700, 450, 0, 0, 1, null];
  const send = (type) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1, clientX: x, clientY: y }));
  send('pointerdown');
  for (let t = 0; t < RIDE_S; t += 1 / HZ) {
    const [dx, dy] = drag(t);
    [x, y] = [x + dx, y + dy];
    send('pointermove');
    clock.t += 1 / HZ;
    const s = Math.max(mark + frontAt(t, leaves), first);
    if (s - cameras.s >= KEPT_M) break; // past here the view may go with the train
    cameras.update(s);
    const now = Number(canvas.style.opacity || 1);
    fades += now < 1 && light === 1;
    light = now;
    const { position } = cameras.camera;
    const onTrain = cameras.rig.worldToLocal(position.clone());
    if (last) farthest = Math.max(farthest, Math.min(position.distanceTo(last.position), onTrain.distanceTo(last.onTrain)));
    last = { position: position.clone(), onTrain };
  }
  return { fades, farthest };
}

test('no drag goes dark or jumps, at any stop, in any view', { skip: !haveAssets && 'no models' }, async () => {
  const { KEPT_M, VIEWS, createCameras } = await import('../src/cameras.js');
  const { LINES } = await import('../scripts/intrusions.mjs');
  const { json } = await import('../scripts/room-round.mjs');
  const bad = [];
  let drags = 0;
  for (const name of LINES.flatMap(({ centerlines }) => centerlines)) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const first = track.start + TRAIN.lengthM; // the whole train is on the line
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    for (const station of track.stations) for (const view of VIEWS) for (const end of view === 'outside' ? [1, -1] : [1]) for (const [i, drag] of DRAGS.entries()) {
      const mark = track.stopPoint(station);
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const wait = (frames) => {
        for (let n = 0; n < frames; n++) (clock.t += 1 / HZ, cameras.update(Math.max(mark + frontAt(0), first)));
      };
      wait(1);
      cameras.show(view);
      wait(1);
      if (end < 0) cameras.nextSpot();
      wait(HZ);
      const { fades, farthest } = ride(cameras, canvas, clock, { mark, first, leaves: !station.reverse }, drag, KEPT_M);
      drags += 1;
      // An orbit in the open air, 12 m off, goes a metre or two in a frame of this drag.
      if (fades || farthest > 4) bad.push(`${name} ${station.name}, ${view} from end ${end}, drag ${i}: dark ${fades} times, ${farthest.toFixed(1)} m in one frame`);
    }
  }
  assert.ok(drags > 900, `${drags} drags`);
  assert.deepEqual(bad.slice(0, 20), [], `${bad.length} of ${drags} drags`);
});

const UNDERGROUND = ['San Bruno', 'South San Francisco', 'Glen Park', '24th Street / Mission', '16th Street / Mission', 'Civic Center / UN Plaza', 'Powell Street',
  'Montgomery Street', 'Embarcadero', '12th Street / Oakland City Center', '19th Street Oakland', 'Ashby', 'Downtown Berkeley', 'North Berkeley'];

// At 12th Street one drag straight down took the camera from the platform to the track ahead of the train.
test('at every underground stop a drag up or down only tilts the picture', { skip: !haveAssets && 'no models' }, async () => {
  const { createCameras } = await import('../src/cameras.js');
  const { json } = await import('../scripts/room-round.mjs');
  for (const name of ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    const stations = track.stations.filter((station) => UNDERGROUND.includes(station.name));
    assert.equal(stations.length, UNDERGROUND.length);
    for (const station of stations) for (const end of [1, -1]) for (const dy of [110, -110]) {
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const { camera } = cameras;
      const frames = (n, each = () => {}) => {
        for (let i = 0; i < n; i++) (clock.t += 1 / 60, cameras.update(track.stopPoint(station)), each());
      };
      frames(1);
      cameras.show('outside');
      frames(1);
      if (end < 0) cameras.nextSpot();
      frames(60);
      const [stood, looked] = [camera.position.clone(), camera.quaternion.clone()];
      cameras.look(0, dy);
      frames(300, () => {
        assert.ok(camera.position.distanceTo(stood) < 1e-6, `${station.name}: it moved ${camera.position.distanceTo(stood).toFixed(1)} m`);
        assert.ok(!canvas.style.opacity, `${station.name}: it went dark`);
      });
      assert.ok(camera.quaternion.angleTo(looked) > 0.15);
    }
  }
});

// A drag in Outside as the train leaves must not strand the camera where nothing is drawn.
// With the button held down the camera once stayed on the platform while the train drove on, and the station round it was no longer drawn
// past MODELS.showBehindM behind the front. Where Trackside stands behind the train, more is drawn there (cameras.keptM, as game.js
// gives it to models.js), and the camera may stand as much farther back. Here the train leaves every underground stop for 700 m with the button down the whole way.
test('a held drag never leaves the camera where nothing is drawn', { skip: !haveAssets && 'no models' }, async () => {
  const { KEPT_M, createCameras } = await import('../src/cameras.js');
  const { MODELS } = await import('../src/config.js');
  const { json } = await import('../scripts/room-round.mjs');
  const bad = [];
  for (const name of ['centerline_red_millbrae.json', 'centerline_red_toward_millbrae.json']) {
    const data = await loadChained(`/sf/${name}`, json);
    const track = createTrack(data);
    const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
    for (const station of track.stations.filter((st) => UNDERGROUND.includes(st.name))) for (const view of ['outside', 'trackside']) for (const end of view === 'outside' ? [1, -1] : [1]) {
      const mark = track.stopPoint(station);
      const clock = { t: 0 };
      const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
      const cameras = createCameras(canvas, track, sections, data, { now: () => clock.t, calm: () => false });
      const frame = (s) => (clock.t += 1 / HZ, cameras.update(Math.min(s, track.length - 1)));
      frame(mark);
      cameras.show(view);
      frame(mark);
      if (end < 0) cameras.nextSpot();
      for (let i = 0; i < HZ; i++) frame(mark);
      let [x, farthest, spare] = [700, 0, Infinity];
      const send = (type) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1, clientX: x, clientY: 450 }));
      send('pointerdown');
      for (let gone = 0; gone < 700; gone += 1) { // 20 m/s
        x += gone % 2 ? 3 : -3;
        send('pointermove');
        frame(mark + gone);
        const behind = mark + gone - cameras.s;
        farthest = Math.max(farthest, behind);
        spare = Math.min(spare, MODELS.showBehindM + cameras.keptM - KEPT_M - behind);
      }
      if (spare < 40) bad.push(`${name} ${station.name}, ${view} from end ${end}: ${farthest.toFixed(0)} m behind the front, ${spare.toFixed(0)} m from the end of what is drawn`);
    }
  }
  assert.deepEqual(bad, []);
});
