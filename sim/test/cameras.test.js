// The four views and how they change (src/cameras.js), and Outside's orbit (src/views/outside.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { STOP, TRAIN } from '../src/config.js';
import { CITY, OUT_M, RANGE_M } from '../src/views/outside.js';
import { EYE_M, PAST_END_M } from '../src/views/underground.js';
import { trainTagShare } from '../src/hud.js';
import { softZoom } from '../src/views/orbit.js';
import { block, open, stage } from './cameraStage.js';
import { daylightAt, openStretches } from '../src/environment.js';

const { VIEWS } = await import('../src/cameras.js'); // after cameraStage.js, which stands in for the browser

const INTO_A_TUNNEL = [{ type: 'open_cut', s0: 0, s1: 1000 }, { type: 'box', s0: 1000, s1: 1100 }, { type: 'bored_ring', s0: 1100, s1: 4000 }];
const UNDER = { name: 'Under', s_center: 1000, s_platform_start: 893, s_platform_end: 1106, platform_side: 'left' };
const PAST_AN_UNDERGROUND_STOP = [{ type: 'bored_ring', s0: 0, s1: 893 }, { type: 'station_platform', s0: 893, s1: 1106 }, { type: 'bored_ring', s0: 1106, s1: 2000 }];
/** Whether the camera is where a tunnel has room for it: over the middle of the track, past an end of the train. `at` is from the front. */
const inTunnelRoom = ({ x, y, z }) => Math.abs(x) < 0.01 && Math.abs(y - EYE_M) < 0.01
  && (z >= PAST_END_M.nearest - 0.01 || z <= -TRAIN.lengthM - PAST_END_M.nearest + 0.01);
const HOME = [-28, 8, 8]; // outside.js
const EIGHT = Array.from({ length: 8 }, (_, i) => i); // a drag of an eighth of the way round each: the window is 900 pixels high
const darkness = ({ canvas }) => 1 - Number(canvas.style.opacity || 1);

/** Ride at 30 m/s and 60 frames a second, and check that the camera only moves along with the train or in the dark. Returns how often it went dark. */
function ride(set, from, to, each = () => {}) {
  let fades = 0;
  let wasDark = false;
  let last = null;
  for (let s = from; s <= to; s += 0.5) {
    set.frames(1, s);
    const dark = darkness(set) === 1;
    fades += dark && !wasDark;
    const step = last ? Math.min(set.at().distanceTo(last.at), set.cameras.camera.position.distanceTo(last.world)) : 0;
    assert.ok(step < 1 || darkness(set) > 0.8, `front at ${s}: ${step.toFixed(1)} m in one frame, in plain sight`);
    last = { at: set.at(), world: set.cameras.camera.position.clone() };
    wasDark = dark;
    each(s);
  }
  return fades;
}

/** In the open air all the way, with the front at 400. */
function inTheOpen(lengthM = 1400, stations = [], options = {}) {
  const set = stage(open(lengthM), stations, options);
  set.cameras.update(400);
  return set;
}

// Never beside the train in a tunnel: there is no room between the cars and the lining.
test('in a tunnel Outside stands behind the last car, over the track, after one fade', () => {
  const set = stage(INTO_A_TUNNEL);
  set.cameras.update(500);
  set.cameras.show('outside');
  const fades = ride(set, 500, 2000, (s) => {
    if (s < 1300) return;
    assert.ok(inTunnelRoom(set.at()) && Math.abs(set.at().z + TRAIN.lengthM + PAST_END_M.first) < 0.01, `front at ${s}: ${set.at().toArray()}`);
  });
  assert.equal(fades, 1);
});

/** On a straight line with 73 m of open air between two tunnels, as at Balboa Park, or open to the end, as at Millbrae. */
for (const [where, open] of [['a short gap', [1000, 1073]], ['the end of the line', [3700, 4000]]]) {
  test(`Outside keeps the player's angle as long as any car is under the open sky: ${where}`, () => {
    const line = [{ type: 'bored_ring', s0: 0, s1: open[0] }, { type: 'open_cut', s0: open[0], s1: open[1] }, { type: 'bored_ring', s0: open[1], s1: 4000 }].filter(({ s0, s1 }) => s1 > s0);
    const last = Math.min(open[1] + TRAIN.lengthM, 3990);
    const set = stage(line);
    const { cameras, at } = set;
    cameras.update(open[0] - 300);
    cameras.show('outside');
    const from = open[0] + OUT_M; // it waits until the front is in its picture
    const fades = ride(set, open[0] - 300, last === 3990 ? last : last + 300, (s) => {
      const underground = inTunnelRoom(at());
      if (s > from + 5 && s < last) assert.ok(!underground, `front at ${s}`);
      if (s < from || s > last + 10) assert.ok(underground, `front at ${s}`);
    });
    assert.equal(fades, last === 3990 ? 1 : 2);
  });
}

test('out of a tunnel Outside changes once its camera is past the mouth too, with the front in the picture', () => {
  const set = stage([{ type: 'bored_ring', s0: 0, s1: 2000 }, { type: 'at_grade', s0: 2000, s1: 5000 }]);
  const { cameras, at } = set;
  cameras.update(1900);
  cameras.show('outside');
  let changed = null;
  ride(set, 1900, 2200, (s) => {
    if (changed === null && !inTunnelRoom(at())) changed = s;
  });
  assert.ok(changed >= 2000 + OUT_M && changed < 2000 + OUT_M + 10, `changed with the front at ${changed}`);
});

test('in a tunnel a scroll moves Outside along the track, and E goes ahead of the train', () => {
  const set = stage(INTO_A_TUNNEL);
  const { cameras, at } = set;
  cameras.update(2000);
  cameras.show('outside');
  set.frames(1, 2000);
  for (const [times, pastEndM] of [[0.001, PAST_END_M.nearest], [1000, PAST_END_M.farthest]]) {
    cameras.zoom(times);
    set.frames(1, 2000);
    assert.ok(Math.abs(at().z + TRAIN.lengthM + pastEndM) < 0.1, `${at().z}`);
  }
  cameras.nextSpot();
  set.frames(60, 2000);
  assert.ok(Math.abs(at().z - PAST_END_M.farthest) < 0.1, `from ahead: ${at().z}`);
});

test('in a tunnel E and C never slide the camera past the cars: it goes dark instead, also after north up', () => {
  for (const northUp of [false, true]) for (const act of ['nextSpot', 'recentre']) {
    const set = stage(INTO_A_TUNNEL);
    const { cameras, at } = set;
    set.frames(1, 500);
    cameras.choose('outside');
    set.frames(60, 500);
    if (northUp) {
      cameras.zoom(1000);
      set.frames(1, 500);
      cameras.nextSpot();
      set.frames(60, 500);
    }
    set.frames(60, 2000);
    cameras.nextSpot(); // to the other end, so that each change has a way to go
    set.frames(60, 2000);
    const ahead = at().z;
    assert.ok(Math.abs(ahead - PAST_END_M.first) < 0.01, `north up ${northUp}: ${ahead}`);
    cameras[act]();
    for (let i = 0; i < 60; i++) {
      set.frames(1, 2000);
      const { z } = at();
      assert.ok(z > PAST_END_M.nearest - 0.01 || z < -TRAIN.lengthM - PAST_END_M.nearest + 0.01, `${act}: beside the train at ${z.toFixed(0)}`);
    }
    assert.ok(at().z < -TRAIN.lengthM, `${act}, north up ${northUp}: back behind the train`);
  }
});

// After another view in between, a view comes back at its own start (the test at the end of this file).
test('the player gets their own angle and distance back after a tunnel', () => {
  for (const times of [1.5, 1000]) { // close to the train and high over the city
    const set = stage([{ type: 'at_grade', s0: 0, s1: 2000 }, { type: 'bored_ring', s0: 2000, s1: 3000 }, { type: 'at_grade', s0: 3000, s1: 5000 }]);
    const { cameras, at } = set;
    cameras.update(1000);
    cameras.show('outside');
    set.frames(1, 1000);
    cameras.look(200, 40);
    cameras.zoom(times);
    set.frames(1, 1000);
    const mine = at();
    ride(set, 1000, 4000);
    assert.ok(at().distanceTo(mine) < 0.05, `${at().distanceTo(mine).toFixed(2)} m from the player's own place`);
  }
});

/** Outside in the open, zoomed a little at a time. Calls each(far, down) after each step: metres from what it looks at, and radians it looks down. */
function zoomAlong(set, times, steps, each) {
  const { cameras } = set;
  const ahead = new Vector3();
  for (let i = 0; i < steps; i++) {
    cameras.zoom(times);
    set.frames(1, 2000);
    cameras.camera.getWorldDirection(ahead);
    each(Math.asin(-ahead.y));
  }
}

test('zooming out goes up and over until Outside looks down on the whole train, in one smooth path, and zooming in comes back', () => {
  const set = inTheOpen(6000);
  const { cameras, at } = set;
  set.frames(1, 2000);
  cameras.show('outside');
  set.frames(1, 2000);
  const start = at();
  const tilts = [];
  let last = { at: start, down: null };
  const smooth = (down) => {
    const now = at();
    const far = now.length();
    assert.ok(now.distanceTo(last.at) < 0.12 * far + 1, `${now.distanceTo(last.at).toFixed(0)} m in one frame, ${far.toFixed(0)} m off`);
    if (last.down !== null) assert.ok(Math.abs(down - last.down) < 0.12, `${(down - last.down).toFixed(2)} rad in one frame`);
    last = { at: now, down };
    tilts.push([far, down]);
  };
  zoomAlong(set, 1.05, 140, smooth);
  // Up to CITY.from it looks at the middle of the end car, 11 m behind the front; nearer than 40 m it rises over the roofs.
  const near = tilts.filter(([far]) => far > 40 && far < CITY.from - 20);
  assert.ok(near.length > 10 && near.every(([, down]) => Math.abs(down - near[0][1]) < 0.02), 'up to there the angle holds');
  assert.ok(Math.abs(tilts.at(-1)[1] - CITY.tilt) < 0.01, `it looks down at ${tilts.at(-1)[1].toFixed(2)} rad`);
  assert.ok(Math.abs(at().distanceTo(new Vector3(0, 2.2, -TRAIN.lengthM / 2)) - RANGE_M[1]) < 5, 'from the middle of the train');
  zoomAlong(set, 1 / 1.05, 200, smooth);
  assert.ok(Math.abs(tilts.at(-1)[1] - near[0][1]) < 0.2, 'the angle it had');
});

test('a tilt by hand from high up holds there, and a turn alone does not count as one', () => {
  const down = (set) => Math.asin(-set.cameras.camera.getWorldDirection(new Vector3()).y);
  const high = () => {
    const set = inTheOpen(6000);
    set.cameras.show('outside');
    set.frames(1, 2000);
    set.cameras.zoom(30); // to nearly 600 m
    set.frames(1, 2000);
    return set;
  };
  const turned = high();
  const before = down(turned);
  turned.cameras.look(120, 0);
  turned.cameras.zoom(1.2);
  turned.frames(1, 2000);
  assert.ok(down(turned) >= before - 1e-6);
  const shaky = high();
  for (const dy of [3, -5, 4, -6, 8]) shaky.cameras.look(30, dy);
  shaky.cameras.zoom(1.2);
  shaky.frames(1, 2000);
  assert.ok(down(shaky) >= before - 1e-6, 'a turn that shakes is no tilt');
  const tilted = high();
  tilted.cameras.look(0, -40);
  tilted.frames(1, 2000);
  const mine = down(tilted);
  assert.ok(mine > 0.2 && mine < before - 0.2, `${mine.toFixed(2)} from ${before.toFixed(2)}`);
  for (const times of [1.3, 1 / 1.3]) {
    tilted.cameras.zoom(times);
    tilted.frames(1, 2000);
    assert.ok(Math.abs(down(tilted) - mine) < 1e-6, 'a zoom up there leaves it');
  }
});

test('from 300 m outward the train has its tag without Track labels, and it fades in', () => {
  const set = inTheOpen(6000);
  const { cameras } = set;
  set.frames(1, 2000);
  assert.equal(trainTagShare(cameras, true), 0, 'never in the cab');
  cameras.show('outside');
  set.frames(1, 2000);
  assert.equal(trainTagShare(cameras, false), 0);
  assert.equal(trainTagShare(cameras, true), 1, 'with Track labels also close by');
  const shares = [];
  zoomAlong(set, 1.02, 250, () => shares.push(trainTagShare(cameras, false)));
  assert.ok(shares.every((share, i) => !i || (share >= shares[i - 1] && share - shares[i - 1] < 0.35)), 'it does not pop');
  assert.ok(shares.some((share) => share > 0 && share < 1));
  assert.equal(shares.at(-1), 1);
});

test('north up ends on the way down, without a jump', () => {
  const set = inTheOpen(6000);
  const { cameras, at } = set;
  cameras.show('outside');
  set.frames(1, 2000);
  cameras.zoom(30);
  set.frames(1, 2000);
  cameras.nextSpot();
  set.frames(60, 2000);
  assert.equal(cameras.spot, 'Heading up');
  let last = at();
  for (let i = 0; i < 60; i++) {
    cameras.zoom(1 / 1.05);
    set.frames(1, 2000);
    const now = at();
    assert.ok(now.distanceTo(last) < 0.2 * last.length() + 1, `${now.distanceTo(last).toFixed(0)} m from ${last.length().toFixed(0)} m off`);
    last = now;
  }
  assert.equal(cameras.spot, 'Other end');
});

test('a zoom slows down before the end of its range, never passes it, and goes back at once', () => {
  const range = [5, 80];
  for (const [times, end] of [[1.1, 80], [1 / 1.1, 5]]) {
    let m = 20;
    let last = Infinity;
    for (let i = 0; i < 60; i++) {
      const next = softZoom(m, times, range);
      const step = Math.abs(Math.log(next / m));
      assert.ok(step <= last + 1e-9 && next >= 5 && next <= 80);
      [m, last] = [next, step];
    }
    assert.ok(Math.abs(m / end - 1) < 0.01 && last < 0.001, `${m}`);
    assert.ok(Math.abs(Math.log(softZoom(m, 1 / times, range) / m)) > 0.09, 'the way back starts at full speed');
  }
  assert.ok(Math.abs(softZoom(softZoom(20, 1.2, range), 1.3, range) - softZoom(20, 1.56, range)) < 1e-9, 'the same in one step as in two');
  assert.equal(softZoom(24, 2, [24, 24]), 24, 'where there is no room it stays');
});

test('a bridge, a sign or a tree going by never moves Outside', async () => {
  const set = inTheOpen();
  const { cameras, at } = set;
  const bridge = await block(cameras, [60, 1.5, 12], [0, 6.25, 100]);
  cameras.keepOver(() => []); // the models it is told of are the ground alone
  cameras.show('outside');
  cameras.update(400);
  const start = at();
  for (let s = 400; s < 800; s += 0.5) {
    cameras.update(s);
    assert.ok(at().distanceTo(start) < 0.01, `front at ${s}: the camera moved`);
  }
  assert.ok(bridge);
});

test('Outside stays over a hill beside the track, rising smoothly', async () => {
  const { cameras, at, frames } = inTheOpen();
  const hill = await block(cameras, [20, 14, 120], [14, 7, 100]); // 14 m high, from 4 m left of the track
  cameras.keepOver(() => [hill]);
  cameras.show('outside');
  cameras.update(400);
  let last = at().y;
  let inIt = 0;
  for (let s = 400; s < 700; s += 0.5) {
    frames(1, s);
    const { y, z } = at();
    assert.ok(Math.abs(y - last) < 1.1, `front at ${s}: ${Math.abs(y - last).toFixed(1)} m in one frame`);
    last = y;
    const over = Math.abs(s - 400 + z - 100) < 60;
    if (over && y < 14) inIt += 1;
  }
  assert.ok(inIt < 30, `in the hill for ${inIt} frames`);
  assert.ok(Math.abs(last - 8) < 1.5, `back down at ${last.toFixed(1)} m`);
});

// Both the default angle and a turned one stand on the platform.
test('at an underground stop Outside stands still on the platform while the train comes in and leaves', () => {
  const set = stage(PAST_AN_UNDERGROUND_STOP, [UNDER]);
  const { cameras, at, track } = set;
  const mark = track.stopPoint(track.stations[1]);
  cameras.update(500);
  cameras.show('outside');
  let there = null;
  const fades = ride(set, 500, 1500, (s) => {
    if (s < mark - 25 || s > mark + 25) return;
    there ??= cameras.camera.position.clone();
    assert.ok(cameras.camera.position.distanceTo(there) < 1e-6, `it moved, front at ${s}`);
  });
  assert.equal(fades, 2, 'one on the way to the platform and one back to the tunnel');
  set.frames(60, mark);
  assert.ok(Math.abs(at().x - 3.1) < 0.01 && Math.abs(at().y - 2.5) < 0.01, `${at().x.toFixed(1)} m left, ${at().y.toFixed(1)} m up`);
  const { fov } = cameras.camera;
  cameras.zoom(0.5);
  set.frames(1, mark);
  assert.ok(cameras.camera.position.distanceTo(there) < 1e-6, 'a scroll in leaves it where it stands');
  assert.ok(cameras.camera.fov < 0.7 * fov, 'and the scroll magnifies');
});

test('looking round underground leaves the player\'s angle in the open as it was, and C looks at the train again without a fade', () => {
  const set = stage([...PAST_AN_UNDERGROUND_STOP, { type: 'at_grade', s0: 2000, s1: 5000 }], [UNDER]);
  const { cameras, at, track } = set;
  const mark = track.stopPoint(track.stations[1]);
  const heading = () => cameras.rig.quaternion.clone().invert().multiply(cameras.camera.quaternion);
  set.frames(1, 2500);
  cameras.show('outside');
  set.frames(1, 2500);
  cameras.look(200, 40);
  set.frames(1, 2500);
  const mine = at();
  set.frames(60, mark);
  cameras.look(500, 100);
  set.frames(60, mark);
  set.frames(60, 2500);
  assert.ok(at().distanceTo(mine) < 0.05, `${at().distanceTo(mine)} m from the player's own place`);
  cameras.recentre();
  for (const s of [1400, mark]) {
    set.frames(90, s);
    const straight = heading();
    cameras.look(500, 100);
    set.frames(1, s);
    assert.ok(heading().angleTo(straight) > 0.5);
    cameras.recentre();
    for (let i = 0; i < 60; i++) {
      set.frames(1, s);
      assert.equal(darkness(set), 0);
    }
    assert.ok(heading().angleTo(straight) < 1e-6, `front at ${s}`);
  }
});

test('at an underground stop zooming out goes back along the platform, and zooming in comes back to the stand', () => {
  const set = stage(PAST_AN_UNDERGROUND_STOP, [UNDER]);
  const { cameras, at, track } = set;
  const mark = track.stopPoint(track.stations[1]);
  set.frames(1, mark);
  cameras.show('outside');
  set.frames(1, mark);
  const stand = at();
  let last = stand;
  for (let i = 0; i < 80; i++) {
    cameras.zoom(1.05);
    set.frames(1, mark);
    const now = at();
    assert.ok(now.x >= 2.6 && now.x <= stand.x + 1e-6 && now.z <= last.z + 1e-6, `${[now.x, now.y, now.z]}`);
    assert.ok(now.distanceTo(last) < 9);
    last = now;
  }
  assert.ok(Math.abs(last.z + 170) < 1, `${last.z.toFixed(0)} m back`);
  assert.equal(cameras.camera.fov, stage(PAST_AN_UNDERGROUND_STOP, [UNDER]).cameras.camera.fov);
  for (let i = 0; i < 80; i++) {
    cameras.zoom(1 / 1.05);
    set.frames(1, mark);
  }
  assert.ok(at().distanceTo(stand) < 1e-6, 'the stand again');
});

test('a drag up brings Outside down from where it starts, as far as a little below level', () => {
  const { cameras, at } = inTheOpen();
  cameras.show('outside');
  cameras.update(400);
  const start = at().y;
  cameras.look(0, -40);
  cameras.update(400);
  assert.ok(at().y < start - 2);
  cameras.look(0, -2000);
  cameras.update(400);
  assert.ok(at().y >= 1 - 1e-6, 'and never under the track');
});

test('from far off a tunnel brings a fade, and no flight at the train', () => {
  const set = stage([{ type: 'at_grade', s0: 0, s1: 2000 }, { type: 'bored_ring', s0: 2000, s1: 4000 }]);
  const { cameras, canvas, at } = set;
  cameras.update(1500);
  cameras.show('outside');
  cameras.zoom(8);
  set.frames(5, 1500);
  let last = at();
  let dark = false;
  for (let s = 1500; s < 2300; s += 0.5) {
    set.frames(1, s);
    dark ||= Number(canvas.style.opacity || 1) === 0;
    const step = at().distanceTo(last);
    assert.ok(step < 3 || Number(canvas.style.opacity || 1) < 0.2, `front at ${s}: ${step.toFixed(0)} m in one frame, in plain sight`);
    last = at();
  }
  assert.ok(dark);
  assert.ok(Math.abs(at().z + TRAIN.lengthM + PAST_END_M.first) < 0.01, `${at().z.toFixed(0)} m from the front in the tunnel`);
});

test('the four views, and E for the next spot in each', () => {
  const platform = (s) => ({ name: `At ${s}`, s_center: s, s_platform_start: s - 106, s_platform_end: s + 106 });
  const set = inTheOpen(1400, [platform(600), platform(850)]);
  const { cameras } = set;
  assert.deepEqual(VIEWS, ['cab', 'outside', 'passenger', 'trackside']);
  for (const name of VIEWS) {
    cameras.choose(name);
    assert.equal(cameras.current, name, 'at once, while the picture is still changing');
    set.frames(60, 400);
    assert.equal(cameras.mode, name === 'cab' ? 'cab' : 'outside');
    const before = cameras.camera.matrixWorld.clone();
    cameras.choose(name);
    set.frames(60, 400);
    assert.ok(cameras.camera.matrixWorld.equals(before), `${name}: it is on show already`);
    if (name === 'cab') cameras.look(200, 0);
    cameras.nextSpot();
    set.frames(60, 400);
    assert.equal(cameras.current, name);
    assert.equal(cameras.camera.matrixWorld.equals(before), name === 'cab', `${name}: the cab looks straight ahead again, the others go to another spot`);
  }
  for (const gone of ['free', 'above']) assert.throws(() => cameras.choose(gone));
});

test('from high up E turns the picture north up and back, gliding', () => {
  const set = inTheOpen(6000);
  const { cameras, at } = set;
  cameras.show('outside');
  set.frames(1, 2000);
  cameras.zoom(1000);
  set.frames(1, 2000);
  const before = at();
  const north = () => new Vector3(0, 0, -1).transformDirection(cameras.camera.matrixWorldInverse); // in the picture: x to the right, y up
  for (const northUp of [true, false]) {
    cameras.nextSpot();
    for (let i = 0; i < 90; i++) {
      set.frames(1, 2000);
      assert.equal(darkness(set), 0);
    }
    if (northUp) assert.ok(Math.abs(north().x) < 0.01 && north().y > 0.5, `${north().toArray()}`);
  }
  assert.ok(Math.abs(at().length() - before.length()) < 1, 'as far off as before');
});

test('V goes round the views and back to the cab, and Shift+V the other way', () => {
  for (const s of [400, 2000]) { // in the open air and in a tunnel
    const set = stage(INTO_A_TUNNEL);
    const { cameras } = set;
    set.frames(1, s);
    const go = (step) => Array.from({ length: 5 }, () => (cameras.next(step), set.frames(60, s), cameras.current));
    assert.deepEqual(go(1), ['outside', 'passenger', 'trackside', 'cab', 'outside']);
    assert.deepEqual(go(-1), ['cab', 'trackside', 'passenger', 'outside', 'cab']);
  }
});

test('no view changes to another by itself, and each can be chosen in a tunnel', () => {
  const set = stage([{ type: 'at_grade', s0: 0, s1: 2000 }, { type: 'bored_ring', s0: 2000, s1: 3000 }, { type: 'at_grade', s0: 3000, s1: 5000 }]);
  const { cameras } = set;
  for (const name of VIEWS) {
    set.frames(60, 2500);
    cameras.choose(name);
    for (const s of [2500, 4000, 2500, 1000]) {
      set.frames(60, s);
      assert.equal(cameras.current, name, `front at ${s}`);
    }
  }
});

test('a change of view goes through a moment of dark', () => {
  const set = inTheOpen();
  set.cameras.show('outside');
  set.frames(2, 400);
  set.cameras.choose('passenger');
  let darkest = 0;
  for (let i = 0; i < 60; i++) {
    set.frames(1, 400);
    darkest = Math.max(darkest, darkness(set));
  }
  assert.equal(darkest, 1);
  assert.equal(set.canvas.style.opacity, '', 'the picture is whole again');
});

test('after a change of ends Outside stays where it was and watches the same end', async () => {
  const { reversedFront } = await import('../src/track.js');
  const set = inTheOpen(3000);
  const { cameras } = set;
  cameras.show('outside');
  set.frames(2, 1000);
  const before = cameras.camera.position.clone();
  const change = { station: { reverse: { fold_s: 1030 } }, leftS: 3, turned: false };
  set.frames(2, 1000, change);
  // The line is straight here, so the turned train is stood the other way round by hand: the same track, the front at the old rear.
  const heading = cameras.rig.quaternion.clone();
  assert.ok(reversedFront(1000, 1030) > 1000 && heading);
  set.frames(1, 1000, { ...change, turned: true });
  assert.equal(cameras.current, 'outside', 'the view is still the player\'s');
  assert.ok(before.distanceTo(cameras.camera.position) > 10, 'it has been turned about on the train');
});

test('the Settings\' field of view holds in every view, and a scroll in the cab magnifies and comes back', () => {
  const set = inTheOpen();
  const { cameras } = set;
  cameras.setFov(60);
  set.frames(1, 400);
  assert.equal(cameras.camera.fov, 60);
  cameras.zoom(0.5);
  set.frames(1, 400);
  assert.ok(cameras.camera.fov < 35, `${cameras.camera.fov}`);
  cameras.recentre();
  set.frames(60, 400);
  assert.equal(cameras.camera.fov, 60);
});

test('two fingers on a touch screen zoom and do not turn the view', () => {
  const set = inTheOpen();
  const { cameras, canvas, at } = set;
  cameras.show('outside');
  set.frames(1, 400);
  const before = at();
  const finger = (type, pointerId, clientX) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'touch', pointerId, clientX, clientY: 300 }));
  finger('pointerdown', 1, 300);
  finger('pointerdown', 2, 400);
  finger('pointermove', 2, 500); // twice as far apart
  cameras.look(80, 0); // ui/touch.js reads the first finger
  set.frames(60, 400);
  const centre = new Vector3(0, 2.2, -11);
  assert.ok(Math.abs(at().distanceTo(centre) / before.distanceTo(centre) - 0.5) < 0.02);
  assert.ok(at().sub(centre).angleTo(before.sub(centre)) < 0.01);
  finger('pointerup', 1, 300);
  finger('pointerup', 2, 500);
  cameras.look(80, 0);
  set.frames(1, 400);
  assert.ok(at().sub(centre).angleTo(before) > 0.1);
});

const fromTheTrain = (cameras) => cameras.rig.worldToLocal(cameras.camera.position.clone()).sub({ x: 0, y: 2.2, z: -11 }).length();

/** How many times farther off the outside view ends after events, given so many to a frame. */
function zoomedBy(events, perFrame) {
  const { cameras, canvas, frames } = inTheOpen();
  cameras.show('outside');
  frames(1, 400);
  const before = fromTheTrain(cameras);
  let steepest = 1;
  let last = before;
  const frame = () => {
    frames(1, 400);
    steepest = Math.max(steepest, fromTheTrain(cameras) / last, last / fromTheTrain(cameras));
    last = fromTheTrain(cameras);
  };
  for (let i = 0; i < events.length; i += perFrame) {
    for (const [type, fields] of events.slice(i, i + perFrame)) {
      const event = Object.assign(new Event(type, { cancelable: true }), { deltaMode: 0, clientX: 0, clientY: 0, ...fields });
      canvas.dispatchEvent(event);
      assert.ok(event.defaultPrevented, `the page would zoom or scroll on ${type}`);
    }
    frame();
  }
  for (let i = 0; i < 60; i++) frame();
  return { times: last / before, steepest };
}
const split = (total, n, fields = {}) => Array.from({ length: n }, () => ['wheel', { deltaY: total / n, ...fields }]);

for (const [name, total, fields] of [['two-finger scroll', 600, {}], ['pinch', 80, { ctrlKey: true }]]) {
  test(`a ${name} on a trackpad zooms as far in 5 events as in 50`, () => {
    const few = zoomedBy(split(total, 5, fields), 1).times;
    const many = zoomedBy(split(total, 50, fields), 4).times; // several in one frame, as a trackpad sends them
    assert.ok(Math.abs(many / few - 1) < 0.01, `${few.toFixed(2)} times in 5, ${many.toFixed(2)} in 50`);
    assert.ok(few > 1.8 && few < 4, `${few.toFixed(2)} times farther off`);
    const back = zoomedBy([...split(total, 50, fields), ...split(-total, 50, fields)], 4).times;
    assert.ok(Math.abs(back - 1) < 0.01, `there and back ends at ${back.toFixed(2)}`);
  });
}

test('one notch of a mouse wheel is a small smooth step, the same in pixels and in lines', () => {
  const pixels = zoomedBy(split(100, 1), 1);
  const lines = zoomedBy(split(4, 1, { deltaMode: 1 }), 1);
  assert.ok(pixels.times > 1.1 && pixels.times < 1.2, `${pixels.times.toFixed(2)} times a notch`);
  assert.ok(Math.abs(lines.times / pixels.times - 1) < 0.01);
  assert.ok(pixels.steepest < 1.06, `${pixels.steepest.toFixed(2)} times in one frame`);
  assert.ok(zoomedBy(split(5000, 1), 1).times < 1.5, 'one wild event is kept in bounds');
});

test('a scroll and a hill move Outside as fast at 20 frames a second as at 120', async () => {
  const after = async (hz) => {
    const { cameras, canvas, frames } = inTheOpen();
    cameras.show('outside');
    frames(1, 400, null, hz);
    const far = fromTheTrain(cameras);
    canvas.dispatchEvent(Object.assign(new Event('wheel', { cancelable: true }), { deltaMode: 0, deltaY: 100 }));
    frames(0.1 * hz, 400, null, hz);
    const zoomed = fromTheTrain(cameras) / far;
    const { y } = cameras.camera.position;
    const hill = await block(cameras, [200, 30, 200], [0, 0, 0]); // 15 m high under the camera
    cameras.keepOver(() => [hill]);
    frames(0.1 * hz, 400, null, hz);
    return [zoomed, cameras.camera.position.y - y];
  };
  const [slow, fast] = [await after(20), await after(120)];
  assert.ok(Math.abs(slow[0] - fast[0]) < 0.005, `zoomed ${slow[0].toFixed(3)} and ${fast[0].toFixed(3)} times in a tenth of a second`);
  assert.ok(slow[1] > 1 && Math.abs(slow[1] / fast[1] - 1) < 0.05, `rose ${slow[1].toFixed(2)} and ${fast[1].toFixed(2)} m`);
});

test("Safari's own pinch zooms by what the fingers spread", () => {
  const pinch = (scales) => [['gesturestart', { scale: 1 }], ...scales.map((scale) => ['gesturechange', { scale }]), ['gestureend', { scale: scales.at(-1) }]];
  const few = zoomedBy(pinch([1.5, 2]), 1).times;
  const many = zoomedBy(pinch(Array.from({ length: 40 }, (_, i) => 1 + (i + 1) / 40)), 4).times;
  assert.ok(few < 0.6 && few > 0.3, `spreading to twice the width leaves it at ${few.toFixed(2)} of the distance`);
  assert.ok(Math.abs(many / few - 1) < 0.01);
});

test('Trackside opens beside the train right after a drag in another view', () => {
  const { cameras, canvas, frames } = stage(open(9000));
  const send = (type, x) => canvas.dispatchEvent(Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 1, button: 0, buttons: 1, clientX: x, clientY: 450 }));
  frames(2, 8000);
  cameras.show('outside');
  frames(60, 8000);
  send('pointerdown', 700);
  for (let x = 700; x < 800; x += 10) (send('pointermove', x), frames(1, 8000));
  send('pointerup', 800);
  cameras.show('trackside');
  let farthest = 0;
  for (let i = 0; i < 60; i++) {
    frames(1, 8000);
    farthest = Math.max(farthest, cameras.camera.position.distanceTo(cameras.rig.position));
  }
  assert.ok(farthest < 600, `${farthest.toFixed(0)} m from the train`);
});

// Changing views resets the drag done in the view before.
test('a view comes back at its own starting angle, however it was turned before', () => {
  for (const view of VIEWS) {
    const fresh = inTheOpen();
    fresh.cameras.show(view);
    fresh.frames(60, 400);
    const set = inTheOpen();
    set.cameras.show(view);
    set.frames(5, 400);
    set.cameras.look(300, 80);
    set.cameras.zoom(0.5);
    set.frames(30, 400);
    set.cameras.choose(VIEWS.find((other) => other !== view));
    set.frames(60, 400);
    set.cameras.choose(view);
    set.frames(60, 400);
    const turned = set.cameras.camera.quaternion.angleTo(fresh.cameras.camera.quaternion);
    const moved = set.cameras.camera.position.distanceTo(fresh.cameras.camera.position);
    assert.ok(turned < 0.01 && moved < 0.05, `${view}: ${turned.toFixed(3)} rad and ${moved.toFixed(2)} m off its start`);
  }
});

// Picture scripts held the camera by replacing cameras.update, which also works out cameras.s, the place the
// light, fog and models follow; a page's later stations were lit for its first. A held camera keeps its place.
test('a held camera is lit for its own place: held in an underground station while the train stands in the open', () => {
  const sections = [{ type: 'at_grade', s0: 0, s1: 1000 }, { type: 'box', s0: 1000, s1: 1100 }, { type: 'station_platform', s0: 1100, s1: 1313 }, { type: 'bored_ring', s0: 1313, s1: 3000 }];
  const set = stage(sections);
  set.frames(2, 400);
  const over = (s, up) => { const [x, y, z] = set.track.at(s); return [x, y + up, z]; };
  set.cameras.hold(over(1200, 1.6), over(1230, 1.6), 50);
  set.frames(2, 400);
  assert.ok(Math.abs(set.cameras.s - 1200) < 0.5, `cameras.s ${set.cameras.s}`);
  assert.ok(set.cameras.camera.position.distanceTo(new Vector3(...over(1200, 1.6))) < 0.01, 'the camera stays where it is held');
  assert.equal(set.cameras.camera.fov, 50);
  assert.equal(daylightAt(openStretches({ sections }, null), set.cameras.s, 25), 0, 'lit for the tunnel');
  set.cameras.letGo();
  set.frames(2, 400);
  assert.ok(set.cameras.s < 1000, `let go, the view is back with the train: ${set.cameras.s}`);
});

test('only a held camera high above the line counts as over the ground', () => {
  const set = stage([{ type: 'bored_ring', s0: 0, s1: 3000 }]);
  set.frames(2, 400);
  assert.equal(set.cameras.overGround, false);
  const over = (up) => { const [x, y, z] = set.track.at(1200); return [x, y + up, z]; };
  set.cameras.hold(over(41), over(0), 50);
  assert.equal(set.cameras.overGround, true);
  set.cameras.hold(over(10), over(0), 50);
  assert.equal(set.cameras.overGround, false, "a station's hall");
  set.cameras.hold(over(41), over(0), 50);
  set.cameras.letGo();
  assert.equal(set.cameras.overGround, false);
});

// game.js seats the passenger's eye (cameras.settle) every frame after cameras.update, and that undid a held
// pose, so every held picture from a seat showed the plain seat view.
test('a held pose in the Passenger view survives settle(), and without a hold settle() still seats the camera', () => {
  const set = inTheOpen();
  set.cameras.choose('passenger');
  set.frames(90, 400);
  const saloon = set.cameras.rig; // one saloon standing where the train is will do
  const saloons = Array(20).fill(saloon);
  const over = (s, side, up) => { const [x, y, z] = set.track.at(s); return new Vector3(x + side, y + up, z); };
  const eye = over(400, 30, 5), aim = over(500, 30, 5);
  set.cameras.hold(eye, aim, 50);
  set.frames(1, 400);
  set.cameras.settle(saloons);
  assert.ok(set.cameras.camera.position.distanceTo(eye) < 0.01, `the held eye stays put: ${set.cameras.camera.position.toArray()}`);
  const looks = set.cameras.camera.getWorldDirection(new Vector3());
  assert.ok(looks.dot(aim.clone().sub(eye).normalize()) > 0.999, `it still looks at the held aim: ${looks.toArray()}`);
  set.cameras.letGo();
  set.frames(1, 400);
  set.cameras.settle(saloons);
  const seat = saloon.worldToLocal(set.cameras.camera.position.clone());
  assert.ok(seat.length() < 25, `let go, the eye is back in a seat: ${seat.toArray()}`);
});

test('asked for less motion, the view stays in the cab while the ends change, and cuts to the other one', () => {
  const place = (calm) => {
    const s = stage([{ type: 'station', s0: 0, s1: 3000 }], [], { calm });
    s.frames(5, 1000);
    const before = s.cameras.camera.position.clone();
    const change = { station: { reverse: { fold_s: 1100 } }, leftS: STOP.changeEndsS * 0.6, turned: false };
    s.frames(1, 1000, change);
    return before.distanceTo(s.cameras.camera.position);
  };
  assert.ok(place(false) > 5, 'the walk');
  assert.ok(place(true) < 0.01, 'no walk');
});

// game.js read this from cameras.view, which knows only 'cab' and 'outside', so Trackside counted as riding along.
test('only Trackside does not ride with the train, for how often the sun shadows are drawn', () => {
  const set = VIEWS.map((name) => {
    const { cameras } = inTheOpen();
    cameras.show(name);
    return [name, cameras.ridesTrain];
  });
  assert.deepEqual(set, [['cab', true], ['outside', true], ['passenger', true], ['trackside', false]]);
});

test('a pose held right after a change of view shows the train as the new view does, not as the cab does', () => {
  const set = stage(open(4000));
  set.frames(2, 1000);
  set.cameras.choose('outside');
  set.cameras.hold([1000, 5, 20], [1000, 2, 0], 50); // in the same instant: the change is still waiting for the dark
  set.frames(5, 1000);
  assert.equal(set.cameras.view, 'outside');
});
