// Pausing fades the train's sound out before its player stops, and back in after it starts again. A player
// stopped in the middle of a wave pops, as a page that closes does (leaving.test.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { holdSound } from '../src/audio/firstClick.js';

/** A context that notes suspend and resume, and a gain that notes what is asked of it. */
function player({ state = 'running' } = {}) {
  const asked = [];
  const gain = {
    value: 1,
    cancelScheduledValues: (t) => asked.push(['cancel', t]),
    setTargetAtTime: (v, t) => asked.push(['target', v, t]),
  };
  const context = {
    state,
    currentTime: 5,
    baseLatency: 0.01,
    suspend() {
      asked.push(['suspend']);
      this.state = 'suspended';
      return Promise.resolve();
    },
    resume() {
      asked.push(['resume']);
      this.state = 'running';
      return Promise.resolve();
    },
  };
  return { asked, context, sound: holdSound(context, gain) };
}
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

test('a pause glides the sound to silence and stops the player only once the fade has gone out', async () => {
  const { asked, sound } = player();
  sound.hold();
  assert.deepEqual(asked, [['cancel', 5], ['target', 0, 5]], 'a glide first, no stop yet');
  await wait(100);
  assert.deepEqual(asked.at(-1), ['suspend'], 'stopped after the fade and the sound in hand');
});

test('unpausing starts the player and glides the sound back up', async () => {
  const { asked, sound, context } = player();
  sound.hold();
  await wait(100);
  asked.length = 0;
  sound.release();
  assert.equal(context.state, 'running');
  assert.deepEqual(asked, [['resume'], ['cancel', 5], ['target', 1, 5]]);
});

test('a quick pause and unpause never stops the player and leaves the sound up', async () => {
  const { asked, sound } = player();
  sound.hold();
  sound.release();
  await wait(100);
  assert.ok(!asked.some(([what]) => what === 'suspend'), 'the stop that was waiting is called off');
  assert.deepEqual(asked.at(-1), ['target', 1, 5], 'the last word is the level back up');
});

test('pausing twice waits for one fade, and one unpause brings it back', async () => {
  const { asked, sound, context } = player();
  sound.hold();
  sound.hold();
  await wait(100);
  assert.equal(asked.filter(([what]) => what === 'suspend').length, 1);
  sound.release();
  assert.equal(context.state, 'running');
});

test('unpausing a player stopped by something else (a phone call) starts it too', () => {
  const { asked, sound, context } = player({ state: 'suspended' });
  sound.release();
  assert.equal(context.state, 'running');
  assert.deepEqual(asked.at(-1), ['target', 1, 5]);
});

test('a player that is not playing is not stopped by a pause, but is quiet if it starts during it', async () => {
  const { asked, sound } = player({ state: 'suspended' });
  sound.hold();
  await wait(100);
  assert.deepEqual(asked, [['cancel', 5], ['target', 0, 5]]);
});
