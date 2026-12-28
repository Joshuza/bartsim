// Riders coming off a stair, and riders at the front of a door's line, as the eye reads them: never walking backwards,
// nor a stand too short to see between two walks.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { WAIT_S } from '../src/peopleOrca.js';
import { onStraightTrack, routeOf } from './peopleStage.js';

const FPS = 20;
const BACK_DEG = 100; // a step this far off where they face is a step backwards
const BACK_RUN = 3; // frames in a row: one alone is a turn, three walk the body backwards for 0.15 s
const STANDING_MPS = 0.08;

/** One stop at a station, doors open from second 20 to 45: each frame, everyone with their place and facing. */
async function stop(name, way, each) {
  const route = routeOf(way);
  const station = route.stations.find((st) => st.name === name);
  const { scene, track, people } = await onStraightTrack(station, route);
  const at = track.stations.indexOf(station) + 1;
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: at, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  const pos = new THREE.Vector3();
  const q = new THREE.Quaternion();
  for (let i = 0; i < 75 * FPS; i++) {
    const t = i / FPS;
    const open = t >= 20 && t < 45;
    Object.assign(run, { clock: t, target: at, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
    run.train.s = track.stopPoint(station) - Math.max(0, 20 - t) * 5;
    people.update(run, [], camera);
    for (const p of people.where()) {
      const obj = scene.getObjectById(p.id);
      if (!obj) continue;
      obj.getWorldPosition(pos);
      const f = new THREE.Vector3(0, 0, 1).applyQuaternion(obj.getWorldQuaternion(q));
      each(t, p, pos.x, pos.y, pos.z, f.x, f.z);
    }
  }
}

// at the foot of a stair the local steering pushed riders past the end of its run-out, and they walked back
// to it facing on: 24th St south and Powell north
for (const [name, way] of [['24th Street / Mission', 'south'], ['Powell Street', 'north']]) {
  test(`${name} ${way}: nobody walks backwards ${BACK_RUN} frames in a row, and the front of a door's line stands a moment before going in`, async () => {
    const last = new Map();
    const runs = [];
    const short = [];
    let walking = 0;
    await stop(name, way, (t, p, x, y, z, fx, fz) => {
      const was = last.get(p.id) ?? { run: 0, kind: null, since: 0 };
      const kind = /_(walk|run)$/.test(p.clip) ? 'walk' : /_idle$/.test(p.clip) ? 'idle' : 'other';
      // a stand at the front of a line between two walks, too short to read as one
      if (kind !== was.kind && was.kind === 'idle' && was.before === 'walk' && kind === 'walk' && p.state === 'boarding' && t - was.since < WAIT_S - 1 / FPS) short.push(`${p.id} at ${t}`);
      const now = { x, y, z, run: 0, kind, since: kind === was.kind ? was.since : t, before: kind === was.kind ? was.before : was.kind };
      last.set(p.id, now);
      if (was.x === undefined || kind !== 'walk') return;
      const dx = x - was.x;
      const dz = z - was.z;
      const step = Math.hypot(dx, dz);
      if (step < STANDING_MPS / FPS) return;
      walking += 1;
      const off = (Math.acos(Math.max(-1, Math.min(1, (fx * dx + fz * dz) / step / Math.hypot(fx, fz)))) * 180) / Math.PI;
      now.run = off > BACK_DEG ? was.run + 1 : 0;
      if (now.run === BACK_RUN) runs.push(`${p.id} ${p.state} at ${t} s ${p.s.toFixed(1)} l ${p.l.toFixed(2)}`);
    });
    assert.ok(walking > 5000, `too few walking frames to tell: ${walking}`);
    assert.deepEqual(runs, [], 'walked backwards');
    assert.deepEqual(short, [], 'stood less than a moment at the front of a line');
  });
}
