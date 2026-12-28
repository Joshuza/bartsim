// Nobody is drawn in the rest pose, arms out sideways, before their animation's first step: the real src/people.js
// runs Embarcadero, northbound, with the clock stopped, as when the game is paused while a station loads. Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { peopleAt } from './peopleStage.js';

test('everyone placed is posed at once, even far off with the clock stopped', async () => {
  const posed = new Set();
  const update = THREE.AnimationMixer.prototype.update;
  THREE.AnimationMixer.prototype.update = function (dt) {
    posed.add(this.getRoot().id);
    return update.call(this, dt);
  };
  try {
    const { people, frame } = await peopleAt('Embarcadero', 'north');
    for (let f = 0; f < 5; f++) frame(0); // the camera stays kilometres off, where people step 5 times a second
    const placed = people.where();
    assert.ok(placed.length > 5, `${placed.length} people placed`);
    assert.deepEqual(placed.filter((p) => !posed.has(p.id)).map((p) => `${p.station} ${p.state} ${p.clip}`), [], 'nobody stands in the rest pose');
  } finally {
    THREE.AnimationMixer.prototype.update = update;
  }
});
