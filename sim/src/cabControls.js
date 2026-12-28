// The controls on the operator's desk that move with the game, in every cab: the MANUAL CONTROL handle, the driving mode
// switch, the emergency stop, the two horns, and the buttons that work the doors where the cab has them.
//
// Each is a node of the car model of its own (blender/fotf_d_cab_parts.py Movers; the legacy cars': cab_handle in
// legacy_cab_console.py). Its y axis is out of the panel and its z axis toward the operator. How far it goes is in the
// node's extras: `press` metres, `road` the turn from AUTO to ROAD MAN in radians, `stop` and `run` metres along the slot.
// A cab without one of them just has none. What has no control on the real desk (the lights, the wipers), or a control that no
// photo or film names, moves nothing.
import { Quaternion, Vector3 } from 'three';
import { HANDLE_NOTCHES } from './config.js';

const EASE_S = 0.05; // time constant: a button is down, and the switch round, in about 0.15 s
const UP = new Vector3(0, 1, 0);
const TURN = new Quaternion();
const JUMP_S = 0.5; // a longer step than this is a new run or a move along the line: no easing

/** Where each control should be, 0 at rest to 1 pressed or turned. Pure, so node can test it. */
export const CONTROLS = {
  cab_mode: (run) => (run.mode === 'auto' ? 0 : 1), // AUTO, or ROAD MAN while the player drives
  cab_stop: (run) => (run.train.emergency ? 1 : 0),
  cab_air_horn: (run) => (run.airHornHeld ? 1 : 0),
  cab_electric_horn: (run) => (run.hornHeld ? 1 : 0),
  // The operator works the doors, but in automatic operation the train does.
  cab_door_open: (run) => (run.doors === 'opening' && run.operation === 'manual' ? 1 : 0),
  cab_door_close: (run) => (run.doors === 'closing' && run.operation !== 'auto' ? 1 : 0),
};

/**
 * How far the handle stands from NEUTRAL along its slot, metres, toward RUN above 0. It works the train only in the manual
 * modes, so while the train drives itself it stays at NEUTRAL.
 * @param {number} notch the handle's notch, -HANDLE_NOTCHES (full brake) to HANDLE_NOTCHES (full power)
 * @param {boolean} automatic
 * @param {{stop: number, run: number}} travel the slot's ends, metres from NEUTRAL
 */
export function handleOffset(notch, automatic, { stop, run }) {
  if (automatic) return 0;
  const share = Math.max(-1, Math.min(1, notch / HANDLE_NOTCHES));
  return share >= 0 ? share * run : -share * stop;
}

/**
 * @param {import('three').Object3D} cabInterior the car model's cab_interior node
 * @param {{stop: number, run: number}} [travel] the handle's, for a model that does not say
 */
export function createCabControls(cabInterior, travel) {
  const controls = Object.entries(CONTROLS).flatMap(([name, target]) => {
    const node = cabInterior.getObjectByName(name);
    if (!node) return [];
    const { press = 0, road = 0 } = node.userData;
    // `at` is where it is, 0 to 1, and null before the first frame, which puts it where it belongs at once
    return [{ node, target, press, road, at: null, rest: node.position.clone(), turned: node.quaternion.clone(), out: UP.clone().applyQuaternion(node.quaternion) }];
  });
  const handle = cabInterior.getObjectByName('cab_handle');
  const neutral = handle?.position.clone();
  const alongSlot = handle && new Vector3(0, 0, 1).applyQuaternion(handle.quaternion);
  const slot = handle && { stop: handle.userData.stop ?? travel?.stop ?? 0, run: handle.userData.run ?? travel?.run ?? 0 };
  let last = null;

  return {
    /** Once a frame. Moves nothing that is where it should be, and makes no new objects. */
    update(run) {
      if (handle) handle.position.copy(neutral).addScaledVector(alongSlot, handleOffset(run.train.lever ?? run.train.handle, run.mode === 'auto', slot));
      const now = run.waitedS + run.clock;
      const dt = last === null ? Infinity : now - last;
      last = now;
      const share = dt < 0 || dt > JUMP_S ? 1 : 1 - Math.exp(-dt / EASE_S);
      for (const c of controls) {
        const target = c.target(run);
        if (c.at === target) continue;
        c.at = c.at === null || Math.abs(target - c.at) < 0.004 ? target : c.at + (target - c.at) * share;
        if (c.press) c.node.position.copy(c.rest).addScaledVector(c.out, -c.press * c.at);
        if (c.road) c.node.quaternion.copy(c.turned).multiply(TURN.setFromAxisAngle(UP, c.road * c.at));
      }
    },
  };
}
