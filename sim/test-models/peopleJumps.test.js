// The platform's people (src/people.js) through a stop and its door close: nobody moves farther in one frame than a
// person can. The real file with made-up bodies on a flat floor (peopleStage.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { peopleCopy } from '../src/peopleLight.js';
import { PLATFORMS } from '../src/peoplePlacement.js';
import { asset, onStraightTrack, peopleAt, redStation } from './peopleStage.js';

const FPS = 30;
const MOST_M = 6 / FPS; // a sprint: a step past this in one frame is a jump

test('nobody on the platform jumps in a frame, boarding, leaving the train or as the doors shut', async () => {
  for (const name of ['Embarcadero', 'Montgomery Street', 'Powell Street', '19th Street Oakland', 'MacArthur']) {
    const { people, frame } = await peopleAt(name);
    const was = new Map(); // id: where they were and on which frame
    for (let i = 0; i < 60 * FPS; i++) {
      frame(i / FPS);
      for (const p of people.where()) {
        const w = was.get(p.id);
        // a released person's id comes back with a newcomer, who starts out arriving
        const same = w && w.i === i - 1 && !(p.state === 'arriving' && w.state !== 'arriving');
        if (same) {
          const d = Math.hypot(p.s - w.s, p.l - w.l, p.u - w.u);
          assert.ok(d <= MOST_M, `${name}, second ${(i / FPS).toFixed(2)}: ${p.id} (${w.state} to ${p.state}) moved ${d.toFixed(2)} m in a frame`);
        }
        was.set(p.id, { s: p.s, l: p.l, u: p.u, state: p.state, i });
      }
    }
  }
});

// A boarder whom the picture has in sight at the end of their walk is handed over to the car's riders (riders.js takeOn)
// once they have stood still there, instead of vanishing in front of the passenger. The eye here sees the whole
// station, so every boarder who reaches the car is in sight.
const REUSED_M = 1; // further than anyone walks in a frame
test('a boarder in sight stands still in the car and becomes one of its riders, nobody vanishes in sight', async () => {
  const [OPENS_S, SHUTS_S] = [20, 45];
  for (const name of ['Embarcadero', 'Powell Street']) {
    const station = redStation(name);
    const { track, people } = await onStraightTrack(station);
    const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
    camera.position.set(0, 200, -station.s_center);
    camera.up.set(0, 0, -1);
    camera.lookAt(0, 0, -station.s_center);
    camera.updateMatrixWorld();
    const taken = new Map(); // id: where the body was handed over
    people.handOverTo({
      standingFor: () => ({ clip: 'idle', to: 'here' }),
      takeOn: (obj, person) => { taken.set(obj.id, { at: obj.position.clone(), person }); return true; },
    });
    const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: 0, v: 0 } };
    const was = new Map();
    const settled = new Map(); // id: where they stood still, and since when
    let handed = 0;
    for (let i = 0; i < 60 * FPS; i++) {
      const t = i / FPS;
      const open = t >= OPENS_S && t < SHUTS_S;
      Object.assign(run, { clock: t, target: 1, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
      run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
      taken.clear();
      people.update(run, [], camera);
      const now = new Map(people.where().map((p) => [p.id, p]));
      for (const [id, w] of was) {
        const p = now.get(id);
        // a body given to someone new appears far off, at a stair; one short of the doors when they shut walks back as
        // 'arriving' from where they stand (backToWaiting), and is still there
        const gone = !p || (p.state === 'arriving' && w.state !== 'arriving' && Math.hypot(p.s - w.s, p.l - w.l) > REUSED_M);
        if (w.state === 'boarding') assert.ok(!gone || taken.has(id), `${name}, second ${t.toFixed(2)}: boarder ${id} vanished in sight`);
        if (w.state !== 'settling') continue;
        if (gone) {
          assert.ok(taken.has(id), `${name}, second ${t.toFixed(2)}: ${id} let go without becoming a rider`);
          assert.ok(t - settled.get(id).t >= 0.5 - 1e-6, `${name}: ${id} handed over after ${(t - settled.get(id).t).toFixed(2)} s, before standing still`);
          handed++;
        } else {
          const s0 = settled.get(id);
          assert.ok(Math.hypot(p.s - s0.s, p.l - s0.l, p.u - s0.u) < 1e-6, `${name}: ${id} moved while standing still`);
        }
      }
      for (const [id, p] of now) if (p.state === 'settling' && !settled.has(id)) settled.set(id, { s: p.s, l: p.l, u: p.u, t });
      for (const id of taken.keys()) settled.delete(id);
      was.clear();
      for (const [id, p] of now) was.set(id, p);
    }
    assert.ok(handed > 0, `${name}: some boarders became riders`);
  }
});

// Through a doorway someone goes from the platform's light to a rider's (people.js lightThrough): smoothly, never in one
// frame, all the way a rider's by the time a boarder becomes one, and back to the platform's for those getting off.
test('boarders and those getting off change light gradually in the doorway, and are lit as riders inside the car', async () => {
  const [OPENS_S, SHUTS_S] = [20, 45];
  const MOST_STEP = 0.2; // of the way from one light to the other, in a frame: a sprint through the doorway is about 0.17
  for (const name of ['Embarcadero', 'MacArthur']) {
    const station = redStation(name);
    const { scene, track, people } = await onStraightTrack(station);
    const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
    camera.position.set(0, 200, -station.s_center);
    camera.up.set(0, 0, -1);
    camera.lookAt(0, 0, -station.s_center);
    camera.updateMatrixWorld();
    const lightOf = (obj) => obj.getObjectByProperty('isSkinnedMesh', true).material.userData.boarded?.value ?? 0;
    // as the game's model has it (textures.js decodeColourInShader); made-up bodies have no colour picture
    people.material.defines = { ...people.material.defines, DECODE_VIDEO_TEXTURE: '' };
    people.material.needsUpdate = true;
    const handed = [];
    people.handOverTo({ standingFor: () => ({ clip: 'idle', to: 'here' }), takeOn: (obj) => { handed.push(lightOf(obj)); return true; } });
    const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: 0, v: 0 } };
    const was = new Map();
    const seen = { boarding: 0, alighting: 0 };
    const most = new Map(); // by the material they share (one in the game, one a look here), the most in doorways at once
    const copies = new Set(); // the doorway copies, to compare at 0 with the platform's material
    for (let i = 0; i < 60 * FPS; i++) {
      const t = i / FPS;
      const open = t >= OPENS_S && t < SHUTS_S;
      Object.assign(run, { clock: t, target: 1, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
      run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
      people.update(run, [], camera);
      const now = new Map();
      for (const p of people.where()) {
        const light = lightOf(scene.getObjectById(p.id));
        now.set(p.id, { light, state: p.state });
        const w = was.get(p.id);
        if (light > 0 && p.state in seen) seen[p.state]++;
        if (!w || (p.state === 'arriving' && w.state !== 'arriving')) continue; // a released id comes back with a newcomer
        assert.ok(Math.abs(light - w.light) <= MOST_STEP, `${name}, second ${t.toFixed(2)}: ${p.id} (${w.state} to ${p.state}) light ${w.light.toFixed(2)} to ${light.toFixed(2)} in a frame`);
      }
      const inDoorways = new Map();
      scene.traverse((o) => {
        const base = o.isSkinnedMesh && o.material.userData.base;
        if (!base) return;
        inDoorways.set(base, (inDoorways.get(base) ?? 0) + 1);
        copies.add(o.material);
      });
      for (const [base, n] of inDoorways) most.set(base, Math.max(most.get(base) ?? 0, n));
      was.clear();
      for (const [id, v] of now) was.set(id, v);
    }
    assert.ok(copies.size > 0, `${name}: copies to compare`);
    for (const copy of copies) assert.deepEqual(asOnThePlatform(copy), asOnThePlatform(copy.userData.base), `${name}: a doorway copy at 0 is drawn as the platform's material`);
    const { made, spare } = people.doorwayCopies();
    const needed = [...most.values()].reduce((sum, n) => sum + n, 0);
    assert.ok(made <= needed, `${name}: ${made} copies of the material where ${needed} were ever in doorways at once, by material`);
    assert.equal(spare, made, `${name}: every copy given back once nobody is in a doorway`);
    assert.ok(seen.boarding > 0 && seen.alighting > 0, `${name}: boarders and those getting off went through the doorways`);
    assert.ok(handed.length > 0 && handed.every((light) => light === 1), `${name}: lit as riders when they became riders: ${handed}`);
  }
});

// What a material draws with at boarded 0: its defines, with those of the doorway (people.js throughDoor) as they are
// at 0, and the settings the shader reads. The defines were left out of the copy once, and its colours stepped.
function asOnThePlatform(material) {
  const { BOARDING, SKY_SHARE, ...defines } = material.defines;
  const atZero = SKY_SHARE === undefined || SKY_SHARE.replace(/mix\( 1\.0, [\d.]+, boarded \)/, '1.0') === '1.0';
  const keys = ['type', 'map', 'emissiveMap', 'normalMap', 'roughness', 'metalness', 'envMapIntensity', 'transparent', 'alphaTest', 'side', 'onBeforeCompile'];
  return { defines, atZero, ...Object.fromEntries(keys.map((k) => [k, material[k]])), color: material.color.getHex(), emissive: material.emissive.getHex() };
}

test("the riders' and the doorway's copies of the people's material keep its defines and its light", () => {
  const people = new THREE.MeshStandardMaterial({ color: 0x806040 });
  people.defines = { ...people.defines, DECODE_VIDEO_TEXTURE: '' }; // textures.js: their sRGB colours turned to linear
  people.onBeforeCompile = () => {};
  const copy = peopleCopy(people, { SKY_SHARE: '0.25' });
  assert.deepEqual(copy.defines, { ...people.defines, SKY_SHARE: '0.25' });
  assert.equal(copy.onBeforeCompile, people.onBeforeCompile);
  assert.equal(copy.color.getHex(), people.color.getHex());
});

// One getting off comes from the riders already in the car (riders.js leaverAt): the nearest standing hands free, in
// their own body and place and facing their way; they stand a moment as the rider did, then walk out. Before,
// they appeared from nothing in the aisle, in front of a passenger standing in the car.
test('one getting off is a rider of the car, who stands where they stood and then walks out', async () => {
  const [OPENS_S, SHUTS_S] = [20, 45];
  const name = asset('/people/people.json').people[0].name;
  for (const at of ['Embarcadero', 'Powell Street']) {
    const station = redStation(at);
    const { scene, track, people } = await onStraightTrack(station);
    const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
    camera.position.set(0, 200, -station.s_center);
    camera.up.set(0, 0, -1);
    camera.lookAt(0, 0, -station.s_center);
    camera.updateMatrixWorld();
    let offered = []; // where riders stood who were offered to get off this frame
    let taken = 0;
    const leaverAt = (doorway) => {
      const matrix = new THREE.Matrix4().makeRotationY(Math.PI / 2).setPosition(doorway.x, doorway.y, doorway.z - 0.8);
      offered.push(matrix);
      return { name, clip: 'idle', matrix, take: () => taken++ };
    };
    people.handOverTo({ standingFor: () => null, takeOn: () => false, leaverAt });
    const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: 0, v: 0 } };
    const rising = new Map(); // id: where they first stood, and when
    let walkedOut = 0;
    for (let i = 0; i < 60 * FPS; i++) {
      const t = i / FPS;
      const open = t >= OPENS_S && t < SHUTS_S;
      Object.assign(run, { clock: t, target: 1, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
      run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
      offered = [];
      people.update(run, [], camera);
      for (const p of people.where()) {
        const obj = scene.getObjectById(p.id);
        const first = rising.get(p.id);
        if (p.state === 'rising' && !first) {
          const place = offered.find((m) => new THREE.Vector3().setFromMatrixPosition(m).distanceTo(obj.position) < 1e-3);
          assert.ok(place, `${at}, second ${t.toFixed(2)}: ${p.id} came off the train where no rider stood`);
          assert.ok(Math.abs(obj.rotation.y - Math.PI / 2) < 1e-3, `${at}: ${p.id} faces ${obj.rotation.y.toFixed(3)}, not the rider's way`);
          assert.equal(p.variant, 0, `${at}: ${p.id} in another body than the rider's`);
          rising.set(p.id, { at: obj.position.clone(), t });
        } else if (p.state === 'rising') {
          assert.ok(obj.position.distanceTo(first.at) < 1e-6, `${at}: ${p.id} moved while standing as the rider did`);
        } else if (first && !first.out && p.state === 'alighting') {
          assert.ok(t - first.t >= 0.5 - 1e-6, `${at}: ${p.id} set off after ${(t - first.t).toFixed(2)} s`);
          first.out = true;
          walkedOut++;
        }
      }
    }
    assert.ok(rising.size > 0 && walkedOut > 0, `${at}: riders got off (${rising.size}, ${walkedOut} walked out)`);
    assert.equal(taken, rising.size, `${at}: each who got off was taken out of the car once`);
  }
});

// With no rider to come from, one getting off starts only where the picture does not have them in sight: seen from in the
// train, in the aisle on the other side of the door, or they do not come at all (one popped in 3.5 m away).
test('seen from inside the train, nobody getting off appears in the picture', async () => {
  const [OPENS_S, SHUTS_S] = [20, 45];
  for (const at of ['Embarcadero', 'Powell Street']) {
    const station = redStation(at);
    const { scene, track, people } = await onStraightTrack(station);
    const { top } = PLATFORMS[station.name] ?? asset('/people/platforms_red.json').stations[station.name].platform;
    const camera = new THREE.PerspectiveCamera(70, 16 / 9, 0.1, 500);
    camera.position.set(0, top + 1.6, -station.s_center); // standing in the aisle of a car, looking along it
    camera.lookAt(0, top + 1.2, -station.s_center - 10);
    camera.updateMatrixWorld();
    const picture = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const sphere = new THREE.Sphere(new THREE.Vector3(), 2);
    people.handOverTo({ standingFor: () => null, takeOn: () => false, leaverAt: () => null });
    const run = { clock: 0, target: 1, service: { line: 'Red' }, train: { s: 0, v: 0 } };
    let was = new Map();
    let off = 0;
    for (let i = 0; i < 60 * FPS; i++) {
      const t = i / FPS;
      const open = t >= OPENS_S && t < SHUTS_S;
      Object.assign(run, { clock: t, target: 1, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
      run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
      people.update(run, [], camera);
      const now = new Map(people.where().map((p) => [p.id, p.state]));
      for (const [id, state] of now) {
        if (state !== 'alighting' || was.get(id) === 'alighting') continue;
        off++;
        sphere.center.copy(scene.getObjectById(id).position).y += 1;
        assert.ok(!picture.intersectsSphere(sphere), `${at}, second ${t.toFixed(2)}: ${id} got off where the picture has them in sight`);
      }
      was = now;
    }
    assert.ok(off > 0, `${at}: some got off out of sight`);
  }
});
