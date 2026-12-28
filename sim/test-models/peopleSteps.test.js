// People on stairs and escalators stand on the step under them, not in it.
import test from 'node:test';
import assert from 'node:assert/strict';
import { CAR, STOP, TRAIN } from '../src/config.js';
import { stepUnder } from '../src/peopleFlow.js';
import * as THREE from 'three';
import { onStraightTrack, peopleAt, routeOf } from './peopleStage.js';

const HIGH = { ride: 0.2309, climb: 0.1778 };

test('someone on a stair or escalator stands on the step they are over, or is coming up onto it', () => {
  for (const [mode, high] of Object.entries(HIGH))
    for (let h = -3.2; h <= 3.2; h += 0.01) {
      const stands = stepUnder(h, mode);
      const step = Math.ceil(h / high) * high;
      assert.ok(stands >= h - 0.005 && stands <= step + 0.002, `${mode}: ${stands} at ${h}, under the line or over the step`);
      if (h / high - Math.floor(h / high) > 0.36) assert.ok(Math.abs(stands - step) < 0.002, `${mode}: level on the step at ${h}`);
    }
});

test('nobody jumps: the height runs on smoothly, and at the foot and the top step it is the platform floor', () => {
  for (const mode of Object.keys(HIGH)) {
    assert.ok(Math.abs(stepUnder(0, mode)) < 1e-9);
    for (let h = -3.2; h < 3.2; h += 0.002) assert.ok(Math.abs(stepUnder(h + 0.002, mode) - stepUnder(h, mode)) < 0.012, `${mode} at ${h}`);
  }
});

test('the legs of a walker go as fast as the walker does, on turns and around others too', async () => {
  const { people, frame } = await peopleAt('Montgomery Street');
  const before = new Map();
  let walking = 0, sliding = 0;
  for (let i = 0; i < 60 * 60; i++) {
    frame(i / 60);
    for (const p of people.where()) {
      const was = before.get(p.id);
      before.set(p.id, p);
      if (!was || was.state !== p.state || was.u !== p.u || !/_(walk|run)$/.test(p.clip)) continue;
      walking += 1;
      if (Math.abs(Math.hypot(p.s - was.s, p.l - was.l) * 60 - p.legs) > 0.05) sliding += 1;
    }
  }
  assert.ok(walking > 10000, `only ${walking} frames of walking`);
  assert.ok(sliding / walking < 0.005, `feet slide in ${((100 * sliding) / walking).toFixed(1)} % of the walking frames`);
});

test('people in a line to an exit walk or wait, and do not flick between the two every frame', async () => {
  // At MacArthur everyone off a train follows someone to the stairs. Each switch between walking and standing
  // starts the walk over from its first frame, so a follower who switched every frame looked like a flicker.
  const { people, frame } = await peopleAt('MacArthur');
  const last = new Map();
  let switches = 0, walking = 0;
  for (let i = 0; i < 60 * 70; i++) {
    frame(i / 60);
    for (const p of people.where()) {
      const [before, was] = last.get(p.id) ?? [];
      last.set(p.id, [was, p]);
      if (!before || before.state !== p.state || p.state !== 'alighting') continue;
      walking += 1;
      if (before.clip === p.clip && was.clip !== p.clip) switches += 1; // one frame of another clip
    }
  }
  assert.ok(walking > 3000, `only ${walking} frames of people walking off the train`);
  assert.equal(switches, 0, `${switches} single frames of another clip among people walking off the train`);
});

test('someone who stops in a line to an exit stays stopped a moment, so the walk does not restart in a hitch', async () => {
  // Before the hold, Downtown Berkeley had followers who stopped for under a quarter second and walked on.
  const { people, frame } = await peopleAt('Downtown Berkeley');
  const stops = new Map(); // id -> second the person stopped walking, while getting off
  let short = 0;
  for (let i = 0; i < 60 * 70; i++) {
    const t = i / 60;
    frame(t);
    for (const p of people.where()) {
      const clip = p.clip?.split('_')[1];
      if (p.state !== 'alighting') { stops.delete(p.id); continue; }
      if (clip === 'idle' && !stops.has(p.id)) stops.set(p.id, t);
      if (clip === 'walk' && stops.has(p.id)) {
        if (t - stops.get(p.id) < 0.25) short += 1;
        stops.delete(p.id);
      }
    }
  }
  assert.equal(short, 0, `${short} stops shorter than a quarter second among people walking off the train`);
});

test('nobody walks on the spot: legs that move take the person somewhere', async () => {
  const FPS = 30, SPAN = 6 * FPS;
  const route = routeOf('north');
  const station = route.stations.find((st) => st.name === 'Richmond'); // the end of the line: everyone gets off and leaves by the stairs
  const { people, track } = await onStraightTrack(station, route);
  const camera = new THREE.PerspectiveCamera(100, 3, 0.1, 5000);
  camera.position.set(-60, 8, -station.s_center - 30);
  camera.lookAt(0, 0, -station.s_center);
  camera.updateMatrixWorld();
  camera.matrixWorldInverse.copy(camera.matrixWorld).invert();
  const run = { target: track.stations.indexOf(station) + 1, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  const seen = new Map();
  const stuck = new Set();
  for (let i = 0; i < 200 * FPS; i++) {
    const t = i / FPS;
    Object.assign(run, { clock: t, ...(t > 10 ? { phase: 'finished', doors: 'open' } : { phase: 'running', doors: 'closed' }) });
    run.train.s = track.stopPoint(station) - Math.max(0, 10 - t) * 5;
    const u = t % 100; // and a train on the other track every 100 s, whose riders fill the stairs
    people.update(run, u >= 60 ? [] : [{
      id: `far${Math.floor(t / 100)}`, stationName: station.name, cars: CAR.count, model: CAR, destination: 'Millbrae',
      sMainFront: station.s_center - TRAIN.lengthM / 2, doorTimes: STOP, standing: u > 5 && u < 50, stoodS: u - 5, standLeftS: 50 - u,
    }], camera);
    for (const p of people.where()) {
      const last = seen.get(p.id) ?? seen.set(p.id, []).get(p.id);
      last.push({ s: p.s, l: p.l, u: p.u, walks: /_(walk|run)$/.test(p.clip) });
      if (last.length <= SPAN) continue;
      last.shift();
      if (last.filter((x) => x.walks).length < FPS) continue; // legs moving for less than a second of the six
      if (last.every((x) => Math.hypot(p.s - x.s, p.l - x.l, p.u - x.u) < 0.15)) stuck.add(`${p.id} ${p.state} at s ${p.s.toFixed(1)}`);
    }
  }
  assert.deepEqual([...stuck], []);
});
