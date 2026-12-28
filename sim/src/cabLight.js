// How brightly the cab's baked light shows. The cab interior (assets/train/fotf_d_car.glb,
// built by blender/fotf_d_cab.py) carries its baked light as the emission of its
// fotf_cab_*_baked materials, at the level of a lit cab. Underground nothing else reaches it
// (a station's light is baked into the station), so the cab glowed near-white in the dark
// tunnels. This scales that emission by where the front of the train is: dim in a tunnel,
// lit only by the cab's own lamp and the screens (the screens are not scaled); brighter
// beside a platform, whose lights shine in through the windshield; between the two in the
// open air, where the sky also lights the cab. It eases over about two seconds, so running
// into a station does not pop.
//
// The sky's light on the cab eases the same way. Every model takes the sky as image-based
// light, which falls to nothing over the first 25 m inside a portal (placeLight.js). That is under
// a second at speed, so the white cab went tan in one frame as the warm lamp was left alone. The
// cab's own materials carry the sky themselves, at a strength that follows the daylight at the
// camera over EASE_S. Light levels only: no geometry is made here.
import { CAR, DAYLIGHT, LOOK } from './config.js';
import { lightAs } from './placeLight.js';
import { inClosedHall } from './sfoHall.js';
import { platformEnd } from './track.js';

const EASE_S = 0.7; // time constant of the change between places: 95% of the way in about two seconds
const PLATFORM_AHEAD_M = 25; // the platform's light reaches the cab this far before its first car stop
// and this far past its end: ten cars fill a platform, so a full train's front stands at the very end of it or a little
// past (track.js stopPoint, STOP.toleranceM), where the cab went as dark as in the tunnel
const PLATFORM_PAST_M = 10;

/** Whether the front is under cover: in a tunnel, or in a closed hall that the line counts as open air. */
function underCover(track, s) {
  if (track.kindAt(s) === 'tunnel') return true;
  const [x, y, z] = track.at?.(s) ?? [];
  return inClosedHall({ x, y, z });
}

/** The level the cab's light should settle at with the train's front at s, the day outside being this light (dayTime.js). */
export function cabLightTarget(track, s, day = 1) {
  const { tunnel, platform, open, night, nightPlatform } = CAR.cabLight;
  const beside = track.stations.some((st) => s >= st.s_platform_start - PLATFORM_AHEAD_M && s <= platformEnd(st) + PLATFORM_PAST_M);
  if (underCover(track, s)) return beside ? platform * CAR.cabAtPlatform : tunnel;
  const dark = beside ? nightPlatform : night;
  return dark + ((beside ? platform : open) - dark) * day;
}

/** How far the cab's own lamp is on: the operator puts it out in the open after dark, to see out. What is left is the screens' glow. */
export const cabLampTarget = (track, s, day = 1) => (underCover(track, s) ? 1 : CAR.cabLight.nightLamp + (1 - CAR.cabLight.nightLamp) * day);

/** A value eased toward its target with time constant EASE_S, or set to it after a jump (dt Infinity). */
function easeToward(value, target, dt) {
  return value === null || dt === Infinity ? target : value + (target - value) * (1 - Math.exp(-dt / EASE_S));
}

/**
 * @param {import('three').Object3D} cabInterior the car model's cab_interior node
 * @param {object} track from createTrack
 * @param {import('three').Scene} scene whose environment (the sky) and its strength environment.js sets
 */
export function createCabLight(cabInterior, track, scene) {
  const baked = new Set();
  const lit = new Set(); // every cab material that takes image-based light
  cabInterior.traverse((o) => {
    for (const material of o.isMesh ? [o.material].flat() : []) {
      if (material.name?.endsWith('_baked')) baked.add(material);
      if (material.isMeshStandardMaterial) lit.add(material);
    }
  });
  for (const material of lit) {
    material.defines = { ...material.defines, BAKED_SUN: CAR.cabDaylight.sun.toFixed(2) }; // textures.js
    material.needsUpdate = true;
  }
  lightAs(lit, 'CAB_LIT');
  if (!baked.size) console.error('The cab has no _baked materials; its light is left as exported.');
  const lamp = scene?.getObjectByName?.('cab lamp');
  let lampOn = null;
  let level = null;
  let sky = null;
  let lastClock = null;

  return {
    /** Roughly how bright the cab is: its baked light and the sky's (cabGlass.js). */
    get brightness() {
      return (level ?? 0) + (sky ?? 0);
    },

    /**
     * @param {number} s the train's front
     * @param {number} clock the run's clock, seconds (a jump back means a new run: no easing)
     */
    update(s, clock) {
      const day = scene?.userData.dayLevel ?? 1;
      const target = cabLightTarget(track, s, day);
      const dt = lastClock === null || clock < lastClock ? Infinity : clock - lastClock;
      lastClock = clock;
      level = easeToward(level, target, dt);
      for (const material of baked) material.emissiveIntensity = level;
      lampOn = easeToward(lampOn, cabLampTarget(track, s, day), dt);
      if (lamp) lamp.intensity = LOOK.cabLightCd * lampOn;
      if (!scene?.environment) return; // the sky has not loaded, or this line has no open air
      sky = easeToward(sky, DAYLIGHT.skyLight * day * (scene.userData.daylight ?? 0) * CAR.cabDaylight.sky, dt);
      for (const material of lit) {
        // With an image of its own a material takes its own strength, not the scene's (three.js).
        material.envMap = scene.environment;
        material.envMapIntensity = sky;
        material.envMapRotation.copy(scene.environmentRotation);
      }
    },
  };
}
