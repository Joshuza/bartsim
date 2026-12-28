// When a train's doors open, the riders at the platform decide about it a few a frame. All in one frame took 20 ms at
// Embarcadero, a hitch at every busy stop.
import test from 'node:test';
import assert from 'node:assert/strict';
import { peopleAt } from './peopleStage.js';

const FPS = 60, OPENS_S = 20;
const MOST_A_FRAME = 8; // those who decide (4 a frame), and those who come to a new state on their own then

test('riders decide about a train a few a frame when its doors open', async () => {
  const { people, frame } = await peopleAt('Embarcadero', 'north', '17:30');
  const states = () => new Map(people.where().map((p) => [p.id, p.state]));
  const joined = []; // how many come to a new state in each frame
  let before = null;
  for (let i = 0; i <= (OPENS_S + 1) * FPS; i++) {
    frame(i / FPS);
    if (i < OPENS_S * FPS - 1) continue;
    const now = states();
    if (before) joined.push([...now].filter(([id, state]) => before.has(id) && before.get(id) !== state).length);
    before = now;
  }
  assert.ok(Math.max(...joined) <= MOST_A_FRAME, `${Math.max(...joined)} people changed what they do in one frame`);
  assert.ok(joined.reduce((a, b) => a + b) >= 20, 'a busy platform: many go for the train within its first second');
});
