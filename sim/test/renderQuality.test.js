// Tests for the Render quality setting and Auto's adaptive resolution (src/renderQuality.js).
// Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createFramePace, createRenderQuality } from '../src/renderQuality.js';

const frames = (quality, ms, seconds) => {
  let last = null;
  for (let t = 0; t < seconds * 1000; t += ms) last = quality.frame(ms) ?? last;
  return last;
};

test('the fixed levels cap the pixel ratio at the screen\'s own', () => {
  const q = createRenderQuality();
  assert.equal(q.configure('high', 2, 1), 2);
  assert.equal(q.configure('balanced', 2, 1), 1.5);
  assert.equal(q.configure('performance', 2, 1), 1);
  assert.equal(q.configure('high', 1, 1), 1, 'a 1x screen stays at 1');
  assert.equal(q.frame(50), null, 'only Auto adapts');
});

test('Auto starts at Balanced, drops when frames are missed, and never below 1', () => {
  const q = createRenderQuality();
  assert.equal(q.configure('auto', 2, 1), 1.5);
  frames(q, 40, 3); // every frame missed for three seconds
  assert.ok(q.ratio < 1.5);
  frames(q, 40, 20);
  assert.equal(q.ratio, 1, 'the floor is 1');
});

test('Auto changes the picture, never the canvas, as a canvas made anew is a late frame', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  const canvas = q.canvasRatio;
  for (const [ms, seconds] of [[40, 5], [16.7, 60]]) {
    frames(q, ms, seconds);
    assert.equal(q.canvasRatio, canvas);
    assert.ok(q.ratio <= canvas);
  }
  assert.equal(q.configure('balanced', 2, 1), q.canvasRatio, 'a fixed level has no pixels to spare');
});

test('Auto climbs back to the screen\'s ratio while every frame is on time', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  frames(q, 16.7, 60);
  assert.equal(q.ratio, 2);
});

test('a raise that misses frames is undone, and Auto waits longer before the next try', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  frames(q, 16.7, 5); // holds 4 s, then raises once
  const raised = q.ratio;
  assert.ok(raised > 1.5);
  frames(q, 33.3, 1); // the raise costs frames
  assert.ok(q.ratio < raised);
  const back = q.ratio;
  frames(q, 16.7, 6); // more than the first hold, less than the doubled one
  assert.equal(q.ratio, back, 'it waits the doubled hold before trying again');
});

test('on a 120 Hz display Auto keeps 120 frames a second: a 60 Hz frame there counts as missed', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  frames(q, 8.33, 2); // learns the refresh
  frames(q, 16.7, 5); // the GPU falls to 60: the mirrors go in two steps, then the pixels
  assert.ok(q.ratio < 1.5);
});

test('the gap while the tab was hidden is not a missed frame', () => {
  // The gap can fall anywhere in a one-second window of frames.
  for (let into = 0; into < 60; into++) {
    const q = createRenderQuality();
    q.configure('auto', 2, 1);
    frames(q, 16.7, 10);
    for (let i = 0; i < into; i++) q.frame(16.7);
    assert.equal(q.frame(60_000), null, `back after a minute away, ${into} frames on`);
    assert.equal(q.ratio, 2);
  }
});

test('each fixed level sets its lighting effects', () => {
  const q = createRenderQuality();
  q.configure('high', 2, 1);
  assert.equal(q.effects, 'high');
  q.configure('balanced', 2, 1);
  assert.equal(q.effects, 'balanced');
  q.configure('performance', 2, 1);
  assert.equal(q.effects, 'performance');
});

test('Auto starts with High\'s effects and gives them up only once the pixel ratio is at its floor', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  assert.equal(q.effects, 'high');
  frames(q, 40, 2);
  assert.ok(q.ratio > 1, 'the ratio drops first');
  assert.equal(q.effects, 'high');
  frames(q, 40, 20);
  assert.equal(q.ratio, 1);
  assert.equal(q.effects, 'performance', 'then the effects, one level a step');
});

test('Auto brings the effects back before it raises the pixel ratio', () => {
  const q = createRenderQuality();
  q.configure('auto', 1, 1); // a 1x screen: the ratio is already at its floor and ceiling
  frames(q, 33.3, 5); // the mirrors go in two steps first
  assert.equal(q.effects, 'performance');
  frames(q, 16.7, 40);
  assert.equal(q.effects, 'high');
});

/** Seconds of frames where one in every `every` takes two refreshes. */
const uneven = (quality, ms, every, seconds) => {
  let n = 0;
  for (let t = 0; t < seconds * 1000; n += 1) {
    const frame = n % every === 0 ? ms * 2 : ms;
    quality.frame(frame);
    t += frame;
  }
};

test('a steady trickle of missed frames lowers the pixel ratio, one bad second does not', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  frames(q, 8.33, 2);
  uneven(q, 8.33, 20, 1.2); // 5% late for about a second, as when a station loads
  frames(q, 8.33, 1.2);
  const before = q.ratio;
  assert.ok(before >= 1.5);
  uneven(q, 8.33, 20, 5); // six uneven frames every second is a judder you can see
  assert.ok(q.ratio < before);
});

test('on a computer busy with other work in turns, Auto seldom changes the pixel ratio, as each change is a late frame', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  let changes = 0;
  let last = q.ratio;
  const count = () => {
    if (q.ratio !== last) changes += 1;
    last = q.ratio;
  };
  for (let turn = 0; turn < 30; turn += 1) { // five minutes: 8 s on time, then 2 s with one frame in seven late
    for (let s = 0; s < 8; s += 1) { frames(q, 16.7, 1); count(); }
    for (let s = 0; s < 2; s += 1) { uneven(q, 16.7, 7, 1); count(); }
  }
  assert.ok(changes <= 8, `${changes} changes in five minutes`);
});

test('after two raises that had to be undone, Auto stays at the ratio that held', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  let raises = 0;
  let last = q.ratio;
  for (let t = 0; t < 300; t += 0.0167) {
    q.frame(q.ratio > 1.5 ? 33.3 : 16.7); // this machine cannot draw more than 1.5
    if (q.ratio > last) raises += 1;
    last = q.ratio;
  }
  assert.equal(raises, 2);
  q.configure('auto', 2, 1); // any setting saved during the drive comes through here
  frames(q, 16.7, 61);
  assert.ok(Math.abs(q.ratio - 1.5) < 0.01);
});

test('after two effects raises that had to be undone, Auto stays at the effects that held', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  let raises = 0;
  let last = q.effects;
  for (let t = 0; t < 300; t += 0.0167) {
    q.frame(q.effects === 'high' ? 33.3 : 16.7); // this machine cannot draw the high effects at any ratio
    if (last !== 'high' && q.effects === 'high') raises += 1;
    last = q.effects;
  }
  assert.equal(raises, 2);
  assert.equal(q.effects, 'balanced');
  assert.equal(q.ratio, 2); // the pixels were never what was slow
});

/** The gaps between the frames drawn in a second on a screen of this refresh rate. */
const drawnGaps = (hz, rate) => {
  const due = createFramePace();
  const times = [];
  for (let i = 0; i < hz; i++) if (due((i * 1000) / hz, rate)) times.push((i * 1000) / hz);
  return times.slice(1).map((time, i) => time - times[i]);
};

test('the steady rate draws every second refresh of a 120 Hz screen, evenly', () => {
  const gaps = drawnGaps(120, 'steady');
  assert.equal(gaps.length, 59);
  assert.ok(gaps.every((gap) => Math.abs(gap - 1000 / 60) < 0.01));
});

/** The frames drawn at the steady rate over `seconds` on a screen of this refresh rate, after `before` seconds at another. */
const steadyFrames = (hz, seconds, before = null) => {
  const due = createFramePace();
  let now = 0;
  if (before) for (let i = 0; i < before.hz * before.seconds; i++, now += 1000 / before.hz) due(now, 'steady');
  const times = [];
  for (let i = 0; i < hz * seconds; i++, now += 1000 / hz) if (due(now, 'steady')) times.push(now);
  return times;
};

test('Steady 60 draws 60 a second on 60, 75, 90, 100, 120, 144, 165 and 240 Hz screens', () => {
  for (const hz of [60, 75, 90, 100, 120, 144, 165, 240]) {
    const times = steadyFrames(hz, 3).filter((t) => t >= 1000); // once the screen's own rate is known
    assert.ok(Math.abs(times.length - 120) <= 1, `${hz} Hz draws ${(times.length / 2).toFixed(1)} a second`);
    const gaps = times.slice(1).map((t, i) => t - times[i]);
    assert.ok(Math.max(...gaps) < 1000 / 60 + 1000 / hz + 0.01, `${hz} Hz leaves out no more than it must`);
  }
});

test('Steady 60 learns the screen again when the window moves to another one', () => {
  for (const [from, to] of [[120, 100], [144, 60], [60, 144]]) {
    const times = steadyFrames(to, 2, { hz: from, seconds: 2 });
    const lastSecond = times.filter((t) => t >= times.at(-1) - 1000);
    assert.ok(Math.abs(lastSecond.length - 60) <= 1, `${from} to ${to} Hz draws ${lastSecond.length} a second`);
  }
});

test('the screen\'s own rate draws every refresh', () => {
  assert.equal(drawnGaps(120, 'screen').length, 119);
});

test('behind the pause menu or the results it draws a few frames a second, whatever the screen', () => {
  for (const hz of [60, 120]) {
    const gaps = drawnGaps(hz, 'covered');
    assert.ok(gaps.length >= 9 && gaps.length <= 15, `${hz} Hz draws ${gaps.length + 1} a second`);
  }
});

test('Auto judges frames afresh when the frame rate setting changes', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1, 'screen');
  frames(q, 8.33, 2); // learns a 120 Hz refresh
  q.configure('auto', 2, 1, 'steady');
  frames(q, 16.7, 10); // on time now, not missed
  assert.equal(q.ratio, 2);
  assert.equal(q.effects, 'high');
});

test('a laptop saving power draws a steady 30 a second: giving up pixels does not help, so they are given back', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  frames(q, 33.3, 120);
  assert.equal(q.ratio, 2);
  assert.equal(q.effects, 'high');
  frames(q, 66.6, 20); // and it still gives way where the machine really cannot keep up
  assert.equal(q.ratio, 1);
});

test('a slow machine whose frames come unevenly stays at the lowest level', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  for (let i = 0; i < 4000; i++) q.frame(i % 3 ? 33.3 : 50);
  assert.equal(q.ratio, 1);
  assert.equal(q.effects, 'performance');
});

test('a machine that is slow at 60 Hz tries the better picture again, then stays at what it can do', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1);
  let changes = 0;
  for (let t = 0; t < 300_000; ) {
    const ms = q.ratio > 1 || q.effects === 'high' ? 50 : 33.3;
    if (q.frame(ms) !== null && t > 200_000) changes += 1;
    t += ms;
  }
  assert.ok(q.ratio === 1 && q.effects !== 'high');
  assert.equal(changes, 0);
});

// The gaps between 120 of the browser's frames, in ms, as a 120 Hz MacBook Pro gave them while driving: even on
// the screen, uneven in the times the page is told.
const UNEVEN_TICKS = [
  8.2, 10.0, 8.1, 8.7, 6.7, 9.6, 8.7, 7.1, 9.6, 8.2, 8.4, 6.8, 8.9, 9.1, 6.7, 10.4, 6.4, 10.3, 7.7, 8.6,
  7.4, 8.4, 9.4, 8.1, 8.4, 8.3, 8.4, 7.0, 10.0, 6.9, 9.7, 6.7, 10.0, 7.9, 8.4, 8.4, 8.2, 8.4, 8.3, 8.4,
  8.3, 7.3, 7.8, 9.2, 9.2, 7.6, 9, 8.2, 6.8, 10.2, 7.3, 9.3, 6.5, 10.2, 6.5, 10.3, 6.9, 9.0, 7.0, 10.0,
  6.7, 8.7, 8.2, 8.5, 10.0, 7.9, 8.1, 8.1, 8.0, 8.3, 9.4, 8.1, 8.4, 8.2, 8.4, 7.4, 7.6, 8.7, 8.0, 8.5,
  9.9, 8.3, 8.3, 8.4, 8.3, 8.3, 7.8, 9.0, 8.2, 8.3, 8.4, 7.1, 7.8, 10.0, 6.8, 10.3, 7.8, 8.5, 8.0, 7.7,
  8.3, 9.6, 7.5, 9, 8.2, 8.2, 8.6, 8.2, 8.0, 8.8, 8.3, 8.3, 8.3, 6.6, 10.0, 8.4, 8.3, 8.4, 7.1, 9.8,
];

/** The gaps between the frames drawn over 20 seconds of those ticks. */
const gapsOfUnevenTicks = (rate) => {
  const due = createFramePace();
  const times = [];
  for (let i = 0, now = 0; i < 2400; i++, now += UNEVEN_TICKS[i % UNEVEN_TICKS.length]) if (due(now, rate)) times.push(now);
  return times.slice(1).map((time, i) => time - times[i]);
};

test('the steady rate draws every second refresh when the browser tells the times unevenly', () => {
  const gaps = gapsOfUnevenTicks('steady').slice(30); // once the screen's own rate is known
  assert.ok(Math.min(...gaps) > 12, `never two refreshes in a row: ${Math.min(...gaps)} ms`);
  assert.ok(Math.max(...gaps) < 21, `never a third refresh left out: ${Math.max(...gaps)} ms`);
});

test('uneven times from a screen that keeps up do not cost Auto any pixels', () => {
  for (const rate of ['steady', 'screen']) {
    const quality = createRenderQuality();
    quality.configure('auto', 2, 1, rate);
    for (const gap of gapsOfUnevenTicks(rate)) {
      quality.frame(gap);
      assert.ok(quality.ratio >= 1.5, `${rate}: down to ${quality.ratio}`);
    }
    assert.equal(quality.ratio, 2, rate);
  }
});

test('coming back to Auto starts its judging afresh: old slow frames do not drop it at once', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1, 'steady');
  for (let i = 0; i < 300; i++) q.frame(16.7); // settle on the screen's pace
  const before = q.ratio;
  for (let i = 0; i < 25; i++) q.frame(35); // most of a slow second: strain building, the window nearly full
  q.configure('high', 2, 1, 'steady');
  q.configure('auto', 2, 1, 'steady');
  const fresh = q.ratio;
  for (let i = 0; i < 10; i++) assert.equal(q.frame(35), null, `dropped ${i + 1} frames after coming back`);
  assert.equal(q.ratio, fresh);
  assert.ok(before >= fresh);
});

test('coming back to Auto forgets the long wait an undone raise left', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1, 'steady');
  const second = (ms) => { for (let t = 0; t < 1000; t += ms) q.frame(ms); };
  for (let s = 0; s < 6; s++) second(16.7); // raises after its 4 s hold
  for (let s = 0; s < 3; s++) second(40); // the raise did not hold: undone, and the next try waits longer
  q.configure('high', 2, 1, 'steady');
  q.configure('auto', 2, 1, 'steady');
  const start = q.ratio;
  for (let s = 0; s < 6; s++) second(16.7);
  assert.ok(q.ratio > start || q.effects !== 'high', `no raise in 6 even seconds after coming back (ratio ${q.ratio}, ${q.effects})`);
});

test('a strained Auto gives up the window mirrors before any sharpness, and the light last', () => {
  const q = createRenderQuality();
  q.configure('auto', 2, 1, 'steady');
  const second = (ms) => { for (let t = 0; t < 1000; t += ms) q.frame(ms); };
  for (let s = 0; s < 3; s++) second(16.7);
  const sharp = q.ratio;
  assert.equal(q.mirrorScale, 0.5 * (sharp / q.canvasRatio), 'High\'s mirrors, at the picture\'s sharpness');
  const order = [];
  let last = { mirror: q.mirrorScale > 0 ? 'mirror' : null, ratio: q.ratio, effects: q.effects, scale: q.mirrorScale };
  for (let s = 0; s < 40; s++) {
    second(40);
    if (q.ratio < last.ratio - 0.01) order.push('ratio');
    else if (q.effects !== last.effects) order.push('effects');
    else if (q.mirrorScale < last.scale - 0.001) order.push('mirror');
    last = { ratio: q.ratio, effects: q.effects, scale: q.mirrorScale };
  }
  assert.deepEqual(order.slice(0, 2), ['mirror', 'mirror'], `gave up ${order.join(', ')}`);
  assert.equal(order.at(-1), 'effects');
  assert.equal(q.mirrorScale, 0);
});

test('on a fixed level the mirrors are that level\'s', () => {
  const q = createRenderQuality();
  for (const [level, scale] of [['performance', 0], ['balanced', 0.35], ['high', 0.5], ['best', 0.5]]) {
    q.configure(level, 2, 1, 'steady');
    assert.equal(q.mirrorScale, scale, level);
  }
});


test('Auto reduces the outdoor background before lowering resolution on missed frames', () => {
  const q = createRenderQuality();
  const initial = q.configure('auto', 2, 1);
  for (let i = 0; i < 31; i++) q.frame(34, true);
  assert.equal(q.sceneryScale, 0.75);
  assert.equal(q.ratio, initial);
  for (let i = 0; i < 30; i++) q.frame(34, true);
  assert.equal(q.sceneryScale, 0.55);
  assert.equal(q.ratio, initial);
  q.configure('balanced', 2, 1);
  assert.equal(q.sceneryScale, 1);
});
