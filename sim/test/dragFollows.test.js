// A drag only turns the view on show, the way the pointer goes and as fast as it goes. Run with:
// node --test test/dragFollows.test.js
// Dragging in a station must not flip the view to the other side, and after a zoom a drag still goes the way the pointer goes.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { TRAIN } from '../src/config.js';
import { stage } from './cameraStage.js';

const POWELL = { name: 'Powell Street', s_center: 1000, s_platform_start: 893, s_platform_end: 1106, platform_side: 'left' };
const PAST_A_STOP = [{ type: 'bored_ring', s0: 0, s1: 893 }, { type: 'station_platform', s0: 893, s1: 1106 }, { type: 'bored_ring', s0: 1106, s1: 2000 }];
const darkness = ({ canvas }) => 1 - Number(canvas.style.opacity || 1);
const TURN_PX = 3400; // once round where it stands still, in a window 900 pixels high (look.js)

/** Outside with the front of the train standing at `fromMark` metres past the stop's mark. */
function outsideAt(fromMark) {
  const set = stage(PAST_A_STOP, [POWELL]);
  const s = set.track.stopPoint(set.track.stations[1]) + fromMark;
  set.frames(1, s);
  set.cameras.show('outside');
  set.frames(30, s);
  return { ...set, s };
}

/** Drag slowly to the right for a whole turn, 4 pixels a frame. Calls each() after every frame. Returns how often it went dark. */
function dragRound(set, each = () => {}) {
  let fades = 0;
  let wasDark = false;
  for (let i = 0; i < TURN_PX / 4; i++) {
    set.cameras.look(4, 0);
    set.frames(1, set.s);
    const dark = darkness(set) === 1;
    fades += dark && !wasDark;
    wasDark = dark;
    each();
  }
  return fades;
}

// The train comes in and leaves through the tunnel, where Outside stands past one end of it. A drag past square to the
// track went dark and came out past the other end.
for (const [when, fromMark] of [['coming in', -45], ['leaving', 35], ['in the tunnel', -600]]) {
  test(`a drag never takes Outside to the other end of the train: ${when}`, () => {
    const set = outsideAt(fromMark);
    const behind = () => set.at().z < -TRAIN.lengthM;
    const was = behind();
    const fades = dragRound(set, () => assert.equal(behind(), was, `went to the other end: ${set.at().toArray()}`));
    assert.equal(fades, 0, 'and it never went dark');
  });
}

// The walls are all there is to see in a station, and an orbit turned them against the pointer, stopped dead where the room
// ended, and went dark where a stair was in the way. Now the player looks round from where the camera stands.
for (const [when, fromMark] of [['at a stop', 0], ['in a tunnel', -600]]) {
  test(`${when} a drag looks all the way round from where Outside stands, with the picture under the pointer`, () => {
    const set = outsideAt(fromMark);
    const { cameras } = set;
    const stood = cameras.camera.position.clone();
    const perPixel = Math.atan((2 * Math.tan((80 * Math.PI) / 360)) / 900); // of a picture 900 pixels high at 80 degrees
    cameras.setFov(80);
    const flat = () => cameras.camera.getWorldDirection(new Vector3()).setY(0).normalize();
    let round = 0;
    for (let i = 0; i < 400; i++) {
      const before = flat();
      cameras.look(10, 0);
      set.frames(1, set.s);
      const turn = turnOf(before, cameras.camera);
      assert.ok(turn.left && Math.abs(before.angleTo(flat()) / (10 * perPixel) - 1) < 0.01, `${before.angleTo(flat())} after ${round}`);
      round += before.angleTo(flat());
      assert.ok(cameras.camera.position.distanceTo(stood) < 1e-6, 'it stays where it stands');
    }
    assert.ok(round > 2 * Math.PI, `${round} radians round`);
  });
}

/** The angle between where the camera looked before and after, and which way it turned. */
function turnOf(before, camera) {
  const after = camera.getWorldDirection(new Vector3());
  return { angle: before.angleTo(after), left: before.clone().cross(after).y > 0, up: after.y > before.y };
}

// The cab, a seat and the trackside spot turned 0.003 radians a pixel at any field of view: at the Settings' 80 degrees the
// picture went 1.6 times as fast as the pointer, at 40 degrees 3.7 times.
for (const [fov, zoom] of [[80, 1], [40, 1], [80, 0.5], [110, 0.25]]) {
  test(`in the cab a drag keeps the picture under the pointer: ${fov} degrees, zoomed in ${1 / zoom} times`, () => {
    const set = stage([{ type: 'at_grade', s0: 0, s1: 1400 }]);
    const { cameras } = set;
    cameras.setFov(fov);
    if (zoom !== 1) cameras.zoom(zoom);
    set.frames(30, 400);
    const shownFov = (cameras.camera.fov * Math.PI) / 180;
    const pixels = 100;
    const angle = Math.atan((pixels * 2 * Math.tan(shownFov / 2)) / 900); // what brings a point 100 pixels from the middle into it
    for (const [dx, dy] of [[pixels, 0], [0, pixels]]) {
      const before = cameras.camera.getWorldDirection(new Vector3());
      cameras.look(dx, dy);
      set.frames(1, 400);
      const turn = turnOf(before, cameras.camera);
      assert.ok(Math.abs(turn.angle / angle - 1) < 0.03, `${dx ? 'across' : 'down'}: ${turn.angle.toFixed(4)} radians for ${angle.toFixed(4)}`);
      if (dx) assert.ok(turn.left, 'a drag to the right turns the head left, so the picture goes right with the pointer');
      else assert.ok(turn.up, 'a drag down tilts the head up, so the picture goes down with the pointer');
      cameras.look(-dx, -dy); // back to straight ahead, zoom kept
      set.frames(1, 400);
    }
  });
}
