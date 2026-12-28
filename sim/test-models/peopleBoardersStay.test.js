// A boarder the picture has in sight is never taken away in front of it. In a packed car the place a boarder was
// sent on to could be taken by the time they got there, and with only one walk on allowed they were let go in plain
// sight, 1.7 m from a passenger's eye. Now one whose place is taken walks on to the next free one, a few times at most,
// and else stands where they are; one the car cannot take on stands on until out of sight. Here the car's riders
// (riders.js) are stood in for by a car full in the worst ways: every place it offers is taken before the boarder gets
// there, or nowhere is free, or it takes them on only close to others, or not at all. Where no car is drawn (riders.js
// gives null) they are let go as before: the car's inside is not drawn there.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { onStraightTrack, routeOf } from './peopleStage.js';

const FPS = 20;
const [OPENS_S, SHUTS_S, END_S] = [20, 45, 60];
const IN_CAR = new Set(['boarding', 'settling']);
const NAME = 'Embarcadero';

test('in a full car a boarder in sight walks on to a free place or stands where they are, and never vanishes', async () => {
  const station = routeOf('north').stations.find((st) => st.name === NAME);
  const { scene, track, people } = await onStraightTrack(station, routeOf('north'), '17:30');
  const at = track.stations.indexOf(station) + 1;
  // the eye high over the station sees all of it: whoever is taken away is taken away in sight
  const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
  camera.position.set(0, 60, -station.s_center);
  camera.lookAt(0, 0, -station.s_center);
  camera.updateMatrixWorld();
  const order = new Map(); // model id: the how-manyth boarder to ask (model ids all share factors, so not the id itself)
  const nth = (id) => order.get(id) ?? order.set(id, order.size).get(id);
  const who = (point) => nth(people.where().find((q) => scene.getObjectById(q.id)?.position.distanceTo(point) < 1e-9)?.id);
  const tookOn = new Set();
  const noCar = new Set();
  const onlyCrowded = new Set();
  const asked = { nowhere: 0, taken: 0, here: 0, noCar: 0, crowded: 0, refused: 0 };
  people.handOverTo({
    standingFor(name, point) { // point: where the boarder's model stands
      const n = who(point);
      const kind = n % 4;
      if (kind === 3) { asked.noCar++; noCar.add(n); return null; } // no car drawn here
      if (kind === 0) { asked.nowhere++; return { clip: 'idle', to: 'here', crowded: true }; } // nowhere free within reach
      if (kind === 2) { asked.here++; return { clip: 'idle', to: 'here' }; }
      asked.taken++; // a place further on, which somebody takes before they get there
      return { clip: 'idle', to: point.clone().add(new THREE.Vector3(0, 0, -0.6)) };
    },
    takeOn(obj, name, crowded) {
      const n = nth(obj.id);
      if (crowded) asked.crowded++;
      if (n % 7 === 6) { asked.refused++; return false; } // the car cannot take them on at all
      if (n % 5 === 2) onlyCrowded.add(n);
      if (n % 5 === 2 && !crowded) { asked.refused++; return false; } // a rider stands within reach: only close to others
      tookOn.add(obj.id);
      return true;
    },
    leaverAt: () => null,
  });
  const run = { clock: 0, target: at, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  const vanished = [];
  const boarders = new Set();
  let was = new Map();
  for (let f = 0; f <= END_S * FPS; f++) {
    const t = f / FPS;
    const open = t >= OPENS_S && t < SHUTS_S;
    Object.assign(run, { clock: t, target: at, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
    run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
    people.update(run, [], camera);
    const now = new Map(people.where().filter((q) => q.station === NAME).map((q) => [q.id, q.state]));
    for (const [id, state] of was) {
      if (!IN_CAR.has(state)) continue;
      boarders.add(id);
      // gone, or the same model placed anew as someone else in the same frame (models are reused)
      const gone = !now.has(id) || !IN_CAR.has(now.get(id));
      if (gone && !tookOn.has(id) && !noCar.has(nth(id))) vanished.push(`${id} ${state} at ${t.toFixed(2)} s`);
    }
    was = now;
  }
  assert.ok(boarders.size > 10 && asked.nowhere && asked.taken && asked.here && asked.noCar && asked.refused, `saw too little: ${boarders.size} boarders, ${JSON.stringify(asked)}`);
  assert.deepEqual(vanished, []);
  // one taken on only close to others is taken on in the end, not kept standing till the train goes
  const kept = [...onlyCrowded].filter((n) => ![...tookOn].some((id) => nth(id) === n));
  assert.deepEqual(kept, [], `refused unless close: ${onlyCrowded.size}`);
});
