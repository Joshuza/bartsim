// The one budget a frame that all spread-out work shares (src/nextFrame.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { frameRoom, frameTook, spend, spendNewShader } from '../src/nextFrame.js';

const settle = () => new Promise((done) => setTimeout(done));

test('work from separate loads shares one budget a frame, which starts again at the next frame', async () => {
  const frames = [];
  globalThis.requestAnimationFrame = (callback) => frames.push(callback);
  try {
    spend(5); // one load did a step of 5 ms in this frame
    let small = false;
    let large = false;
    frameRoom(4).then(() => (small = true)); // another load's 4 ms share is used up
    frameRoom(6).then(() => (large = true)); // a 6 ms share still has room
    await settle();
    assert.equal(small, false);
    assert.equal(large, true);
    for (const callback of frames.splice(0)) callback(); // the next frame
    await settle();
    assert.equal(small, true);
  } finally {
    delete globalThis.requestAnimationFrame;
  }
});

test('a frame with nothing done yet has room however small the share', async () => {
  let ran = false;
  await frameRoom(0).then(() => (ran = true));
  assert.equal(ran, true);
});

for (const [ms, free] of [[100, 1], [16, 3]]) test(`with frames of ${ms} ms, ${free} free after a new shader, whose own cost never reads as a slow computer's`, async () => {
  const frames = [];
  globalThis.requestAnimationFrame = (callback) => frames.push(callback);
  const next = async () => {
    for (const callback of frames.splice(0)) callback();
    await settle();
  };
  let stop = false;
  try {
    frameTook(ms);
    frameTook(ms);
    spend(0);
    await next();
    let built = 0;
    const all = (async () => {
      while (!stop) {
        await frameRoom(3);
        if (stop) return;
        built += 1;
        spendNewShader();
      }
    })();
    await settle();
    const after = [built];
    for (let i = 0; i < 2 * (free + 1); i++) {
      await next();
      after.push(built);
    }
    assert.deepEqual(after, after.map((_, i) => 1 + Math.floor(i / (free + 1))));
    stop = true;
    for (let i = 0; i <= free; i++) await next();
    await all;
  } finally {
    stop = true; // or a failed check leaves the loop above running for good
    frameTook(0);
    delete globalThis.requestAnimationFrame;
  }
});

test('on a slow computer a frame has a share for each 33 ms it takes, so the scenery still comes before the train', async () => {
  const frames = [];
  globalThis.requestAnimationFrame = (callback) => frames.push(callback);
  const next = async () => {
    for (const callback of frames.splice(0)) callback();
    await settle();
  };
  /** How many pictures go up in one frame, where each takes the whole share it is given (scene.js prepare). */
  const uploadsAt = async (...tookMs) => {
    for (const ms of tookMs) frameTook(ms);
    spend(0);
    await next();
    let sent = 0;
    let stop = false;
    const all = (async () => {
      while (!stop) {
        await frameRoom(3);
        if (stop) return;
        sent += 1;
        spend(Infinity);
      }
    })();
    await settle();
    const inOneFrame = sent;
    stop = true;
    await next();
    await all;
    await next();
    return inOneFrame;
  };
  try {
    assert.equal(await uploadsAt(16, 16), 1);
    assert.equal(await uploadsAt(33.4, 33.4), 1, 'the 30 frames a second setting');
    assert.equal(await uploadsAt(16, 300), 1, 'one long frame is a hitch, not a slow computer');
    assert.equal(await uploadsAt(100, 100), 3);
    assert.equal(await uploadsAt(2000, 2000), 6, 'never more than six');
  } finally {
    frameTook(0);
    delete globalThis.requestAnimationFrame;
  }
});
