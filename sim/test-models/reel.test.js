// The reel behind the menu (src/ui/reel.js) and how its camera moves are worked out (scripts/reel-shots.mjs).
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ALWAYS, SHADOWS } from '../scripts/reel-further.mjs';
import { eased, pose, SHOTS } from '../scripts/reel-shots.mjs';
import { CUT, HELD_FRAMES } from '../scripts/reel-cut.mjs';

let page;
/** Just enough of a page for the reel: a tab that can hide, and a video that counts its plays. */
beforeEach(() => {
  page = { reduced: false, listeners: {} };
  globalThis.document = { hidden: false, addEventListener: (name, f) => (page.listeners[name] = f), createElement: () => ({}) };
  globalThis.window = { matchMedia: () => ({ matches: page.reduced }) };
  Object.defineProperty(globalThis, 'navigator', { value: {}, configurable: true });
});
const fakeVideo = () => {
  const classes = new Set();
  return {
    paused: true, sources: [], loads: 0, classes,
    classList: { add: (name) => classes.add(name), remove: (name) => classes.delete(name) },
    get childElementCount() { return this.sources.length; },
    append(source) { this.sources.push(source); },
    replaceChildren() { this.sources = []; },
    buffered: { length: 0 }, duration: 28,
    heard: {},
    addEventListener(name, f) { (this.heard[name] ??= []).push(f); },
    tell(name) { for (const f of this.heard[name] ?? []) f(); },
    onready() { this.tell('canplaythrough'); },
    arrive(seconds) { this.buffered = { length: 1, end: () => seconds }; this.tell('progress'); },
    load() { this.loads += 1; },
    play() { this.paused = false; return Promise.resolve(); },
    pause() { this.paused = true; },
    currentTime: 0,
    requestVideoFrameCallback(f) { this.next = f; },
    frame() { const f = this.next; this.next = null; f?.(0, { mediaTime: this.currentTime }); },
  };
};
const { createReel } = await import('../src/ui/reel.js');

test('the reel waits for the whole clip, then plays over the still picture', async () => {
  const video = fakeVideo();
  const reel = createReel(video);
  reel.show(true);
  reel.load('/ui/reel');
  assert.ok(video.paused && !video.classes.has('on'));
  video.onready();
  await null;
  assert.ok(!video.paused && video.classes.has('on'));
});

test('the game\'s files wait for the reel, and no longer than its head start', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const waits = (load) => { const state = { over: false }; load.then(() => (state.over = true)); return state; };
  const settled = () => new Promise((resolve) => setImmediate(resolve));
  const [quick, slow] = [fakeVideo(), fakeVideo()];
  const [quickWait, slowWait] = [quick, slow].map((video) => waits(createReel(video).load('/ui/reel')));
  quick.onready();
  quick.arrive(10);
  await settled();
  assert.equal(quickWait.over, false, 'it can play, but the rest could still be held up');
  quick.arrive(28);
  await settled();
  assert.deepEqual([quickWait.over, slowWait.over], [true, false]);
  t.mock.timers.tick(3000);
  await settled();
  assert.ok(slowWait.over);
});

test('the reel is fetched once, AV1 offered before HEVC and H.264', () => {
  const video = fakeVideo();
  const reel = createReel(video);
  reel.load('/ui/reel');
  reel.load('/ui/reel');
  assert.equal(video.loads, 1);
  assert.deepEqual(video.sources.map((s) => s.src.match(/_(\w+)\.mp4/)[1]), ['av1', 'hevc', 'h264']);
});

/** The versions offered once the browser has said which 1440p ones it decodes smoothly and power-efficiently. */
async function offeredWhen(decodingInfo) {
  Object.defineProperty(globalThis, 'navigator', { value: { mediaCapabilities: { decodingInfo } }, configurable: true });
  const video = fakeVideo();
  const reel = createReel(video);
  reel.load('/ui/reel');
  reel.load('/ui/reel');
  assert.equal(video.sources.length, 0, 'nothing is fetched while the browser is asked');
  await new Promise((resolve) => setImmediate(resolve));
  return { kinds: video.sources.map((s) => s.src.match(/_(\w+)\.mp4/)[1]), loads: video.loads };
}

test('a 1440p film is offered only where the browser decodes it smoothly and power-efficiently', async () => {
  const answer = (efficient) => async ({ video }) => ({ supported: true, smooth: true, powerEfficient: efficient(video.contentType) });
  assert.deepEqual(await offeredWhen(answer(() => true)), { kinds: ['av1', 'hevc', 'h264'], loads: 1 });
  assert.deepEqual(await offeredWhen(answer((type) => !type.includes('av01'))), { kinds: ['hevc', 'h264'], loads: 1 }, 'no AV1 hardware');
  assert.deepEqual(await offeredWhen(answer(() => false)), { kinds: ['h264'], loads: 1 }, 'neither');
  assert.deepEqual(await offeredWhen(async () => { throw new TypeError('no'); }), { kinds: ['av1', 'hevc', 'h264'], loads: 1 }, 'a failed question offers all');
});

test('a film still being chosen when Drive is pressed is never fetched', async () => {
  Object.defineProperty(globalThis, 'navigator', { value: { mediaCapabilities: { decodingInfo: async () => ({ smooth: true, powerEfficient: true }) } }, configurable: true });
  const video = fakeVideo();
  const reel = createReel(video);
  reel.load('/ui/reel');
  reel.giveWay();
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual([video.sources.length, video.loads], [0, 0]);
});

test('Drive drops a film that cannot play through yet, and one that plays goes on behind the loading screen', async () => {
  const [late, playing, allIn] = [fakeVideo(), fakeVideo(), fakeVideo()];
  for (const video of [late, playing, allIn]) {
    const reel = createReel(video);
    reel.show(true);
    reel.load('/ui/reel');
    if (video !== late) video.onready();
    if (video === playing) video.arrive(12);
    if (video === allIn) video.arrive(28);
    await new Promise((resolve) => setImmediate(resolve));
    reel.giveWay();
  }
  assert.deepEqual([late.sources.length, late.loads], [0, 2], 'load() without a source ends the download');
  for (const film of [playing, allIn]) assert.deepEqual([film.sources.length, film.loads, film.paused, film.classes.has('on')], [3, 1, false, true]);
});

/** A film whose line brings in this many seconds of it a second, for so long. */
async function comesIn(t, rate, seconds, { answersAfterS = 0, plays = Infinity } = {}) {
  const video = fakeVideo();
  const reel = createReel(video);
  reel.show(true);
  reel.load('/ui/reel');
  for (let s = 0.5; s <= seconds; s += 0.5) {
    t.mock.timers.tick(500);
    if (s > answersAfterS && video.sources.length) video.arrive(Math.min(28, (s - answersAfterS) * rate));
    if (s === plays && video.sources.length) video.onready();
    await null;
  }
  return video;
}
const dropped = (video) => video.sources.length === 0 && video.paused && !video.classes.has('on');

test('a film that comes in slower than it plays is dropped and the still stays; any faster line keeps it', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
  t.mock.method(performance, 'now', () => Date.now());
  assert.ok(dropped(await comesIn(t, 0.7, 5)));
  assert.ok(!dropped(await comesIn(t, 0.7, 2.5)), 'not before its head start is over');
  assert.ok(!dropped(await comesIn(t, 1.2, 60)), 'just fast enough');
  assert.ok(!dropped(await comesIn(t, 4, 60, { plays: 4 })));
  assert.ok(!dropped(await comesIn(t, 4, 60, { answersAfterS: 5 })), 'a slow answer is no slow line');
  assert.ok(!dropped(await comesIn(t, 1, 6, { answersAfterS: 20 })), 'nothing in yet, so nothing measured');
  assert.ok(!dropped(await comesIn(t, 0.7, 9, { plays: 2 })), 'the browser may stop fetching ahead of a film that plays');
});

test('a film that runs out while it plays is dropped, and one that jumps back to its start is not', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] });
  t.mock.method(performance, 'now', () => Date.now());
  const video = await comesIn(t, 2, 4, { plays: 2 });
  video.currentTime = 0;
  video.tell('waiting');
  assert.ok(!dropped(video));
  video.currentTime = 8;
  video.tell('waiting');
  assert.ok(dropped(video));
});

test('the reel stops while the tab is hidden and goes on afterwards', () => {
  const video = fakeVideo();
  const reel = createReel(video);
  reel.show(true);
  reel.load('/ui/reel');
  video.onready();
  document.hidden = true;
  page.listeners.visibilitychange();
  assert.ok(video.paused);
  document.hidden = false;
  page.listeners.visibilitychange();
  assert.ok(!video.paused);
});

// The first ride's question and the loading screen stay up long, and a stranger looks at what is behind them.
const HELD_TAKES = ['o4g_tail', 'v9b_cab_legacy', 'v6d_across', 'v9c_cab_fotf', 'm3f_blue_macarthur']; // the stations and the cabs

test('behind the screens after the title the reel keeps to its stations and the cab, and the title plays all of it', async () => {
  const { HELD_S } = await import('../src/ui/reel.js');
  const video = fakeVideo();
  const reel = createReel(video);
  reel.show(true);
  reel.load('/ui/reel');
  video.onready();
  video.currentTime = 50;
  reel.show(true, true);
  assert.equal(video.currentTime, 0, 'a screen that comes up on another shot starts the stations over');
  video.currentTime = 10;
  video.frame();
  assert.equal(video.currentTime, 10, 'within the stations it plays on');
  video.currentTime = HELD_S - 1 / 30;
  video.frame();
  assert.equal(video.currentTime, 0, 'after the last frame of the stations it goes back to the first');
  reel.show(true);
  video.currentTime = HELD_S + 1;
  video.frame();
  assert.equal(video.currentTime, HELD_S + 1);
});

test('the held part of the reel is its station and cab takes, first and nothing else', async () => {
  const { HELD_S } = await import('../src/ui/reel.js');
  const held = CUT.filter((part) => part.held);
  assert.ok(held.length >= 3, String(held.length));
  assert.deepEqual(CUT.slice(0, held.length), held, 'they come first');
  for (const part of held) assert.ok(HELD_TAKES.includes(part.take), part.take);
  assert.ok(Math.abs(HELD_S - HELD_FRAMES / 30) < 1e-9, `HELD_S ${HELD_S}, the takes ${HELD_FRAMES / 30}`);
});

test('with reduced motion the still picture stays and no video is fetched', () => {
  page.reduced = true;
  const video = fakeVideo();
  createReel(video).load('/ui/reel');
  assert.equal(video.sources.length, 0);
});

test('a camera move starts and ends where the shot says and keeps one speed', () => {
  const camera = { from: [0, 2, 3], to: [10, 4, 3], look: [20, 0, 2], lookTo: [30, 0, 2], fov: 40, fovTo: 30 };
  assert.deepEqual(pose(camera, 0), { at: [0, 2, 3], look: [20, 0, 2], fov: 40 });
  assert.deepEqual(pose(camera, 1), { at: [10, 4, 3], look: [30, 0, 2], fov: 30 });
  for (let t = 0; t < 1; t += 0.01) assert.ok(Math.abs(eased(t + 0.01) - eased(t) - 0.01) < 1e-9);
});

test('the shot list has 10 to 14 shots of 4 to 8 seconds, 9 for one from high up, each with its own name', () => {
  assert.ok(SHOTS.length >= 10 && SHOTS.length <= 14, String(SHOTS.length));
  assert.equal(new Set(SHOTS.map((shot) => shot.name)).size, SHOTS.length);
  const high = (shot) => shot.camera.onMap || (shot.camera.from?.[2] ?? 0) >= 100; // on the map, or riding 100 m or more over the train
  for (const shot of SHOTS) assert.ok(shot.seconds >= 4 && shot.seconds <= (high(shot) ? 9 : 8), shot.name);
});

test('a shot blends 2 to 12 drawings a frame, or one; the viaduct and cab shots blend theirs', () => {
  for (const shot of SHOTS.filter((s) => s.shutter !== undefined)) assert.ok(Number.isInteger(shot.shutter) && shot.shutter >= 2 && shot.shutter <= 12, shot.name);
  // The viaduct nose shot left the film: at 68 mph its blend showed separate copies from every standpoint tried.
  for (const name of ['cab']) assert.ok(SHOTS.find((shot) => shot.name === name).shutter > 1, name);
});

test('the film opens at Downtown Berkeley, and the airport is neither first nor second', () => {
  const names = SHOTS.map((shot) => shot.name);
  assert.equal(names[0], 'berkeley');
  assert.ok(!names.slice(0, 2).includes('sfo'));
});

test('no shot starts its run-up in a platform, where a trip stands with its doors open', () => {
  const { stations } = JSON.parse(readFileSync(new URL('../../assets/sf/centerline_red.json', import.meta.url)));
  for (const shot of SHOTS) {
    const start = shot.s - (shot.runUpM ?? (shot.doorsFor === undefined ? 300 : 0)); // as reel.mjs openAt
    const inside = stations.find((st) => start >= st.s_platform_start && start <= st.s_platform_end);
    assert.equal(inside, undefined, `${shot.name} starts at ${start}, in ${inside?.name}`);
  }
});

test('the site ships the reel\'s three files once there is a reel', async () => {
  const { reelFiles } = await import('../src/ui/reel.js');
  assert.deepEqual(reelFiles(''), []);
  assert.deepEqual(reelFiles('/ui/reel'), ['ui/reel_av1.mp4', 'ui/reel_hevc.mp4', 'ui/reel_h264.mp4']);
});

test('every number the film changes stands once in the game as the film expects it', () => {
  for (const [file, from] of [...ALWAYS, ...SHADOWS.near, ...SHADOWS.high]) {
    const text = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
    assert.equal(text.split(from).length, 2, `${file}: ${from}`);
  }
});

test('the game\'s files still read as code once the film has changed them', () => {
  const folder = mkdtempSync(join(tmpdir(), 'reel_test_'));
  try {
    for (const shadows of [SHADOWS.near, SHADOWS.high]) {
      for (const [file, edits] of Map.groupBy([...ALWAYS, ...shadows], ([name]) => name)) {
        const text = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
        const changed = join(folder, 'changed.mjs');
        writeFileSync(changed, edits.reduce((soFar, [, from, to]) => soFar.replace(from, () => to), text));
        const { status, stderr } = spawnSync(process.execPath, ['--check', changed], { encoding: 'utf8' });
        assert.equal(status, 0, `${file}: ${stderr}`);
      }
    }
  } finally {
    rmSync(folder, { recursive: true });
  }
});

test('Drive ends the head start: the trip\'s files wait no longer for the film', async () => {
  const settled = () => new Promise((resolve) => setImmediate(resolve));
  for (const canPlay of [false, true]) {
    const video = fakeVideo();
    const reel = createReel(video);
    reel.show(true);
    let over = false;
    reel.load('/ui/reel').then(() => (over = true));
    if (canPlay) video.onready();
    await settled();
    assert.equal(over, false);
    reel.giveWay();
    await settled();
    assert.equal(over, true, canPlay ? 'a film that plays on' : 'a film dropped');
  }
});
