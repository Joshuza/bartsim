// The hand on the view (src/views/hand.js): how a drag starts, follows, eases out and ends, and that nothing else moves
// the view meanwhile. Real pointer events on the cameras. Run with: node --test test/hand.test.js
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Vector3 } from 'three';
import { open, stage } from './cameraStage.js';

/** The cameras in a view, with a mouse. turned(): radians the picture has turned to the left since the start. */
function withMouse(view = 'cab', options = {}) {
  const set = stage(open(3000), [], options);
  const { cameras, canvas } = set;
  set.frames(1, 1000);
  cameras.show(view);
  set.frames(1, 1000);
  const heading = () => Math.atan2(...['x', 'z'].map((k) => cameras.camera.getWorldDirection(new Vector3())[k]));
  let [last, sum] = [heading(), 0];
  const send = (type, x, y, buttons = 1, fields = {}) => canvas.dispatchEvent(
    Object.assign(new Event(type), { pointerType: 'mouse', pointerId: 1, button: 0, buttons, clientX: x, clientY: y, movementX: 999, movementY: 999, ...fields }),
  );
  return {
    ...set,
    send,
    frame(hz = 60) {
      set.frames(1, 1000, null, hz);
      const step = Math.atan2(Math.sin(heading() - last), Math.cos(heading() - last));
      sum += step;
      last = heading();
      return step;
    },
    turned: () => sum,
  };
}

/** Drag to the right at pxPerS for `s` seconds and let go. Returns the steps after it. */
function flick(mouse, { hz = 60, s = 0.5, pxPerS = 400, restS = 0 } = {}) {
  let x = 300;
  mouse.send('pointerdown', x, 600);
  for (let i = 0; i < s * hz; i++) {
    mouse.send('pointermove', (x += pxPerS / hz), 600);
    mouse.frame(hz);
  }
  for (let i = 0; i < restS * hz; i++) mouse.frame(hz);
  const atRelease = mouse.turned();
  mouse.send('pointerup', x, 600, 0);
  const after = Array.from({ length: 2 * hz }, () => mouse.frame(hz));
  return { atRelease, after, px: x - 300 };
}

test('a drag follows the pointer closely, glides a little after it, and slows down evenly', () => {
  const mouse = withMouse();
  const perPx = withMouse();
  perPx.cameras.look(1, 0);
  const px = perPx.frame(); // radians for one pixel
  const { atRelease, after, px: dragged } = flick(mouse);
  assert.ok(atRelease / px > dragged - 16 && atRelease / px <= dragged + 1, `${(atRelease / px).toFixed(0)} of ${dragged} pixels when let go: less than 40 ms behind`);
  for (let i = 1; i < after.length; i++) assert.ok(after[i] >= -1e-9 && after[i] <= after[i - 1] + 0.1 * px, `frame ${i}: it only slows down`);
  const glide = (mouse.turned() / px) - dragged;
  assert.ok(glide > 15 && glide < 70, `${glide.toFixed(0)} pixels of glide`);
  assert.ok(after.slice(60).every((step) => Math.abs(step) < 1e-6), 'at rest within a second');
});

test('the same drag turns the view as far at 30, 60 and 144 frames a second', () => {
  const ends = [30, 60, 144].map((hz) => {
    const mouse = withMouse();
    const { px } = flick(mouse, { hz });
    return mouse.turned() / px;
  });
  for (const end of ends) assert.ok(Math.abs(end / ends[1] - 1) < 0.03, ends.join());
});

test('a pointer that rests before it lets go leaves no glide, and a press stops one at once', () => {
  const rested = flick(withMouse(), { restS: 0.25 });
  assert.ok(Math.abs(rested.after.reduce((sum, step) => sum + step, 0)) < 0.002);
  const mouse = withMouse();
  let x = 0;
  mouse.send('pointerdown', x, 600);
  for (let i = 0; i < 20; i++) (mouse.send('pointermove', (x += 10), 600), mouse.frame());
  mouse.send('pointerup', x, 600, 0);
  assert.ok(mouse.frame() > 0.001, 'it glides');
  mouse.send('pointerdown', x, 600);
  assert.equal(mouse.frame(), 0);
});

test('with less motion asked for a drag is raw and stops where it is let go', () => {
  const { after } = flick(withMouse('cab', { calm: true }));
  assert.ok(after.every((step) => step === 0));
});

test('only a drag that began on the view turns it, measured by where the pointer is', () => {
  const mouse = withMouse();
  mouse.send('pointermove', 700, 500); // pressed on a button of the HUD and slid off it
  mouse.frame();
  assert.equal(mouse.turned(), 0);
  mouse.send('pointerdown', 700, 500);
  mouse.send('pointermove', 700, 500); // movementX says 999
  mouse.frame();
  assert.equal(mouse.turned(), 0);
  mouse.send('lostpointercapture', 700, 500);
  mouse.send('pointermove', 100, 100);
  mouse.frame();
  assert.equal(mouse.turned(), 0, 'and after a lost capture it has ended');
});

test('a second button pressed during a drag changes nothing, and the drag ends with the button it began with', () => {
  const mouse = withMouse('outside');
  const { cameras } = mouse;
  mouse.send('pointerdown', 300, 600);
  mouse.send('pointermove', 310, 600, 3);
  mouse.frame();
  const turned = mouse.turned();
  assert.ok(turned !== 0);
  mouse.send('pointermove', 310, 600, 2); // the left one is up
  mouse.frames(60, 1000);
  const before = cameras.camera.matrixWorld.clone();
  mouse.send('pointermove', 500, 600, 2);
  mouse.frames(60, 1000);
  assert.ok(cameras.camera.matrixWorld.equals(before));
});

test('the hand on the canvas is open, and closed while it holds the view', () => {
  const mouse = withMouse();
  assert.equal(mouse.canvas.style.cursor, 'grab');
  mouse.send('pointerdown', 300, 600);
  assert.equal(mouse.canvas.style.cursor, 'grabbing');
  mouse.send('pointerup', 300, 600, 0);
  assert.equal(mouse.canvas.style.cursor, 'grab');
});

// Up there the picture is a map, and its upper half went against the pointer.
test('from high over the train the map goes with the pointer wherever it is taken hold of', () => {
  for (const y of [100, 300, 600, 800]) {
    const mouse = withMouse('outside');
    const { cameras } = mouse;
    cameras.zoom(1000);
    mouse.frames(2, 1000);
    const { camera } = cameras;
    const held = new Vector3(0, 1 - (2 * y) / 900, 0.5).unproject(camera).sub(camera.position);
    const ground = camera.position.clone().addScaledVector(held, -camera.position.y / held.y);
    const xOf = () => (ground.clone().project(camera).x + 1) * 720;
    const from = xOf();
    mouse.send('pointerdown', 720, y);
    for (let i = 1; i <= 10; i++) (mouse.send('pointermove', 720 + 4 * i, y), mouse.frame());
    for (let i = 0; i < 30; i++) mouse.frame();
    const moved = xOf() - from;
    assert.ok(moved > 20 && moved < 90, `held at ${y}: the map moved ${moved.toFixed(0)} pixels for 40`);
  }
});
