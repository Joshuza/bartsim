// The two screens on the operator's console, showing the train's real state.
//
// The D car model (assets/train/fotf_d_car.glb, built by blender/fotf_d_cab.py) has two
// blank screen meshes in its cab, cab_display_main and cab_display_side, each a flat quad
// whose texture coordinates run 0..1 across it. Each gets a canvas as its texture, so no
// geometry is made here. As on the real Fleet of the Future cab (cabScreens.js, with its
// sources), the main screen is the "VATC" speed screen and the side screen "OPERATING":
//
//   VATC:      requested acceleration in mph/s, the speed on the mph dial with the cab
//              speed command (run.speedCommandMph, when protection is on or the train
//              drives itself) and the speed the automatic operation runs to, the track's
//              limit, the distance to the stop, and status tiles (berthed, doors, health)
//   OPERATING: the cars by number and their open doors, brake, zero speed and door
//              tiles, destination, previous and next stop, the speed limit
//   (always in mph and feet, as on the real train, whatever units the player chose)
//
// Reads the run (sim/src/run.js) and the track every frame; writes nothing back. A screen
// is only redrawn when what it shows has changed.
import * as THREE from 'three';
import { createCabControls } from './cabControls.js';
import { AUDIO, CAR, HANDLE_NOTCHES, MPH, TRAIN } from './config.js';
import { CANVAS, drawOperating, drawVatc } from './cabScreens.js';
import { carSide, platformSideAt } from './doors.js';
import { dwellLeftS } from './operation.js';
import { flattenFotfDisplayMount } from './fotfDisplayMount.js';

const FOOT = 0.3048; // metres

/** The screens' clock, as theirs: 12-05-2026 and 2:47 PM. */
function clockOf(now) {
  const pad = (n) => String(n).padStart(2, '0');
  const hours = now.getHours() % 12 || 12;
  return {
    date: `${pad(now.getMonth() + 1)}-${pad(now.getDate())}-${now.getFullYear()}`,
    time: `${hours}:${pad(now.getMinutes())} ${now.getHours() < 12 ? 'AM' : 'PM'}`,
  };
}

/** One decimal place, as the screen's speed readouts show it. */
const tenths = (x) => Math.round(x * 10) / 10;

/**
 * The VATC Health tile: NORMAL, or the protection that has acted, worst first.
 * ASSUMPTION: the fault words; the photos only ever show NORMAL.
 */
function healthOf(run) {
  if (run.train.emergency) return { text: 'EMERG BRAKE', lit: 'fault' };
  if (run.train.penalty) return { text: 'PENALTY', lit: 'fault' };
  if (run.overspeed) return { text: 'OVERSPEED', lit: 'warn' };
  return { text: 'NORMAL', lit: 'off' };
}

/**
 * What the two screens show, as plain values. Pure, so node can test it.
 * @param {object} run from createRun
 * @param {object} track from createTrack
 * @param {Date} [now] for the screens' clock
 * @param {(number|null)[]} [cars] each car's number, lead car first
 */
export function displayState(run, track, now = new Date(), cars = []) {
  const { train } = run;
  const last = track.stations.length - 1;
  const station = track.stations[Math.min(run.target, last)];
  const previous = track.stations[Math.max(0, run.target - 1)]; // the stop the train stands at, until it leaves
  const toStop = track.stopPoint(station) - train.s;
  const auto = run.mode === 'auto';
  // In automatic the acceleration bar shows the effort the automatic operation asks for.
  const demand = Math.max(-1, Math.min(1, auto && train.autoDemand != null ? train.autoDemand : train.handle / HANDLE_NOTCHES));
  const finished = run.phase === 'finished';
  const berthed = run.phase === 'dwell' || run.phase === 'doors_closing' || (finished && run.doors !== 'closed');
  const doorSide = run.doors && run.doors !== 'closed' ? carSide(platformSideAt(previous, train.s), false) : null;
  const service = run.service ?? AUDIO.service;
  return {
    clock: clockOf(now),
    speedMph: Math.round(train.v / MPH),
    actualMph: tenths(train.v / MPH),
    // the cab speed command, shown when protection is on or the train drives itself
    commandMph: run.limits || auto || run.endInForce ? run.speedCommandMph : null,
    // the speed the automatic operation is running to, a little under the command (ato.js)
    operMph: auto && run.ato ? tenths(run.ato.target / MPH) : null,
    limitMph: Math.round(track.limitAt(train.s) / MPH),
    requested: Math.round(demand * 20) / 20,
    // the same in mph/s: full power gives the starting rate, full brake the service rate (config.js)
    requestedMphps: tenths(demand * (demand >= 0 ? TRAIN.accelMax : TRAIN.brakeService) / MPH),
    mode: auto ? 'Automatic' : 'Manual',
    zeroSpeed: train.v < 0.05,
    frictionBrake: (train.brakeFriction ?? 0) > 0.02,
    electricBrake: (train.brakeElectric ?? 0) > 0.02,
    emergency: Boolean(train.emergency),
    alarm: Boolean(train.emergency || train.penalty || run.overspeed),
    health: healthOf(run),
    trainLength: CAR.count,
    // in feet to a tenth, as "Distance to Stop 700.0 ft" on the 2019 photo; negative once past
    stopFt: finished ? null : tenths(toStop / FOOT),
    berthed,
    // released to leave once the dwell is up (the lamp lit for "Train Station Release")
    stationRelease: berthed && !finished && !(run.phase === 'dwell' && dwellLeftS(run) > 0),
    // the automatic operation is braking for the station stop
    serviceStop: auto && run.ato?.state === 'Station stop',
    doors: run.doors ?? 'closed',
    doorSide,
    destination: service.destination,
    previousName: previous.name,
    nextName: finished ? 'Last stop' : station.name,
    cars: Array.from({ length: CAR.count }, (_, i) => cars[i] ?? null),
  };
}

function screenOn(root, name) {
  let mesh = null;
  root.getObjectByName(name)?.traverse((o) => (mesh ??= o.isMesh ? o : null));
  if (!mesh) {
    console.error(`The cab screen ${name} is not in the car model; it stays blank.`);
    return null;
  }
  const canvas = document.createElement('canvas');
  canvas.width = CANVAS.width;
  canvas.height = CANVAS.height;
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false; // glTF texture coordinates start at the top left
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  mesh.material = new THREE.MeshBasicMaterial({ map: texture, toneMapped: false });
  return { ctx: canvas.getContext('2d'), texture, drawn: '', steady: '', at: -Infinity };
}

// What each screen shows, so a change on one does not redraw the other.
const VATC_KEYS = ['clock', 'actualMph', 'commandMph', 'operMph', 'limitMph', 'requestedMphps', 'mode', 'zeroSpeed', 'alarm',
  'health', 'trainLength', 'stopFt', 'berthed', 'stationRelease', 'serviceStop', 'doors', 'doorSide'];
// The numbers that change all the time the train moves. Kept to tenths, as the screen writes them, they would redraw
// the screen and send it to the graphics card on nearly every frame: they are redrawn at most every
// MOVING_MS, which a reader cannot tell from every frame. Anything else on the screen shows on the next frame.
const MOVING_KEYS = ['actualMph', 'stopFt', 'operMph'];
const MOVING_MS = 100;
const OPERATING_KEYS = ['clock', 'mode', 'limitMph', 'zeroSpeed', 'frictionBrake', 'electricBrake', 'emergency', 'doors',
  'doorSide', 'destination', 'previousName', 'nextName', 'cars'];

/**
 * @param {THREE.Object3D} cabInterior the car model's cab_interior node
 * @param {object} track from createTrack
 * @param {(number|null)[]} [cars] each car's number, lead car first (car.js fills it in)
 */
export function createCabDisplays(cabInterior, track, cars = []) {
  flattenFotfDisplayMount(cabInterior);
  const screens = [
    { screen: screenOn(cabInterior, 'cab_display_main'), draw: drawVatc, keys: VATC_KEYS },
    { screen: screenOn(cabInterior, 'cab_display_side'), draw: drawOperating, keys: OPERATING_KEYS },
  ].filter((s) => s.screen);
  const controls = createCabControls(cabInterior);
  // Drawn before the screens' font has loaded, a screen would keep the fallback until it next changes.
  document.fonts?.ready.then(() => screens.forEach(({ screen }) => (screen.drawn = screen.steady = '')));

  return {
    /** Redraw whatever has changed since the last frame, the moving numbers at most every MOVING_MS, and move the desk's controls. */
    update(run, nowMs = performance.now()) {
      controls.update(run);
      const now = new Date();
      if (run.timeOfDayS != null) now.setHours(0, 0, run.timeOfDayS, 0); // the sim's time of day, as on the HUD
      const state = displayState(run, track, now, cars);
      for (const { screen, draw, keys } of screens) {
        const key = JSON.stringify(keys.map((k) => state[k]));
        if (key === screen.drawn) continue;
        const steady = JSON.stringify(keys.filter((k) => !MOVING_KEYS.includes(k)).map((k) => state[k]));
        if (steady === screen.steady && nowMs - screen.at < MOVING_MS) continue;
        Object.assign(screen, { drawn: key, steady, at: nowMs });
        draw(screen.ctx, state);
        screen.texture.needsUpdate = true;
      }
    },
  };
}
