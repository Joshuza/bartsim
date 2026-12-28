// The copies of the people's material lent out in the doorways (src/people.js lightEveryone): no more are made than are ever
// in doorways at once, also when one person steps in and another steps clear in the same frame, whoever comes first in the
// list. All 16 people share one material here, as in the game. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { pastEdge } from '../src/peopleFlow.js';
import { floorOf, onStraightTrack, redStation } from './peopleStage.js';

const [OPENS_S, SHUTS_S, ENDS_S] = [20, 45, 60];

/** The people with one material for all, as the game's model has it; made-up bodies have one each. */
async function sharingOneMaterial(make) {
  const { bodies } = globalThis.testPeople;
  const shared = new THREE.MeshStandardMaterial();
  globalThis.testPeople.bodies = (url) => {
    const root = bodies(url);
    root.traverse((o) => { if (o.isMesh) o.material = shared; });
    return root;
  };
  try {
    return await make();
  } finally {
    globalThis.testPeople.bodies = bodies;
  }
}

for (const name of ['Embarcadero', 'Powell Street', 'MacArthur']) {
  for (const fps of [10, 30, 60]) {
    test(`${name}, ${fps} fps: a copy given back in a frame is lent again in that frame, and nobody in a doorway is without one`, async () => {
      const station = redStation(name);
      const { scene, track, people } = await sharingOneMaterial(() => onStraightTrack(station));
      const camera = new THREE.PerspectiveCamera(150, 1, 0.1, 2000);
      camera.position.set(0, 200, -station.s_center);
      camera.up.set(0, 0, -1);
      camera.lookAt(0, 0, -station.s_center);
      camera.updateMatrixWorld();
      people.handOverTo({ standingFor: () => ({ clip: 'idle', to: 'here' }), takeOn: () => true });
      const run = { service: { line: 'Red' }, train: { s: 0, v: 0 }, target: 1 };
      const { platform } = floorOf(name);
      let most = 0;
      for (let i = 0; i < ENDS_S * fps; i++) {
        const t = i / fps;
        const open = t >= OPENS_S && t < SHUTS_S;
        Object.assign(run, { clock: t, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
        run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
        people.update(run, [], camera);
        const lent = [];
        scene.traverse((o) => { if (o.isSkinnedMesh && o.material.userData.base) lent.push(o.material); });
        assert.equal(new Set(lent).size, lent.length, `second ${t.toFixed(2)}: two people share a copy`);
        assert.ok(lent.every((copy) => copy.userData.boarded.value > 0), `second ${t.toFixed(2)}: someone clear of the doorway keeps a copy`);
        for (const p of people.where()) {
          const into = p.side ? pastEdge(platform, p.side, p.l) : 0;
          const lit = scene.getObjectById(p.id).getObjectByProperty('isSkinnedMesh', true).material.userData.boarded?.value ?? 0;
          assert.equal(lit > 0, into > 0, `second ${t.toFixed(2)}: ${p.id} (${p.state}) is ${into.toFixed(2)} m past the edge and lit ${lit.toFixed(2)}`);
        }
        most = Math.max(most, lent.length);
        const { made } = people.doorwayCopies();
        assert.equal(made, most, `second ${t.toFixed(2)}: ${made} copies made, ${most} at most in doorways at once`);
      }
      const { made, spare } = people.doorwayCopies();
      assert.ok(made > 0 && spare === made, `${spare} of ${made} copies given back once nobody is in a doorway`);
    });
  }
}
