// The player's hand on the view: what a drag of the mouse or a finger, the arrow keys and the gamepad's stick do to it.
// The view follows the pointer so closely that nobody sees it lag, which takes the steps out of it, and glides on a little
// when let go. While the hand is on the view, and for a moment after, the game leaves the view alone.
//
// As three.js OrbitControls does, it goes by where the pointer is and holds on to it outside the window. It does not use
// movementX, which counts in other units from browser to browser at a display scale other than 1
// (https://github.com/w3c/pointerlock/issues/42).

// The way left to go shrinks by the same share in the same time at any frame rate
// (https://lisyarus.github.io/blog/posts/exponential-smoothing.html): to 37 percent in this many seconds.
const FOLLOW_S = 0.03; // under two frames. OrbitControls' damping takes 0.33 s at 60 frames a second, which trails the pointer
const GLIDE_S = 0.13; // let go, a drag at 400 pixels a second goes on for about 40
const REST_PX = 0.05; // the rest goes in one step
const HOLDS_S = 2; // the view is still the player's this long after it last moved
const MOVING_S = 0.2; // and still moving
const BUTTONS = { 0: 1, 2: 2 }; // the left and the right button: event.button -> event.buttons
const NOWHERE = () => ({ y: 0 });

/**
 * @param {HTMLCanvasElement} canvas
 * @param {{calm: () => boolean, turn: (dx: number, dy: number, held: {y: number}, pans: boolean) => void}} view
 *   calm: less motion is asked for, so there is no easing; turn: move the view by so many pixels.
 *   held is one object for each drag, with how far under the middle of the picture it began; pans: with the right button
 */
export function createHand(canvas, { calm, turn }) {
  const left = [0, 0]; // pixels still to go
  const speed = [0, 0]; // pixels a second in the last frame
  let grip = null; // the pointer that has hold of the view: {id, button, x, y}
  let held = NOWHERE();
  let pans = false;
  let restedS = Infinity; // since the view last moved

  function stop() {
    left.fill(0);
    speed.fill(0);
  }

  function letGo() {
    if (!grip) return;
    grip = null;
    canvas.style.cursor = 'grab';
    // It goes on at the speed it has: while it keeps up with the pointer, what is left is the speed times FOLLOW_S.
    if (!calm()) for (const i of [0, 1]) left[i] += speed[i] * (GLIDE_S - FOLLOW_S);
  }

  canvas.style.cursor = 'grab';
  canvas.style.touchAction = 'none';
  canvas.style.userSelect = 'none';
  canvas.addEventListener('contextmenu', (event) => event.preventDefault()); // the right button drags too
  canvas.addEventListener('pointerdown', (event) => {
    const button = event.pointerType === 'touch' ? 1 : BUTTONS[event.button];
    if (grip || !button) return;
    canvas.setPointerCapture?.(event.pointerId);
    canvas.style.cursor = 'grabbing';
    grip = { id: event.pointerId, button, x: event.clientX, y: event.clientY };
    held = { y: event.clientY - canvas.clientHeight / 2 };
    pans = button === 2;
    stop(); // a press stops a glide
  });
  canvas.addEventListener('pointermove', (event) => {
    if (grip?.id !== event.pointerId || event.pointerType === 'touch') return; // ui/touch.js reads a finger, which may be tapping
    if (!(event.buttons & grip.button)) return letGo();
    left[0] += event.clientX - grip.x;
    left[1] += event.clientY - grip.y;
    grip.x = event.clientX;
    grip.y = event.clientY;
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) canvas.addEventListener(type, (event) => event.pointerId === grip?.id && letGo());

  return {
    /** The player is moving the view, or has only just stopped. */
    get holds() {
      return grip !== null || restedS < HOLDS_S;
    },
    /** The player is moving the view right now. */
    get moves() {
      return grip !== null || restedS < MOVING_S;
    },
    /** Turn as a drag of this many pixels would: a finger, the arrow keys, the stick. */
    push(dx, dy) {
      if (!grip) {
        held = NOWHERE();
        pans = false;
      }
      left[0] += dx;
      left[1] += dy;
    },
    /** The player has moved the view in another way, with the wheel. */
    used: () => (restedS = 0),
    /** Leave the rest of the way. */
    stop,
    /** Once a frame, dt seconds after the last one. */
    step(dt) {
      restedS += dt;
      if (!left[0] && !left[1]) return void speed.fill(0);
      restedS = 0;
      const share = calm() || Math.hypot(...left) < REST_PX ? 1 : 1 - Math.exp(-dt / (grip ? FOLLOW_S : GLIDE_S));
      const [dx, dy] = left.map((px) => px * share);
      left[0] -= dx;
      left[1] -= dy;
      if (dt > 0) [speed[0], speed[1]] = [dx / dt, dy / dt];
      turn(dx, dy, held, pans);
    },
  };
}
