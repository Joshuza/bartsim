// The walks in the finished models, played as the game plays them: the foot that stands keeps its place on the floor.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { clipAsTold } from '../src/peopleClips.js';
import { loadModel, readPeople } from './peopleModel.js';

// (the women's toes give 8 cm as they leave the floor, the others under 5; it was 12 cm for the men, 36 for the women, 50 for the staff)
const FPS = 60, ON_FLOOR_M = 0.012, SLIDE_MOST_M = 0.09, LOOPS = 3;

/** How far each standing toe moves over the floor under a walker going straight ahead at the clip's speed: the most, in metres. */
function mostSlide(scene, name, clip, mps) {
  const mixer = new THREE.AnimationMixer(scene);
  mixer.clipAction(clip).play();
  const toes = ['Left', 'Right'].map((side) => scene.getObjectByName(`${name}_${side}ToeBase`));
  const paths = toes.map(() => []);
  for (let i = 0; i < clip.duration * LOOPS * FPS; i++) {
    mixer.setTime(i / FPS);
    scene.updateMatrixWorld(true);
    toes.forEach((toe, k) => paths[k].push(toe.getWorldPosition(new THREE.Vector3()).add({ x: 0, y: 0, z: (mps * i) / FPS })));
  }
  mixer.stopAllAction();
  let most = 0;
  for (const path of paths) {
    const low = Math.min(...path.map((p) => p.y));
    let stood = null;
    for (const p of path) {
      if (p.y > low + ON_FLOOR_M) stood = null;
      else most = Math.max(most, Math.hypot(p.x - (stood ??= p).x, p.z - stood.z));
    }
  }
  return most;
}

for (const file of ['people', 'staff'])
  test(`${file}: the foot a walker stands on keeps its place on the floor within ${100 * SLIDE_MOST_M} cm`, async () => {
    const { scene, animations } = await loadModel(file);
    const slides = readPeople(file).map(({ name, clips: { walk } }) => {
      const clip = clipAsTold(animations.find((a) => a.name === `${name}_walk`), walk, scene.getObjectByName(`${name}_Hips`));
      return [name, Number(mostSlide(scene, name, clip, walk.speed_mps).toFixed(3))];
    });
    assert.deepEqual(slides.filter(([, m]) => !(m < SLIDE_MOST_M)), []);
  });

test('every clip starts at once and lasts as long as its file says', async () => {
  const { scene, animations } = await loadModel('people');
  for (const { name, clips } of readPeople('people'))
    for (const [key, info] of Object.entries(clips)) {
      const clip = clipAsTold(animations.find((a) => a.name === `${name}_${key}`), info, scene.getObjectByName(`${name}_Hips`));
      assert.equal(clip.duration, info.duration_s);
      assert.equal(Math.min(...clip.tracks.map((t) => t.times[0])), 0, `${name} ${key}`);
      assert.ok(Math.abs(Math.max(...clip.tracks.map((t) => t.times.at(-1))) - info.duration_s) < 1e-3, `${name} ${key}`);
    }
});

test('a body without legs, or a clip of one key, is left as it is', () => {
  const rig = new THREE.Object3D();
  const hips = new THREE.Object3D();
  hips.name = 'staff09_Hips';
  rig.add(hips);
  const clip = clipAsTold(new THREE.AnimationClip('staff09_walk', 1, [new THREE.QuaternionKeyframeTrack('staff09_Hips.quaternion', [0.5], [0, 0, 0, 1])]), { duration_s: 2, speed_mps: 1 }, hips);
  assert.deepEqual([...clip.tracks[0].times], [0]);
  assert.deepEqual([...clip.tracks[0].values], [0, 0, 0, 1]);
});
