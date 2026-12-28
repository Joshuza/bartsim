// How the platform's people (src/people.js) spread their work over the frames: the real file with
// made-up bodies on a flat floor, counting what one update does. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { asset, onStraightTrack } from './peopleStage.js';

// Loaded after peopleStage.js, which lets people.js run in node.
const { PLATFORM_CLEAR_M } = await import('../src/people.js');

const station = asset('/sf/centerline.json').stations.find((st) => st.name.startsWith('Montgomery'));

/** Montgomery Street at rush hour on a straight track, with a floor; go(s) runs one frame with the train at s. */
async function platformAtRushHour() {
  const { scene, people } = await onStraightTrack(station);
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: 99, phase: 'running', train: { s: 0, v: 0 } };
  const waiting = () => people.where().filter((p) => p.state === 'waiting').length; // without those coming down the stairs
  const go = (s, clearM) => {
    run.clock += 1 / 60;
    run.train.s = s;
    const before = waiting();
    people.update(run, [], camera, clearM);
    return waiting() - before;
  };
  return { people, go, scene, camera };
}
const COMING = station.s_platform_start - 300;
const GONE = station.s_platform_end + 400;

test('a crowd is made one person a frame while the train is still on its way there', async () => {
  const { people, go, scene } = await platformAtRushHour();
  let searches = 0;
  const { traverse } = scene;
  scene.traverse = (...args) => ((searches += 1), traverse.apply(scene, args));
  const steps = Array.from({ length: 100 }, () => {
    const before = searches;
    const placed = go(COMING);
    return { placed, searched: searches - before };
  });
  assert.ok(people.count > 40, `only ${people.count} people came`);
  assert.equal(Math.max(...steps.map((f) => f.placed)), 1);
  assert.deepEqual(steps[0], { placed: 0, searched: 0 }, 'the first frame only works out who waits where');
  assert.ok(steps.every((f) => !(f.placed && f.searched)), 'nobody is placed in the frame that looks for the floor');
});

test('a crowd is there at once for a player who starts at the platform', async () => {
  const { people, go } = await platformAtRushHour();
  for (let i = 0; i < 20; i++) go(station.s_center);
  assert.ok(people.count > 40, `only ${people.count} people after a third of a second`);
});

test('people stand on the platform height of the table, with no ray down at the station', async () => {
  const { people, go } = await platformAtRushHour();
  const { intersectObjects } = THREE.Raycaster.prototype;
  let rays = 0;
  THREE.Raycaster.prototype.intersectObjects = function (...args) {
    rays += 1;
    return intersectObjects.apply(this, args);
  };
  try {
    for (let i = 0; i < 20; i++) go(station.s_center);
  } finally {
    THREE.Raycaster.prototype.intersectObjects = intersectObjects;
  }
  const waiting = people.where().filter((p) => p.state === 'waiting');
  assert.ok(waiting.length > 40);
  assert.ok(waiting.every((p) => p.u === 0.991), 'Montgomery Street: top 0.991 in peoplePlacement.js PLATFORMS');
  assert.equal(rays, 0, 'the first ray built search trees for the station, 8 ms in one frame');
});

test('a view that stands on the platform keeps a person in sight as it comes close, and hides only one its lens is inside', async () => {
  const { people, go, scene, camera } = await platformAtRushHour();
  for (let i = 0; i < 20; i++) go(station.s_center);
  const someone = scene.getObjectById(people.where().find((p) => p.state === 'waiting').id);
  const seenFrom = (metres) => {
    camera.position.copy(someone.position).add(new THREE.Vector3(0, 1.6, metres));
    go(station.s_center, PLATFORM_CLEAR_M);
    return someone.visible;
  };
  assert.deepEqual([2.4, 1.4, 0.8, 0.5].map(seenFrom), [true, true, true, true], 'zooming in, they stay');
  assert.equal(seenFrom(0.2), false, 'the lens inside them');
  camera.position.copy(someone.position).add(new THREE.Vector3(0, 1.2, 0.2));
  go(station.s_center);
  assert.equal(someone.visible, false, 'the cab and seat views keep their own 1 m');
});

test('the people behind the train go a few at a time, and a new crowd can come after them', async () => {
  const { people, go } = await platformAtRushHour();
  for (let i = 0; i < 100; i++) go(COMING);
  const crowd = people.count;
  const gone = [go(GONE), go(GONE)];
  assert.ok(gone.every((n) => n < 0 && n >= -8), `${gone} of ${crowd} went in the first two frames`);
  for (let i = 0; i < 100; i++) go(COMING); // a restart before the last have gone
  assert.ok(people.count > 40 && people.where().every((p) => p.state === 'waiting' || p.state === 'arriving'));
  for (let i = 0; i < 20; i++) go(GONE);
  assert.equal(people.count, 0);
});
