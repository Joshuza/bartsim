// The operator's cab behind the windshield of a train passing on the other track.
//
// Every copy of a legacy cab car carries only a stand-in, "cab_from_outside": five plain boxes, 60 triangles. A new one has
// nothing there. Beside our own cab a passing one looked empty. The whole cab is in the car's file, some 12,000 triangles in a
// handful of draw calls, so both ends of every passing train carry that one instead. Nobody sits in it, as in every cab of the game.
// They have it from the moment the train is made: changed for the boxes 70 m off, it popped in before a long lens.
// The cabs share their shapes and materials with one another, and their light follows the driven cab's. No geometry is made here.
import { DoubleSide } from 'three';
import { CONTROLS } from './cabControls.js';

const STAND_IN = 'cab_from_outside';
// The driven cab takes 0.3 of the sky (config.js cabDaylight), so as not to glare round its operator. Looked at from outside,
// the pale console stands in the light of the windshield, so it takes more of it (trains.js cabSky).
// A headlight that shines on the train lights its cab less than its shell: through the glass, and mostly past what one sees.
// By eye: with all of it the cab was a white room beside our own headlight. After dark every windshield on the videos is black,
// in both fleets and at both ends of a train [youtube BxGibgZsWnY, 2:12 and 4:48 and the tail at 3:24; KV9L4FOlH_U, 0:48].
const HEADLIGHT_SHARE = 0.05;
// The exterior has its own wiper (car.js), and nobody reads the desk's small parts through the windshield.
const OWN_VIEW_ONLY = ['cab_wiper', 'cab_labels', 'cab_labels_keypad', 'cab_labels_controller', 'cab_labels_wall', 'cab_handle_label', ...Object.keys(CONTROLS)];

/**
 * The cab's own copy of a material, which takes its share of the headlights. One with baked light is drawn from both sides: the
 * cab was modelled for the seat, its console has no face toward the windshield, and from outside one looked through it.
 */
function seenFromOutside(material) {
  const copy = material.clone();
  if (material.name.endsWith('_baked')) copy.side = DoubleSide;
  copy.defines = { ...material.defines, BEHIND_WINDSHIELD: HEADLIGHT_SHARE.toFixed(3) }; // trainLights.js
  copy.onBeforeCompile = material.onBeforeCompile; // which a clone leaves out
  copy.customProgramCacheKey = material.customProgramCacheKey;
  return copy;
}

function standIn(car, on) {
  const part = car.getObjectByName(STAND_IN);
  if (part) part.visible = on;
}

/**
 * The cab of one kind of train, to put into its end cars.
 * @param {import('three').Object3D} interior the car model's cab_interior node
 * @param {{cabSetBackM: number, cabNarrower: number, cabBox: {depthM: number}, cabSky: number}} car trains.js: how far back
 *   the cab goes to stay inside the nose, how much narrower it is, and how much more of the sky it takes than the driven cab
 */
export function createPassingCab(interior, { cabSetBackM, cabNarrower, cabBox, cabSky }) {
  const cab = interior.clone();
  cab.name = 'passing_cab';
  // Its back wall stays where it is and its sides come in. Further back or out, the lit end wall of the saloon or the glowing inside
  // of the shell stood before the cab's own walls, and shone white behind the windshield at night.
  cab.scale.set(1 - cabNarrower, 1, 1 - cabSetBackM / cabBox.depthM);
  cab.position.z -= cabSetBackM;
  cab.updateMatrix();
  const copies = new Map(); // the driven cab's materials: this cab's own
  cab.traverse((o) => {
    o.castShadow = false;
    if (o.isMesh && o.material.isMeshStandardMaterial) {
      if (!copies.has(o.material)) copies.set(o.material, seenFromOutside(o.material));
      o.material = copies.get(o.material);
    }
    if (OWN_VIEW_ONLY.includes(o.name)) o.visible = false;
  });
  let shownIn = null;
  /** The light of the cab it is copied from (cabLight.js, legacyCab.js), with more of the sky. */
  function takeLight() {
    for (const [from, to] of copies) {
      to.emissiveIntensity = from.emissiveIntensity;
      to.lightMapIntensity = from.lightMapIntensity;
      to.envMap = from.envMap;
      to.envMapIntensity = from.envMapIntensity * cabSky;
      to.envMapRotation.copy(from.envMapRotation);
    }
  }
  return {
    cab,
    takeLight,
    /** Give a car a cab of its own, for good. @param {import('three').Object3D} car */
    fit(car) {
      standIn(car, false);
      const own = cab.clone();
      car.add(own);
    },
    /** Show the one cab in this car, or with null in none: the player's own front, which changes with the view. @param {import('three').Object3D | null} car */
    showIn(car) {
      if (car) takeLight();
      if (car === shownIn) return;
      if (shownIn) standIn(shownIn, true);
      cab.removeFromParent();
      if (car) {
        standIn(car, false);
        car.add(cab);
      }
      shownIn = car;
    },
  };
}
