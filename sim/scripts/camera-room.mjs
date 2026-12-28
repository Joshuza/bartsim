// Does the Outside camera ever stand in a tight spot underground? Takes the view itself (src/views/outside.js)
// along the whole Red Line both ways: in the tunnels past both ends of the train, from as near and as far as a scroll goes, and at
// the stops along the platform from both ends, as far back as a scroll goes. A drag only looks round from there.
// Measures how far every place it stands in or passes is from the walls, ceilings, columns and everything else in the models.
// Prints the ten tightest places. test/cameraRoom.test.js checks one in ten of them. Run: node scripts/camera-room.mjs
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { AUDIO, TRAIN } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createSpaces } from '../src/outsideView.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { createOutsideView } from '../src/views/outside.js';
import { createPlaces } from '../src/views/places.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { LINES } from './intrusions.mjs';
import { json, roomRound } from './room-round.mjs';

const STEP_M = 2; // between two places of the train
const SAME_M = 0.4; // two camera places this close count as one
const LOOK_M = 3; // things farther off than this are not measured
const CAR_HALF_M = 1.6; // assets/train/fotf_d_car.glb

/** Every place the view stands in underground on one track: {x, y, z, s, way, train: the least metres to the cars, beside: whether they pass it}. */
async function placesOn(centerline, way, found, stepM) {
  const data = await loadChained(`/sf/${centerline}`, json);
  const track = createTrack(data);
  const places = createPlaces(track, data);
  const sections = sectionsAlong(await json(AUDIO.sectionsUrl), data);
  const spaces = createSpaces(sections, openStretches(sections, data), track.stations, [track.start, track.length]);
  const points = createTrackPoints(track);
  const camera = new THREE.PerspectiveCamera();
  /** @param {{x: number, y: number, z: number}} position of the camera, over the track at `at`, with the front at s */
  function add({ x, y, z }, at, s) {
    const key = [x, y, z].map((v) => Math.round(v / SAME_M)).join();
    const pastEnd = Math.max(at - s, s - TRAIN.lengthM - at, 0);
    const beside = pastEnd === 0;
    const train = Math.hypot(pastEnd, Math.max(Math.abs(points.off({ x, y, z }, at)[0]) - CAR_HALF_M, 0));
    const same = found.get(key);
    if (same) Object.assign(same, { train: Math.min(same.train, train), beside: same.beside || beside });
    else found.set(key, { x, y, z, way, s: Math.round(s), at: Math.round(at), beside, train, room: LOOK_M, what: '' });
  }
  for (const { mark, front, rear } of places.stands) {
    if (spaces.sky.some(([a, b]) => a < mark && b > mark - TRAIN.lengthM)) continue; // as the view decides (views/outside.js openBeside)
    for (const { from, back, nearest, farthest } of [front, rear]) for (let m = nearest; m <= farthest; m += 1) {
      const at = back(m);
      add(points.at(from, at, new THREE.Vector3()), from + at[0], mark);
    }
  }
  /** The view with the train at s, at one end of it. */
  function viewAt(s, end) {
    const view = createOutsideView(track, points, spaces, places, () => []);
    const pose = (front) => {
      view.place({ s: front });
      view.due()?.();
      const at = view.pose(camera, { s: front });
      if (view.underground) add(camera.position, at, front);
      return view.underground;
    };
    view.start();
    view.place({ s });
    view.pose(camera, { s });
    if (end < 0) view.again();
    return { view, pose };
  }

  const first = track.start + TRAIN.lengthM;
  for (const end of [1, -1]) for (const scroll of [0.01, 1, 100]) {
    const { view, pose } = viewAt(first, end);
    let set = false;
    for (let s = first; s < track.length - 1; s += stepM) {
      if (!pose(s) || set) continue;
      view.zoomBy(scroll);
      set = true;
    }
  }
}

/** Every place the camera stands in underground, the tightest first, with the room round it in the models, up to lookM, and what is nearest. To be quicker it measures one place in `oneIn`, in steps that much longer. */
export async function cameraRoom(lookM = LOOK_M, oneIn = 1) {
  const found = new Map();
  const red = LINES.find((line) => line.route === 'red');
  for (const centerline of red.centerlines) await placesOn(centerline, centerline, found, STEP_M * oneIn);
  const all = [...found.values()].filter((_, i) => i % oneIn === 0);
  const { room, what } = await roomRound(Float32Array.from(all.flatMap(({ x, y, z }) => [x, y, z])), lookM);
  all.forEach((place, i) => Object.assign(place, { room: room[i], what: what(i) }));
  return all.sort((p, q) => p.room - q.room);
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const places = await cameraRoom();
  console.log(`${places.length} places`);
  const shown = [];
  for (const place of places) {
    if (shown.length === 10) break;
    if (shown.some((p) => p.way === place.way && Math.abs(p.at - place.at) < 30)) continue;
    shown.push(place);
    console.log(`${place.room.toFixed(2)} m free, ${place.train.toFixed(2)} m from the train: ${place.way}, camera at s ${place.at}, front at ${place.s}${place.beside ? ', on the platform' : ''}: ${place.what}`);
  }
}
