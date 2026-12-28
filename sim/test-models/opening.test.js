// The opening: one unbroken move from the line ahead of the train into the cab (src/views/opening.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { CAR } from '../src/config.js';
import { OPENING, aheadHere, aim, inCab, pathFrom, poseAt } from '../src/views/opening.js';
import { open, stage } from '../test/cameraStage.js';

const AHEAD_M = 12;
const HZ = 60;
const AHEAD = [Math.PI, 0]; // the cab view looking straight ahead, as [yaw, pitch]
const GLASS_Z = -0.17; // the operator's windshield at the eye's height, behind the nose

/** The cameras with the train standing at a stop half way along a line, and the opening begun. */
function atAStop(sections, { running = () => true, calm = false, table = { 'Middle north': AHEAD_M }, side = 'left' } = {}) {
  const station = { name: 'Middle', s_center: 1000, s_platform_start: 893, s_platform_end: 1106, platform_side: side };
  const set = stage(sections, [station], { calm, openingTable: table });
  const s = set.track.stopPoint(set.track.stations.find((st) => st.name === 'Middle'));
  set.frames(2, s);
  set.cameras.open(running);
  return { ...set, s };
}
const UNDERGROUND = [
  { type: 'bored_ring', s0: 0, s1: 893 },
  { type: 'station_platform', s0: 893, s1: 1106 },
  { type: 'bored_ring', s0: 1106, s1: 2000 },
];

/** Every frame of the opening: where the camera is in the car's frame, which way it looks, the view drawn, the lens. */
function film(set) {
  const frames = [];
  const toCar = set.cameras.rig.getWorldQuaternion(new THREE.Quaternion()).invert();
  while (set.cameras.opening !== null) {
    set.frames(1, set.s);
    const { camera } = set.cameras;
    frames.push({
      place: set.at(),
      look: new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion).applyQuaternion(toCar),
      side: new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion).applyQuaternion(toCar),
      view: set.cameras.view,
      fov: camera.fov,
      opacity: set.canvas.style.opacity,
    });
    assert.ok(frames.length < 10 * HZ, 'over in 10 s');
  }
  return frames;
}

/** How many times a list of numbers rises to a peak and falls again: a single hump is 1. */
function humps(values, floor) {
  let count = 0;
  let rising = false;
  for (let i = 1; i < values.length; i++) {
    const step = values[i] - values[i - 1];
    if (step > floor && !rising) {
      rising = true;
      count += 1;
    } else if (step < -floor) rising = false;
  }
  return count;
}

const cabView = (set) => {
  const copy = set.cameras.camera.clone();
  set.cameras.show('cab');
  set.frames(1, set.s);
  return copy.position.distanceTo(set.cameras.camera.position) < 1e-6 && copy.quaternion.angleTo(set.cameras.camera.quaternion) < 1e-6;
};

test('the first picture holds still until the loading screen has faded and a moment more, unless a control hurries it', () => {
  const FADE_S = 0.8; // --fade-long in ui/base.css
  const held = film(atAStop(UNDERGROUND)).filter((f, i, all) => f.place.distanceTo(all[0].place) < 1e-6 && f.look.angleTo(all[0].look) < 1e-6).length / HZ;
  assert.ok(held > FADE_S + 0.3 && held < FADE_S + 0.7, `held ${held.toFixed(2)} s`);
  const set = atAStop(UNDERGROUND);
  set.frames(10, set.s);
  set.cameras.push(0, 0);
  assert.ok(film(set).length <= OPENING.handOverS * HZ + 1, 'a control ends the hold too');
});

test('one move of 4 to 4.5 s: its speed and its turn rate each rise and fall once, with no stop on the way', () => {
  const frames = film(atAStop(UNDERGROUND)).slice(Math.round(OPENING.holdS * HZ)); // after the hold
  const seconds = frames.length / HZ;
  assert.ok(seconds >= 4 && seconds <= 4.5, `${seconds} s`);
  const speeds = frames.slice(1).map((f, i) => f.place.distanceTo(frames[i].place) * HZ);
  const turns = frames.slice(1).map((f, i) => f.look.angleTo(frames[i].look) * HZ);
  const top = Math.max(...speeds);
  assert.equal(humps(speeds, top * 1e-4), 1, 'the speed rises and falls once');
  assert.equal(humps(turns, Math.max(...turns) * 1e-4), 1, 'the turn rate rises and falls once');
  const topTurn = THREE.MathUtils.radToDeg(Math.max(...turns));
  assert.ok(topTurn < 90, `a comfortable turn: ${topTurn.toFixed(0)}°/s at most`);
  assert.ok(speeds[0] < top * 0.01 && speeds.at(-1) < top * 0.01, 'from rest to rest');
  const middle = speeds.slice(Math.round(speeds.length * 0.1), Math.round(speeds.length * 0.9));
  assert.ok(Math.min(...middle) > top * 0.1, 'no pause in the middle');
  assert.ok(top < 8, `a slow push in: ${top.toFixed(1)} m/s at most`);
});

test('it goes one way along one curve that bends one way, never back, never sideways and back, never rolling', () => {
  const frames = film(atAStop(UNDERGROUND));
  for (let i = 1; i < frames.length; i++) {
    const [a, b] = [frames[i - 1].place, frames[i].place];
    assert.ok(b.z <= a.z + 1e-9, `back along the line at frame ${i}`);
    assert.ok(b.x <= a.x + 1e-9, `sideways and back at frame ${i}`);
    assert.ok(Math.abs(frames[i].side.y) < 1e-6, `rolls at frame ${i}`);
  }
  // The view turns one way only, and toward the platform, where the riders are: looking back at the train, a
  // platform on its left is on the view's right.
  for (const [side, toward] of [['left', 1], ['right', -1]]) {
    const turning = film(atAStop(UNDERGROUND, { side }));
    const yaws = turning.map(({ look }) => Math.atan2(-look.x, -look.z));
    const unwrapped = [yaws[0]];
    for (let i = 1; i < yaws.length; i++) unwrapped.push(yaws[i] + 2 * Math.PI * Math.round((unwrapped[i - 1] - yaws[i]) / (2 * Math.PI)));
    for (let i = 1; i < unwrapped.length; i++) assert.ok((unwrapped[i] - unwrapped[i - 1]) * -toward >= -1e-9, `${side}: turns back at frame ${i}`);
    const halfway = turning.reduce((best, f) => (Math.abs(f.look.z) < Math.abs(best.look.z) ? f : best));
    assert.ok(Math.sign(halfway.look.x) === toward, `${side}: looks ${halfway.look.x > 0 ? 'left' : 'right'} half way round`);
  }
});

test('it starts ahead of the train at eye height looking at its front, and the lens opens to the player’s', () => {
  const frames = film(atAStop(UNDERGROUND));
  const first = frames[0];
  assert.ok(Math.abs(first.place.z - AHEAD_M) < 0.05 && Math.abs(first.place.y - OPENING.fromUpM) < 0.05, `${first.place.toArray()}`);
  const toFront = new THREE.Vector3(...OPENING.look).sub(first.place).normalize();
  assert.ok(first.look.angleTo(toFront) < THREE.MathUtils.degToRad(1), 'it looks at the front of the train');
  assert.ok(Math.abs(first.fov - OPENING.lensDeg) < 0.5, `${first.fov}`);
  for (let i = 1; i < frames.length; i++) assert.ok(frames[i].fov >= frames[i - 1].fov - 1e-9, 'the lens only opens');
});

test('it comes into the cab only through the operator’s windshield, already looking ahead, and lands on the cab view with no fade', () => {
  for (const sections of [UNDERGROUND, open(2000)]) {
    const set = atAStop(sections);
    const frames = film(set);
    for (const { place, view } of frames) {
      if (place.z < 0.3) {
        assert.ok(Math.abs(place.x - CAR.eye[0]) < 0.05 && Math.abs(place.y - CAR.eye[1]) < 0.05, `off the eye's line at ${place.toArray()}`);
      }
      assert.equal(view, inCab(place.toArray()) ? 'cab' : 'outside', 'the whole train is drawn until the camera is in the cab');
    }
    const glass = frames.find(({ place }) => place.z < GLASS_Z);
    assert.ok(glass.look.angleTo(new THREE.Vector3(0, 0, 1)) < THREE.MathUtils.degToRad(12), 'facing down the line through the glass');
    assert.ok(frames.every(({ opacity }) => !opacity), 'never a fade');
    assert.equal(set.cameras.view, 'cab');
    set.frames(1, set.s);
    assert.equal(set.cameras.camera.fov, 80, "the player's lens");
    assert.ok(cabView(set), 'the cab view itself, its angle untouched');
  }
});

test('the path keeps in front of the train until the glass, and its start may be nearer where a station has less room', () => {
  for (const aheadM of [12, 10, 8]) {
    const path = pathFrom(aheadM);
    for (let p = 0; p <= 1; p += 0.002) {
      const { place } = poseAt(p, path, CAR.eye, AHEAD, 80);
      const [x, y, z] = place;
      if (z > 0.1) assert.ok(Math.abs(x) < 1.2 && y > 2 && y < 3, `${aheadM} m: outside the line's own room at ${place}`);
    }
    assert.deepEqual(path.start, aim(path.from, OPENING.look));
  }
  const set = atAStop(UNDERGROUND, { table: { 'Middle north': 8 } });
  set.frames(1, set.s);
  assert.ok(Math.abs(set.at().z - 8) < 0.05);
});

test('a control plays the rest of the same move within its hand-over time, and the cab view is the player’s at once', () => {
  const set = atAStop(UNDERGROUND);
  set.frames(2 * HZ, set.s);
  const before = set.at();
  set.cameras.push(0, 0); // as a gamepad's stick does; keys, clicks and the wheel go through window listeners
  const frames = film(set);
  assert.ok(frames.length <= OPENING.handOverS * HZ + 1, `${frames.length} frames`);
  assert.ok(frames[0].place.distanceTo(before) < 1, 'from where it was');
  for (let i = 1; i < frames.length; i++) assert.ok(frames[i].place.z <= frames[i - 1].place.z + 1e-9, 'on along the same way');
  assert.equal(set.cameras.current, 'cab', 'the view stays the one the player is in');
  assert.ok(cabView(set));
});

test('the opening waits behind the black curtain, and is not there with less motion asked for or without room', () => {
  let going = false;
  const set = atAStop(UNDERGROUND, { running: () => going });
  set.frames(60, set.s);
  assert.equal(set.cameras.opening, 0);
  going = true;
  set.frames(60, set.s);
  assert.ok(set.cameras.opening > 0.9 && set.cameras.opening < 1.1, `${set.cameras.opening}`);
  assert.equal(atAStop(UNDERGROUND, { calm: true }).cameras.opening, null);
  assert.equal(atAStop(UNDERGROUND, { table: {} }).cameras.opening, null, 'no room measured: none');
});

test('the HUD waits until the camera is in the cab', async () => {
  const { hudInOpening } = await import('../src/hud.js');
  assert.equal(hudInOpening({ opening: 0 }), 'move');
  assert.equal(hudInOpening({ opening: 6.9 }), 'move');
  assert.equal(hudInOpening({ opening: null }), 'none');
});

test('every Red Line start has the opening, SFO too, where the train starts turned round', async () => {
  const { LINES } = await import('../scripts/intrusions.mjs');
  const { json } = await import('../scripts/room-round.mjs');
  const { createTrack, loadChained } = await import('../src/track.js');
  const { createPlaces } = await import('../src/views/places.js');
  for (const file of LINES.find(({ route }) => route === 'red').centerlines) {
    const data = await loadChained(`/sf/${file}`, json);
    const track = createTrack(data);
    const way = track.modelDir < 0 ? 'south' : 'north';
    const places = createPlaces(track, data);
    for (const station of track.stations) {
      const here = aheadHere(places, track.departurePoint(station), way);
      assert.ok(here, `${station.name} ${way} has no opening`);
      const side = station.platform_side === 'right' ? -1 : 1;
      assert.equal(here.left, station.reverse ? -side : side, `${station.name} ${way}: the side the platform is on`);
    }
  }
});
