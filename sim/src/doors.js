// The passenger doors and the saloon (the interior) of one car copy.
//
// The car models (assets/train/fotf_d_car.glb and fotf_e_car.glb, built in Blender by
// blender/fotf_doors.py and fotf_saloon.py) carry four door animations, door_open_left,
// door_close_left, door_open_right and door_close_right (3 s each, and the opening is played in
// STOP.leavesOpenS; left and right are the car's own sides), and one mesh named "saloon" with the whole interior. This module plays
// the animations with a three.js AnimationMixer and shows the saloon only when the camera is
// near enough to see into the car. The small red door lamps (door_lamps_<side> outside,
// door_indicators_<side> inside, material fotf_door_lamp_<side>, exported unlit) light while
// that side's doors are not shut, and with them the red light they throw on the car's side
// (door_halo_<side>). Used by car.js for the player's train and otherTrains.js
// for the southbound trains. platformSideAt, the side a station's platform is on for a train at s,
// is also read by cabDisplays.js, ui/driverControls.js and audio/cues.js. No geometry is made here.
import * as THREE from 'three';
import { STOP } from './config.js';

// The saloon is drawn only within this distance of the camera (measured to the car's front
// end), by the effects level of Render quality (renderQuality.js). Further off, the lit inside of
// the body shell (part of the car's outside) is all a window shows. On High it reaches 300 m, so a
// train pulling into a station is lit along its length instead of car by car: at 16th St,
// against 60 m, that drew 563,000 more triangles and took 0.14 to 0.25 ms more of a 10.6 ms frame.
// The lower levels keep 60 m for slower machines.
const SALOON_SHOW_M = { best: 450, high: 300, balanced: 60, performance: 60, phone: 40 };
let saloonShowM = SALOON_SHOW_M.balanced;
// The number plates inside (carNumbers.js addNumberPlates) only this near, to the car's front end: a plate is at most 21 m
// behind it, so all within about 40 m show. Further off nobody reads them, and on High a passing train drew one more each car.
const PLATES_SHOW_M = 60;
const where = new THREE.Vector3();
const LAMP_RED = 0xff2414;
const LAMP_AMBER = 0xffa51e; // the legacy cars' one lamp a side, lit while a door is open
// Just over 1, so the picture's glow (grade.js) and a tunnel's light (placeLight.js) still take them for lamps.
// At 5 the tone mapping and the film grade turned the indicators' red dots pink to white (238,181,164 on
// screen); commons_63270219 shows them deep red. 1.3 gives about 241,61,36.
const LAMP_GLOW = 1.3;

/**
 * How far off saloons are drawn, for every car: call with the effects level whenever it changes.
 * @param {'best' | 'high' | 'balanced' | 'performance'} level renderQuality.js effects
 */
export function setSaloonReach(level) {
  saloonShowM = SALOON_SHOW_M[level] ?? SALOON_SHOW_M.balanced;
}

// The lit copy of each lamp material. Lamps light by swapping their meshes' material, so every
// car (and every train) shares one lit copy; it is made with the car, not when doors first open.
const litLamps = new WeakMap();
function litLamp(unlit) {
  if (!litLamps.has(unlit)) {
    const lit = unlit.clone();
    lit.defines = { ...unlit.defines }; // clone() drops them, and with them how the car is lit (placeLight.js)
    lit.emissive.set(unlit.name.startsWith('legacy_door_lamp') ? LAMP_AMBER : LAMP_RED);
    lit.emissiveIntensity = LAMP_GLOW;
    litLamps.set(unlit, lit);
  }
  return litLamps.get(unlit);
}

/**
 * The small red lamps on the grab rails beside a legacy car's doorways flash three times as the doors close, first half a
 * second before the leaves move. @param {number} s seconds since the chime started
 * @param {{closeLeadS: number}} [times] the train's door times
 */
export const flashLit = (s, times = STOP) => {
  const since = s - (times.closeLeadS - FLASH.everyS);
  return since >= 0 && since < FLASH.times * FLASH.everyS && since % FLASH.everyS < FLASH.litS;
};
const FLASH = { times: 3, everyS: 0.5, litS: 0.14 };

/** Those lamps on one side of one car copy; a car without them has none to light. */
function flashLamps(car, side) {
  const lamp = car.getObjectByName(`door_flash_${side}`);
  if (!lamp?.isMesh) return () => {};
  const unlit = lamp.material;
  const lit = litLamp(unlit);
  return (on) => (lamp.material = on ? lit : unlit);
}

/** Light or put out the door lamps on one side of one car copy. */
function doorLamps(car, side) {
  const meshes = [];
  for (const name of [`door_lamps_${side}`, `door_indicators_${side}`]) {
    car.getObjectByName(name)?.traverse((o) => /^(fotf|legacy)_door_lamp/.test(o.material?.name ?? '') && meshes.push(o));
  }
  if (!meshes.length) return () => {};
  const unlit = meshes[0].material;
  const lit = litLamp(unlit);
  const halo = car.getObjectByName(`door_halo_${side}`);
  return (on) => {
    for (const mesh of meshes) mesh.material = on ? lit : unlit;
    if (halo) halo.visible = on;
  };
}

/**
 * Whether the player's door leaves should be open. operation.js sets run.doors ('closed' |
 * 'opening' | 'open' | 'closing'); 'closing' starts with the announcement while the train
 * still dwells, and the leaves only move once the chime starts the doors_closing phase. The
 * leaves meet STOP.doorsShutS (3.2 s) after the chime, whatever the length of the close clip.
 * While the run is still 'running' the train has only just stopped, and doors asked for wait
 * (run.js stepRun). They are also open at the last stop, where the run is 'finished' and has no
 * dwell. A run without run.doors opens through the dwell.
 */
export function doorsWanted(run) {
  return (run.doors === 'opening' && run.phase !== 'running') || run.doors === 'open' || (run.phase === 'dwell' && run.doors !== 'closed');
}

/**
 * The side of the train a station's platform is on, for a train whose front is at s. A reversal station
 * (track.js chainCenterlines) is listed once, as met going into the stub, so once the train has turned round
 * past fold_s the same platform is on its other side. At SFO every train boards at the one island north of the
 * middle track (BART, https://bart.gov/node/38721): on the left going
 * in and on the right going out.
 * @param {{platform_side?: string, reverse?: {fold_s: number}} | undefined} station
 * @param {number} s
 */
export function platformSideAt(station, s) {
  const side = station?.platform_side;
  const turned = station?.reverse && s > station.reverse.fold_s;
  const other = { left: 'right', right: 'left' }[side]; // 'both' and a missing side stay as they are
  return turned && other ? other : side;
}

/**
 * The side of the car (its own left or right) that faces a platform on the train's left or
 * right, for a car that faces forward (turned false) or backward (the last car of a train).
 * @param {'left' | 'right' | 'both' | undefined} platformSide centerline.json platform_side
 * @param {boolean} turned
 */
export function carSide(platformSide, turned) {
  if (platformSide === 'both') return 'both';
  const right = platformSide === 'right';
  return right !== turned ? 'right' : 'left';
}

/**
 * The part of a door clip where the leaves move: from the last key still at the start pose to the first key at the
 * end pose. The Blender clips hold still before and after (fotf_d_car.glb opens from 0.33 to 2.75 s of 3 s and
 * closes from 0.25 to 2.29 s), so playing the whole clip in the measured time moved the leaves too fast and out of
 * step with their sounds.
 * @param {THREE.AnimationClip} clip
 * @returns {{startS: number, endS: number}}
 */
export function leafMotion(clip) {
  let [startS, endS] = [clip.duration, 0];
  for (const { times, values } of clip.tracks) {
    const size = values.length / times.length;
    const sameAs = (k, j) => values.slice(k * size, k * size + size).every((v, i) => Math.abs(v - values[j * size + i]) < 1e-6);
    const last = times.length - 1;
    let first = 0;
    while (first < last && sameAs(first + 1, 0)) first++;
    let end = last;
    while (end > first && sameAs(end - 1, last)) end--;
    if (end > first) [startS, endS] = [Math.min(startS, times[first]), Math.max(endS, times[end])];
  }
  return endS > startS ? { startS, endS } : { startS: 0, endS: clip.duration };
}

/**
 * Tells, step by step, which side the platform is on and whether the train has just turned round at it (SFO): the doors open there
 * are then the other side's in every car's own frame, and must stand open at once, not shut and open again.
 * @param {{stations: object[]}} track
 * @returns {(run: {target: number, train: {s: number}}) => {platform: string | undefined, turned: boolean}}
 */
export function platformSides(track) {
  let last = null;
  return (run) => {
    const at = Math.max(0, run.target - 1);
    const platform = platformSideAt(track.stations[at], run.train.s);
    const turned = last !== null && last.at === at && last.platform !== platform;
    last = { at, platform };
    return { platform, turned };
  };
}

/**
 * @param {THREE.Object3D} car one car copy (holds the door leaves and the saloon)
 * @param {THREE.AnimationClip[]} clips the car model's animations
 * @param {typeof STOP} [times] the train's own door times (trains.js doors), or the player's
 */
export function createCarDoors(car, clips, times = STOP) {
  const saloon = car.getObjectByName('saloon');
  const plates = saloon?.getObjectByName('inside_number_panels');
  let mixer = null; // made on first use: most car copies never stand at a platform in view
  // Each side: the clip now shown, 'open' or 'close', or null with the doors shut at rest; its
  // action in the mixer; and the seconds of it still to play.
  const side = (name) => ({ name, lamps: doorLamps(car, name), flash: flashLamps(car, name), shown: null, action: null, remainingS: 0, lampS: 0 });
  const sides = [side('left'), side('right')];
  // The lamps are lit from the moment a side's doors start to open until the leaves meet, so the operator can see
  // a door is still open; lampS counts down the closing. With the leaves shut and still, carBatch.js draws
  // the car from one merged copy.
  const isAtRest = ({ shown, remainingS }) => shown === null || (shown === 'close' && remainingS <= 0);
  const markRest = () => (car.userData.doorsAtRest = isAtRest(sides[0]) && isAtRest(sides[1]));
  markRest();
  for (const { lamps } of sides) lamps(false);

  function show(one, what, instant) {
    one.shown = what;
    one.lampS = what === 'close' && !instant ? times.doorsShutS : 0;
    one.lamps(what === 'open' || one.lampS > 0);
    one.flash(false);
    one.action?.stop(); // puts its leaves back at rest
    one.action = null;
    one.remainingS = 0;
    const clip = what && clips.find((c) => c.name === `door_${what}_${one.name}`);
    if (!clip) return;
    mixer ??= new THREE.AnimationMixer(car);
    one.action = mixer.clipAction(clip);
    one.action.setLoop(THREE.LoopOnce, 1);
    one.action.clampWhenFinished = true;
    one.action.reset().play();
    if (instant) one.action.time = clip.duration;
    else {
      // The leaves move in the measured time: opening STOP.leavesOpenS after the lamps' lead, closing from the chime
      // (or STOP.closeLeadS after it) until they meet STOP.doorsShutS after it (trains.js). The clip's still ends are skipped or run through at once.
      const { startS, endS } = leafMotion(clip);
      const movingS = what === 'open' ? times.leavesOpenS : times.doorsShutS - times.closeLeadS;
      const leadS = what === 'open' ? times.lampLeadS : times.closeLeadS;
      one.action.timeScale = (endS - startS) / movingS;
      one.action.time = startS;
      if (leadS) one.action.startAt(mixer.time + leadS);
      one.remainingS = leadS + (clip.duration - startS) / one.action.timeScale;
    }
    mixer.update(0);
  }

  return {
    /**
     * Ask for the doors on a side to be open or shut; a side not asked for goes straight to rest.
     * Nothing happens if they already are.
     * @param {boolean} open
     * @param {'left' | 'right' | 'both'} which the car's own side
     * @param {boolean} [instant] jump to the end (a car that has just come into use)
     */
    set(open, which, instant = false) {
      for (const one of sides) {
        const asked = which === 'both' || which === one.name;
        // Doors that are shut already, or shutting on a side not asked for, only need to be at rest.
        const wanted = !asked ? null : open ? 'open' : one.shown === null ? null : 'close';
        // A car that comes back into view part way through a door clip (instant) jumps to its end, lamps and all.
        if (wanted !== one.shown || (instant && (one.remainingS > 0 || one.lampS > 0))) show(one, wanted, instant);
      }
      markRest();
    },

    /**
     * Move the doors on by dt seconds of the run's clock, and show the saloon only near the camera.
     * @param {number} dt
     * @param {THREE.Vector3} cameraPosition
     */
    update(dt, cameraPosition) {
      for (const one of sides) {
        if (one.lampS <= 0) continue;
        one.lampS -= dt;
        one.flash(one.lampS > 0 && flashLit(times.doorsShutS - one.lampS, times));
        if (one.lampS <= 0) one.lamps(false);
      }
      const leftS = Math.max(sides[0].remainingS, sides[1].remainingS);
      if (leftS > 0) {
        mixer.update(Math.min(dt, leftS));
        for (const one of sides) one.remainingS -= dt;
        markRest();
      }
      if (!saloon) return;
      const away = where.setFromMatrixPosition(car.matrixWorld).distanceTo(cameraPosition);
      saloon.visible = away < saloonShowM;
      if (plates) plates.visible = away < PLATES_SHOW_M;
    },
  };
}
