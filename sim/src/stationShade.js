/**
 * Keeps the sun out of a closed station in the open air. SFO Airport's hall has a solid roof and frosted panes,
 * whose soft daylight is baked into it, but stations cast nothing into the sun's shadow maps (sunShadows.js SUN_SHADOW.cast).
 * So the sun shone through the roof, and patches of light and shade from the terminals outside lay across its walls.
 * The hall's own surfaces take no sun by their place (placeLight.js ROOFED); this shape shades the trains and people in it.
 */
import * as THREE from 'three';
import { HALL_BOX, hallPoint } from './sfoHall.js';
import { castsUnseen } from './sunShadows.js';

/** The hall as one closed box that only the sun's shadow maps see. */
export function hallShade() {
  const [long, wide, high] = [HALL_BOX.s, HALL_BOX.l, HALL_BOX.up].map(([a, b]) => b - a);
  const mid = ([a, b]) => (a + b) / 2;
  // The maps draw the back of a face, which keeps a thin wall from shading its own front. Here the side toward the sun
  // has to count, or the rooms inside would lie in front of the shadow, so the box is turned inside out.
  const box = castsUnseen(new THREE.BoxGeometry(wide, high, long).scale(-1, 1, 1));
  box.name = 'hall shade';
  const ahead = hallPoint(1, 0).sub(hallPoint(0, 0));
  hallPoint(mid(HALL_BOX.s), mid(HALL_BOX.l), box.position);
  box.position.y += mid(HALL_BOX.up);
  box.rotation.y = Math.atan2(ahead.x, ahead.z);
  box.updateMatrixWorld();
  return box;
}
