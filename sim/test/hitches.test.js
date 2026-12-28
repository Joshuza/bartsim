// A late frame makes no pop. The page reads the time, is held up for 300 ms, and what it asked for reaches the
// sound's own thread only then. The fake player (fakeAudio.js) takes it as a browser does: a moment already past means
// now. No level may jump, and nothing may be cut off while it can still be heard. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { quietOnLeaving } from '../src/audio/firstClick.js';
import { createHorn } from '../src/audio/horn.js';
import { createClipBank, playOnce } from '../src/audio/layers.js';
import { createPassingPlayer } from '../src/audio/passing.js';
import { FakeContext, recording } from './fakeAudio.js';

const HELD_S = 0.3;
const CLIP = recording(5, 8000);

/**
 * Plays for `seconds` from here, with what is heard (the levels of all that plays, added) compared a moment before and
 * after every frame's doings, and as sounds end.
 */
function play(context, seconds, each = () => {}) {
  for (let t = 0; t < seconds; t += 0.004) {
    const before = context.heard;
    each(t);
    const jump = Math.abs(context.heard - before);
    assert.ok(jump < 0.005, `the level jumps by ${jump.toFixed(2)} at ${context.heardTime.toFixed(2)} s`);
    for (const source of context.sources) {
      if (source.until < context.heardTime + 0.004) assert.ok(context.gainFrom(source) < 0.005, `a sound is cut off at level ${context.gainFrom(source).toFixed(2)}`);
    }
    context.advance(0.004);
  }
}

/** A player that has run for a while, with the page HELD_S behind it. */
function heldUp() {
  const context = new FakeContext();
  context.advance(10);
  context.lateS = HELD_S;
  return context;
}
const at = (moment, act) => {
  let done = false;
  return (t) => {
    if (done || t < moment) return;
    done = true;
    act();
  };
};

test('a one-off sound asked for by a late frame rises from nothing and ends in nothing', () => {
  const context = heldUp();
  play(context, 6, at(0.1, () => playOnce(context, recording(2, 8000), context.destination)));
});

test('a sound set to start later is silent until then: one that starts a sample early must not tick', () => {
  const context = heldUp();
  context.lateS = 0;
  playOnce(context, recording(2, 8000), context.destination, { when: context.currentTime + 0.8 });
  assert.equal(context.heard, 0);
  play(context, 3);
});

test('wheels that stop, or change their place or speed, in a late frame fade', () => {
  const context = heldUp();
  const bank = createClipBank(context, [{ buffer: CLIP, speedMph: 45, gain: 1 }, { buffer: recording(5, 8000), speedMph: 20, gain: 1 }], context.destination);
  let next = 0;
  play(context, 34, (t) => { // a wheel sound begun as the train stops is held for up to 12 s
    if (t < next) return; // a frame every 300 ms
    next = t + HELD_S;
    bank.update(t < 10 ? 45 : t < 20 ? 20 : 0, t > 5 && t < 6 ? 0 : 1);
  });
  assert.equal(context.sources.size, 0);
});

test('the horn, tapped and held', () => {
  const context = heldUp();
  const horn = createHorn(context, context.destination, () => ({ buffer: CLIP, gain: 1 }));
  const doings = [at(0.1, () => horn.press(true)), at(0.2, () => horn.press(false)), at(1, () => horn.press(true)), at(2.5, () => horn.press(false))];
  play(context, 8, (t) => doings.forEach((act) => act(t)));
});

test('the rush of a train that is gone between two frames', () => {
  const context = heldUp();
  const player = createPassingPlayer(context, [{ buffer: CLIP, gain: 1 }], context.destination);
  const train = { id: 'T', level: 1, side: -1, speedMps: 20 };
  let next = 0;
  play(context, 6, (t) => {
    if (t < next) return;
    next = t + HELD_S;
    player.update(t < 2 ? [train] : [], true, null, 20);
  });
  assert.equal(context.sources.size, 0);
});

test('the sound fades as the page goes, with what the player has in hand', () => {
  const context = heldUp();
  context.baseLatency = 0.085;
  const master = context.createGain();
  master.connect(context.destination);
  const source = Object.assign(context.createBufferSource(), { buffer: CLIP, loop: true });
  source.connect(master);
  source.start();
  const page = new EventTarget();
  quietOnLeaving(context, master.gain, page);
  play(context, 0.1, at(0.02, () => page.dispatchEvent(new Event('pagehide'))));
  assert.ok(master.gain.value < 0.01);
});
