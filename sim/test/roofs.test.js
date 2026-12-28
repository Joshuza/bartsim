// A platform roof beside open track between Outside's camera and the train (src/views/roofs.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createTrack } from '../src/track.js';
const { createLongWalls } = await import('../src/views/longWalls.js');
import { asideUnder, createRoofs } from '../src/views/roofs.js';
import { open, stage } from './cameraStage.js';

const WEST_OAKLAND = { name: 'West Oakland', s_center: 1506.7, s_platform_start: 1400, s_platform_end: 1613.4, platform_side: 'right' };

test('it says how far a roof stands between the camera and the train: fully over the roof, not at all under it or beyond its ends', () => {
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const track = createTrack({ points, stations: [{ ...WEST_OAKLAND, name: 'A', s_center: 107, s_platform_start: 0, s_platform_end: 213 }, WEST_OAKLAND] });
  const roofs = createRoofs(track);
  const mark = track.stopPoint(track.stations[1]);
  const middle = mark - 90;
  assert.equal(roofs.hides({ s: middle, l: -11, h: 6.5 }, middle), 1, 'the player\'s angle, over the middle of the roof');
  const nearEnd = roofs.hides({ s: mark + 5, l: -11, h: 5 }, mark - 50);
  assert.ok(nearEnd > 0 && nearEnd <= 1, `from past the end, where the line to the train still passes the roof: ${nearEnd}`);
  assert.equal(roofs.hides({ s: middle, l: -8, h: 2.5 }, middle), 0, 'on the platform it sees the train under the roof');
  assert.equal(roofs.hides({ s: middle, l: 3, h: 6.5 }, middle), 0, 'over the other track nothing is between');
  assert.equal(roofs.hides({ s: mark + 90, l: -11, h: 6.5 }, mark + 90), 0, 'past the roof');
  assert.equal(roofs.hides({ s: middle, l: -100, h: 20 }, middle), 0, 'from far off the train shows past the ends of the roof');
});

test('the player\'s own angle drops under the eaves at West Oakland, keeps its bearing, and comes back up after it, all without a jerk', () => {
  const set = stage(open(4000), [WEST_OAKLAND]);
  const { cameras } = set;
  cameras.show('outside');
  set.frames(2, 1000);
  cameras.look(-230, 0); // round to the right side of the train
  set.frames(60, 1000);
  const before = set.at();
  assert.ok(before.x < -6 && before.y > 5, `${before.toArray().map((v) => v.toFixed(1))}`);
  let [lowest, nearest, fastest, last] = [Infinity, Infinity, 0, before.clone()];
  for (let s = 1000; s < 2200; s += 0.3) {
    set.frames(1, s);
    const at = set.at();
    lowest = Math.min(lowest, at.y);
    nearest = Math.min(nearest, Math.abs(at.x));
    fastest = Math.max(fastest, at.distanceTo(last));
    last = at.clone();
    assert.ok(Math.abs(at.z - before.z) < 0.05, 'it keeps its place along the track');
  }
  assert.ok(lowest < 3.4 && lowest > 3.0, `down to ${lowest.toFixed(1)} m, a person's eye on the far platform under the eaves`);
  assert.ok(nearest < 7.5 && nearest > 6.5, `in to ${nearest.toFixed(1)} m from the track, past the parapet`);
  assert.ok(fastest < 0.25, `${fastest.toFixed(2)} m in a frame`);
  assert.ok(last.distanceTo(before) < 0.05, 'and is back');
});

test('dragged up past the roof\'s edge the camera stays under the eaves without a lurch', () => {
  const s = 1530; // the end car it watches is beside the roof
  const heights = (name) => {
    const set = stage(open(4000), [{ ...WEST_OAKLAND, name }]);
    const { cameras } = set;
    cameras.show('outside');
    set.frames(2, s);
    cameras.look(-230, 0);
    const dragged = (frames, dy) => Array.from({ length: frames }, () => {
      cameras.look(0, dy);
      set.frames(1, s);
      return set.at().y;
    });
    dragged(60, -4); // down, under the roof
    dragged(400, 0);
    return [...dragged(14, 4), ...dragged(300, 0)];
  };
  const [roof, none] = [heights('West Oakland'), heights('No roof')];
  const taken = roof.map((h, i) => none[i] - h);
  assert.ok(roof[0] < 4.55 && none.at(-1) > 4.55 && none.at(-1) < 8, `from ${roof[0].toFixed(1)} to ${none.at(-1).toFixed(1)} m`);
  assert.equal(taken[0], 0, 'nothing changes under the roof');
  assert.ok(roof.at(-1) < 3.4, `${roof.at(-1).toFixed(1)} m: back under the eaves, where the train shows`);
  const fastest = Math.max(...taken.slice(1).map((m, i) => Math.abs(m - taken[i])));
  assert.ok(fastest < 0.2, `${fastest.toFixed(2)} m in a frame`);
});

test('going under the eaves and back out takes about half a second, at 30 or 120 frames a second alike', () => {
  const seconds = (hz) => {
    const set = stage(open(4000), [WEST_OAKLAND]);
    const { cameras } = set;
    cameras.show('outside');
    set.frames(2, 1000, null, hz);
    cameras.look(-230, 0);
    set.frames(hz, 1000, null, hz);
    const heights = (s) => Array.from({ length: 2 * hz }, () => { // the train is beside the roof, or clear of it, at once
      set.frames(1, s, null, hz);
      return set.at().y;
    });
    const high = set.at().y;
    const down = heights(1530);
    const low = down.at(-1);
    const up = heights(1000);
    assert.ok(high - low > 2 && Math.abs(up.at(-1) - high) < 0.05, `${high.toFixed(1)} m to ${low.toFixed(1)} m and back`);
    const near = 0.05 * (high - low); // within 5 % of the way
    return [down.findIndex((y) => y < low + near), up.findIndex((y) => y > high - near)].map((i) => (i + 1) / hz);
  };
  const [slow, fast] = [seconds(30), seconds(120)];
  for (const s of [...slow, ...fast]) assert.ok(s > 0.35 && s < 0.65, `down and up: ${slow.map((t) => t.toFixed(2))} s at 30 a second, ${fast.map((t) => t.toFixed(2))} s at 120`);
});

test('under a canopy over both tracks, a turned camera above it goes under it from either side', () => {
  // El Cerrito del Norte: the concrete canopy covers both tracks and both platforms, and from over it the roof hid the train.
  const DEL_NORTE = { name: 'El Cerrito Del Norte', s_center: 1506.7, s_platform_start: 1400, s_platform_end: 1613.4, platform_side: 'right' };
  const points = [];
  for (let s = 0; s <= 3000; s += 2) points.push([s, s, 0, 0]);
  const track = createTrack({ points, stations: [{ ...DEL_NORTE, name: 'A', s_center: 107, s_platform_start: 0, s_platform_end: 213 }, DEL_NORTE] });
  const roofs = createRoofs(track);
  const mark = track.stopPoint(track.stations[1]);
  const middle = mark - 90;
  assert.equal(roofs.hides({ s: middle, l: 11, h: 6.5 }, middle), 1, 'from over the far platform');
  assert.equal(roofs.hides({ s: middle, l: -11, h: 6.5 }, middle), 1, 'from over its own platform');
  assert.equal(roofs.hides({ s: middle, l: -8, h: 3.2 }, middle), 0, 'under the canopy it sees the train');
  assert.equal(roofs.hides({ s: mark + 70, l: 11, h: 6.5 }, mark + 70), 0, 'past the canopy');
});

test('the player\'s own angle goes under the del Norte canopy on the way past and comes back up, without a jerk', () => {
  const DEL_NORTE = { name: 'El Cerrito Del Norte', s_center: 1506.7, s_platform_start: 1400, s_platform_end: 1613.4, platform_side: 'right' };
  for (const turn of [-230, 230]) { // round to either side of the train
    const set = stage(open(4000), [DEL_NORTE]);
    const { cameras } = set;
    cameras.show('outside');
    set.frames(2, 1000);
    cameras.look(turn, 0);
    set.frames(60, 1000);
    const before = set.at();
    let [lowest, fastest, last] = [Infinity, 0, before.clone()];
    for (let s = 1000; s < 2200; s += 0.3) {
      set.frames(1, s);
      const at = set.at();
      lowest = Math.min(lowest, at.y);
      fastest = Math.max(fastest, at.distanceTo(last));
      last = at.clone();
    }
    assert.ok(before.y > 5, `turned ${turn}: from ${before.y.toFixed(1)} m`);
    assert.ok(lowest < 3.4, `turned ${turn}: down to ${lowest.toFixed(1)} m, under the canopy`);
    assert.ok(fastest < 0.3, `turned ${turn}: ${fastest.toFixed(2)} m in a frame`);
    assert.ok(last.distanceTo(before) < 0.05, `turned ${turn}: and is back`);
  }
});

test('at every covered stop the camera goes under the roof from all round, and comes back up, without a jerk', () => {
  // The way each roof is on the northbound track: over the train, or a canopy on its left that covers half of it.
  for (const [name, sides] of [['San Francisco International Airport', [-1, 1]], ['Millbrae', [-1, 1]], ['El Cerrito Plaza', [-1, 1]], ['Colma', [1]], ['Daly City', [1]], ['MacArthur', [1]]]) {
    for (const side of sides) {
      for (const steep of [0, 200]) { // as it was, and dragged up until it looks nearly straight down
        const set = stage(open(4000), [{ ...WEST_OAKLAND, name }]);
        const { cameras } = set;
        cameras.show('outside');
        set.frames(2, 1000);
        cameras.look(side < 0 ? -230 : 40, steep);
        set.frames(60, 1000);
        const before = set.at();
        const from = `${name}, from ${before.toArray().map((v) => v.toFixed(1))}`;
        assert.ok(before.x * side > 0 && before.y > 5, from);
        let [lowest, fastest, last] = [Infinity, 0, before.clone()];
        for (let s = 1000; s < 2200; s += 0.3) {
          set.frames(1, s);
          const at = set.at();
          if (at.y < lowest) {
            lowest = at.y;
            assert.ok(at.y > 3.5 || Math.abs(at.x) > 1.75, `${from}: not in the cars`);
          }
          fastest = Math.max(fastest, at.distanceTo(last));
          last = at.clone();
        }
        assert.ok(lowest < 3.5, `${from}: down to ${lowest.toFixed(1)} m`);
        assert.ok(fastest < 0.3, `${from}: ${fastest.toFixed(2)} m in a frame`);
        assert.ok(last.distanceTo(before) < 0.05, `${from}: and is back`);
      }
    }
  }
});

test('a roof is where that direction has it, and holds on the way back out of a reversal', () => {
  const track = (name, modelDir, reverse) => ({ modelDir, stations: [{ name, reverse }], stopPoint: () => 1000 });
  const from = (name, modelDir, m, l, reverse) => createRoofs(track(name, modelDir, reverse)).hides({ s: 1000 + m, l, h: 9 }, 1000 + m);
  assert.equal(from('MacArthur', 1, -20, 8), 1);
  assert.equal(from('MacArthur', -1, -20, 8), 0, 'the southbound track stops farther on past the canopy');
  assert.equal(from('MacArthur', -1, -120, 8), 1);
  assert.equal(from('MacArthur', 1, -60, -8), 0, 'and from the open side the train shows');
  const low = (l, h) => createRoofs(track('Daly City', -1)).hides({ s: 900, l, h }, 900);
  assert.equal(low(-11.8, 10.4), 1, 'over the canopy at Daly City only the tops of the windows show past its edge');
  assert.equal(low(-21, 5), 0, 'from past the far edge of a canopy and lower than it, the train shows under it');
  assert.equal(low(-12, 8), 1, 'and from over it not');
  const reverse = { fold_s: 1010 };
  assert.equal(from('San Francisco International Airport', 1, 200, 8, reverse), 1, 'on the way out, under the same roof');
  assert.equal(from('San Francisco International Airport', 1, 370, 8, reverse), 0, 'and past its end');
});

test('under a roof the camera stays beside the train, and goes over it in one smooth move once the player has gone round', () => {
  assert.equal(asideUnder(2, 14), 3.2, 'beside the cars where it looks along the train');
  assert.equal(asideUnder(0.1, 0), 7, 'and back from them where it looks at their side, also from right above');
  const set = stage(open(4000), [{ ...WEST_OAKLAND, name: 'San Francisco International Airport' }]);
  const { cameras } = set;
  cameras.show('outside');
  set.frames(2, 1530);
  cameras.look(20, 40);
  set.frames(90, 1530);
  let [last, fastest, crossed] = [set.at(), 0, 0];
  for (let frame = 0; frame < 900; frame++) { // slowly all the way round
    cameras.look(1, 0);
    set.frames(1, 1530);
    const at = set.at();
    fastest = Math.max(fastest, at.distanceTo(last));
    if (Math.sign(at.x) !== Math.sign(last.x)) crossed++;
    assert.ok(Math.abs(at.x) > 1.75 || at.y > 3.46, `over the cars and not in them: ${at.toArray().map((v) => v.toFixed(2))}`);
    last = at;
  }
  assert.equal(crossed, 2, 'over once at each end');
  assert.ok(fastest < 0.4, `${fastest.toFixed(2)} m in a frame`);
});

test('looking along the train under a roof the camera stands clear of the boxes on the platform', () => {
  // At SFO two metal boxes fill the platform from about 3 to 6 m out, and from behind the camera went through both.
  for (const side of [-1, 1]) {
    const set = stage(open(4000), [{ ...WEST_OAKLAND, name: 'San Francisco International Airport' }]);
    const { cameras } = set;
    cameras.show('outside');
    set.frames(2, 1000);
    cameras.look(side < 0 ? -70 : 40, 0); // behind the train, on its right or its left
    set.frames(60, 1000);
    set.frames(240, 1500); // beside the roof
    const { x, y } = set.at();
    assert.ok(y < 3.4 && x * side > 2.4 && x * side < 2.8, `${x.toFixed(1)} m to the side, ${y.toFixed(1)} m up`);
  }
  // At Millbrae a block of stairs is 5 m out beside the first car as it stands at the stop.
  const set = stage(open(4000), [{ ...WEST_OAKLAND, name: 'Millbrae' }]);
  set.cameras.show('outside');
  set.frames(2, 1000);
  set.cameras.look(200, 0); // straight to its left
  set.frames(60, 1000);
  set.frames(240, 1500);
  const { x, y } = set.at();
  assert.ok(y < 3.4 && x > 3.5 && x < 4.1, `Millbrae: ${x.toFixed(1)} m to the side, ${y.toFixed(1)} m up`);
});

test('where a wall stands beside the train under a roof the camera goes under it on the other side, without a jerk', () => {
  for (const name of ['Colma', 'MacArthur']) {
    for (const [turn, steep] of [[-95, 0], [-95, 200], [-100, 200], [-80, 200], [160, 200]]) { // over the train, or on the wall's side of it
      const set = stage(open(4000), [{ ...WEST_OAKLAND, name }]);
      set.cameras.show('outside');
      set.frames(2, 1000);
      set.cameras.look(turn, steep);
      set.frames(60, 1000);
      let [last, fastest] = [set.at(), 0];
      const before = last;
      for (let s = 1000; s < 2200; s += 0.3) {
        set.frames(1, s);
        const at = set.at();
        fastest = Math.max(fastest, at.distanceTo(last));
        last = at;
        assert.ok(at.y > 3.5 || at.x > 1.75, `${name}, turned ${turn}, ${steep}: ${at.x.toFixed(1)} m to the left, ${at.y.toFixed(1)} m up`);
      }
      assert.ok(fastest < 0.4, `${name}, turned ${turn}, ${steep}: ${fastest.toFixed(2)} m in a frame`);
      assert.ok(last.distanceTo(before) < 0.05, `${name}, turned ${turn}, ${steep}: and is back`);
    }
  }
});

test('behind a train that leaves, the camera stays under a roof until it is past the end itself', () => {
  const track = { modelDir: -1, stations: [{ name: 'MacArthur' }], stopPoint: () => 1000 }; // the roof ends at 918
  const hides = (watched) => createRoofs(track).hides({ s: watched - 19, l: 3.2, h: 8 }, watched);
  assert.equal(hides(936), 1, 'the car is 18 m past the end and the camera is still 1 m inside');
  assert.equal(hides(980), 0, 'and well past it');
});

test('the turned camera comes in front of a long wall beside the track and goes back out after it, without a jerk', () => {
  // North of Balboa Park houses stand 3 m to the right of the track for 360 m, and the camera rode along inside them.
  const set = stage(open(4000), [{ name: 'Balboa Park', s_center: 1106.7, s_platform_start: 1000, s_platform_end: 1213.4, platform_side: 'right' }]);
  set.cameras.show('outside');
  set.frames(2, 1400);
  set.cameras.look(-230, 0); // round to its right
  set.frames(60, 1400);
  let [last, fastest, inFront] = [set.at(), 0, Infinity];
  const before = last;
  for (let s = 1400; s < 2500; s += 0.5) { // 30 m/s
    set.frames(1, s);
    const at = set.at();
    fastest = Math.max(fastest, at.distanceTo(last));
    inFront = Math.min(inFront, Math.abs(at.x));
    last = at;
  }
  assert.ok(before.x < -8, `turned to its right: ${before.x.toFixed(1)} m`);
  assert.ok(inFront < 3.1, `${inFront.toFixed(1)} m from the middle of the track at the nearest`);
  assert.ok(fastest < 0.5, `${fastest.toFixed(2)} m in a frame`);
  assert.ok(last.distanceTo(before) < 0.05, 'and is back');
});

test('beside a bank close to the cars the turned camera rises over the train and comes back down, without a jerk', () => {
  const set = stage(open(4000), [{ name: 'Daly City', s_center: 2506.7, s_platform_start: 2400, s_platform_end: 2613.4, platform_side: 'right' }]);
  set.cameras.show('outside');
  set.frames(2, 1200);
  set.cameras.look(-230, 0); // round to its right
  set.frames(60, 1200);
  let [last, fastest, highest, inFront] = [set.at(), 0, 0, Infinity];
  const before = last;
  for (let s = 1200; s < 2100; s += 0.5) { // 30 m/s
    set.frames(1, s);
    const at = set.at();
    fastest = Math.max(fastest, at.distanceTo(last));
    highest = Math.max(highest, at.y - before.y);
    inFront = Math.min(inFront, Math.abs(at.x));
    last = at;
  }
  assert.ok(before.x < -8, `turned to its right: ${before.x.toFixed(1)} m`);
  assert.ok(inFront < 4.1, `${inFront.toFixed(1)} m from the middle of the track at the nearest`);
  assert.ok(highest > 3 && highest < 13, `${highest.toFixed(1)} m higher`);
  assert.ok(fastest < 0.6, `${fastest.toFixed(2)} m in a frame`);
  assert.ok(last.distanceTo(before) < 0.05, 'and is back');
});

test('at Balboa Park the turned camera stays inside the station\'s walls, or over the near one', () => {
  // The station lies in a cut between walls 1.9 m to the right and 11.1 m to the left, and outside them the camera was under the street.
  for (const modelDir of [1, -1]) {
    const mark = 1000;
    const walls = createLongWalls({ modelDir, stations: [{ name: 'Balboa Park' }], stopPoint: () => mark });
    for (let s = mark - 185; s <= mark + 30; s += 5) {
      const [left, right] = [15.4, -7].map((l) => walls.at({ s, l, h: 1.4 }));
      assert.ok(left.share === 1 && left.clear < 11.1, `${s}: ${left.clear} m to the left`);
      assert.ok(right.share === 1 && right.up > 10, `${s}: ${right.up} m up on the right`);
    }
  }
});

test('turned fast past the end of a long wall, the camera goes back out without a jump', () => {
  // How far the wall holds it from where it would be without the wall, frame by frame.
  const s = 2130; // it watches the train where the houses north of Balboa Park end
  const drag = (name) => {
    const set = stage(open(4000), [{ name, s_center: 1106.7, s_platform_start: 1000, s_platform_end: 1213.4, platform_side: 'right' }]);
    set.cameras.show('outside');
    set.frames(2, s);
    set.cameras.look(-230, 0); // round to its right
    set.frames(60, s);
    for (let i = 0; i < 6; i++) set.cameras.zoom(1.08); // to about 35 m off
    set.frames(120, s);
    return Array.from({ length: 150 }, (_, frame) => {
      if (frame < 24) set.cameras.look(-14, 0); // round past the front of the train in 0.4 s
      set.frames(1, s);
      return set.at();
    });
  };
  const [walled, free] = [drag('Balboa Park'), drag('No wall')];
  const held = walled.map((at, i) => at.distanceTo(free[i]));
  const fastest = Math.max(...held.slice(1).map((m, i) => Math.abs(m - held[i])));
  assert.ok(held[0] > 20, `${held[0].toFixed(1)} m closer in beside the houses`);
  assert.ok(held.at(-1) < 0.05, 'and all the way back out');
  assert.ok(fastest < 4, `${fastest.toFixed(1)} m in a frame, where the drag itself moves it up to 3 m`);
});

test('at the airport the player\'s own angle goes under the hall roof and back out slowly, at the speed the train runs there', () => {
  const HZ = 60;
  const SPEED = 15; // m/s, as on the bend before the hall
  const set = stage(open(4000), [{ ...WEST_OAKLAND, name: 'San Francisco International Airport' }]);
  const { cameras } = set;
  cameras.show('outside');
  set.frames(2, 1000);
  cameras.look(-230, 0);
  set.frames(HZ, 1000);
  const heights = [];
  for (let s = 1000; s < 2200; s += SPEED / HZ) {
    set.frames(1, s);
    heights.push(set.at().y); // over the rail
  }
  const inASecond = heights.slice(HZ).map((y, i) => Math.abs(y - heights[i]));
  assert.ok(Math.max(...heights) - Math.min(...heights) > 2, `it does go in under the roof: ${Math.max(...heights).toFixed(1)} to ${Math.min(...heights).toFixed(1)} m`);
  assert.ok(Math.max(...inASecond) < 0.9, `${Math.max(...inASecond).toFixed(1)} m up or down in a second`);
});
