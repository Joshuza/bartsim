// The train, placed on the track: the Fleet of the Future, or the legacy one (trains.js). The lead car is a D car
// (assets/train/fotf_d_car.glb): cab view shows its cab_interior around the operator's
// eye and the saloon through the cab door's window, the outside view shows the whole car. Behind it come E cars
// (assets/train/fotf_e_car.glb, no cab), and the train ends in a second D car
// turned round, as real BART trains do. Every car opens its doors on the platform side
// while the train stands at a station, and shows its interior near the camera (doors.js).
// In the outside view every car stands with both trucks on the rails and its couplers meeting
// the next car's (consist.js), measured from the models' truck and coupler nodes.
// Placement only: no geometry is made here.
import * as THREE from 'three';
import { batchCar, saloonSteelLight } from './carBatch.js';
import { createCabDisplays } from './cabDisplays.js';
import { createCabGlass } from './cabGlass.js';
import { createCabRain, drawOverGlass } from './cabRain.js';
import { createCarRain } from './carRain.js';
import { createPassingCab } from './passingCab.js';
import { createCabLight } from './cabLight.js';
import { createSaloonGlass } from './saloonGlass.js';
import { addNumberPlates, numberCar } from './carNumbers.js';
import { CAR } from './config.js';
import { noseDirection, placeOnce, xEndAhead } from './consist.js';
import { carSide, createCarDoors, doorsWanted, platformSides } from './doors.js';
import { nextFrame } from './nextFrame.js';
import { loadGltf } from './scene.js';
import { trainShadows } from './sunShadows.js';
import { isCCar, joinedCab, numbersOf, setLeads, TRAINS } from './trains.js';
import { createTrainSigns, tailMarker } from './trainSigns.js';
import { glare } from './trainLights.js';
import { fitWipers } from './wiperModel.js';

const SEEN_FROM_CAB = /^(saloon|windows_|door_(left|right)_\d|door_leaves_shut$|end_door_rear$)/; // the lead car's parts drawn in the cab view; batched apart so the rest can hide
const aim = new THREE.Vector3();
const point = [0, 0, 0];

/** Put a car-frame object on the track: origin on the centreline at sNose, +Z along the track (consist.js noseDirection). */
export function placeOnTrack(object, track, sNose, span) {
  object.position.fromArray(track.at(sNose, point));
  object.lookAt(aim.fromArray(noseDirection(track, sNose, span)).add(object.position));
}

/**
 * A car model's truck centres and coupler faces along its own Z, for consist.js, and the inner
 * ends of its couplers, where each swivels. Read from the model's truck_front, truck_rear,
 * coupler_front and coupler_rear nodes, with the model standing at its own origin.
 * @param {THREE.Object3D} root the object that will be placed on the track
 */
export function measureCar(root) {
  root.updateMatrixWorld(true);
  const toRoot = root.matrixWorld.clone().invert();
  const bounds = (name) => {
    const node = root.getObjectByName(name);
    if (!node) throw new Error(`The car model has no ${name} node`);
    return new THREE.Box3().setFromObject(node).applyMatrix4(toRoot);
  };
  const [frontTruck, rearTruck, frontCoupler, rearCoupler] = ['truck_front', 'truck_rear', 'coupler_front', 'coupler_rear'].map(bounds);
  return {
    frontTruckZ: (frontTruck.min.z + frontTruck.max.z) / 2,
    rearTruckZ: (rearTruck.min.z + rearTruck.max.z) / 2,
    frontCouplerZ: frontCoupler.max.z,
    rearCouplerZ: rearCoupler.min.z,
    frontPivotZ: frontCoupler.min.z,
    rearPivotZ: rearCoupler.max.z,
  };
}

const Y_AXIS = new THREE.Vector3(0, 1, 0);
const MAX_SWING_SIN = 0.5; // 30 degrees: anything near this would be a placement bug, so it is capped

/** Swing a coupler about the upright through its inner end so its face moves shiftM along the car's +X. */
function swivel(node, shiftM, faceZ, pivotZ) {
  if (!node) return;
  const sin = THREE.MathUtils.clamp(shiftM / (faceZ - pivotZ), -MAX_SWING_SIN, MAX_SWING_SIN);
  const cos = Math.sqrt(1 - sin * sin);
  node.quaternion.setFromAxisAngle(Y_AXIS, Math.asin(sin));
  // Turned about its inner end from where the model has it; the web copies give the node an offset of its own.
  const [x, y, z] = (node.userData.rest ??= node.position.toArray());
  node.position.set(x * cos + (z - pivotZ) * sin, y, pivotZ - x * sin + (z - pivotZ) * cos);
}

const proxy = new THREE.Object3D();
const local = new THREE.Matrix4();
const parentInverse = new THREE.Matrix4();
/**
 * Put a car where consist.js placed it and swing its couplers to meet its neighbours'.
 * A car that hangs from a parent (the lead car on the camera rig) is posed relative to it.
 */
export function poseCar(object, placed, spec) {
  proxy.position.fromArray(placed.origin);
  proxy.lookAt(proxy.position.x + placed.forward[0], proxy.position.y + placed.forward[1], proxy.position.z + placed.forward[2]);
  proxy.updateMatrix();
  local.copy(proxy.matrix);
  if (object.parent && !object.parent.isScene) local.premultiply(parentInverse.copy(object.parent.matrixWorld).invert());
  local.decompose(object.position, object.quaternion, object.scale);
  const front = object.getObjectByName('coupler_front');
  swivel(front, placed.frontCouplerShiftM, spec.frontCouplerZ, spec.frontPivotZ);
  // The D car's coupler stands 0.2 m less ahead of its nose than the model's measure, which keeps the car's length for
  // now (blender/build_fotf_car.py FREE_COUPLER_SET_BACK): where it meets nothing it is drawn that much back.
  if (placed.frontFree && front?.userData.free_set_back_m) front.position.z -= front.userData.free_set_back_m;
  swivel(object.getObjectByName('coupler_rear'), placed.rearCouplerShiftM, spec.rearCouplerZ, spec.rearPivotZ);
}

function hide(root, names) {
  for (const name of names) {
    const node = root.getObjectByName(name);
    if (node) node.visible = false;
  }
}

const MID_WINDOW_M = 2.4; // over the rails, about the middle of the side windows
export const CAB_LAMPS = ['headlight_left', 'headlight_right', 'taillight_left', 'taillight_right', 'marker_bar'];
/** The lamps car i of the player's train does not show, 1 the first behind the lead car: the last car has its red ones lit, the cars between are dark. */
export const darkLamps = (i, count) => (i === count - 1 ? ['headlight_left', 'headlight_right'] : CAB_LAMPS);

/**
 * A list of a train's cars, front to back, after it has changed ends: the cars between stand where they stood, so they come in
 * the other order and face the other way. The end cars keep their places in the list: the cab the player drives is the model
 * at the front, and the two swap numbers instead.
 * @template {{turned: boolean}} T
 * @param {T[]} cars
 * @returns {T[]}
 */
export function changedEnds(cars) {
  const middle = cars.slice(1, -1).reverse();
  return [cars[0], ...middle.map((car) => ({ ...car, turned: !car.turned })), cars.at(-1)];
}

/** The end car whose people sit in `car` once the train has changed ends: the other one of the two. Any other car keeps its own. */
export function otherEnd(cars, count, car) {
  if (car === cars[0]) return cars[count - 1];
  return car === cars[count - 1] ? cars[0] : car;
}

/**
 * Ready the meshes all copies of a car are drawn through, before any copy is made. They join the scene after it was
 * prepared, and the first new train met from a legacy one built all their shaders in one frame of 2 s.
 */
async function readyBatches(batches, prepare) {
  for (const mesh of batches.flatMap(({ drawn }) => drawn)) await prepare(mesh);
}

/** The cars of a train that is only seen on the other track, ready to copy (createCar templatesOf). @param {object} model trains.js car */
async function loadTemplates(scene, model, service, stations, listed, prepare) {
  const [lead, middle] = await Promise.all([loadGltf(model.url), loadGltf(model.middleUrl)]);
  fitWipers(lead, model.wiper); // the real wiper in place of the model's bars
  model.kinds.forEach((kind, i) => addNumberPlates([lead, middle][i], kind)); // inside, under the end signs
  const exterior = lead.getObjectByName('exterior');
  const [cabCarSpec, middleSpec] = [measureCar(exterior), measureCar(middle)];
  const signs = createTrainSigns([exterior, middle], service, stations);
  await nextFrame();
  const cabCars = batchCar(scene, exterior, lead.animations);
  await nextFrame();
  const middleCars = batchCar(scene, middle, middle.animations);
  await readyBatches([cabCars, middleCars], prepare);
  return { copyCabCar: (own) => listed(cabCars.copy(own)), copyMiddleCar: (own) => listed(middleCars.copy(own)), cabClips: lead.animations, middleClips: middle.animations, cabCarSpec, middleSpec, signsFor: signs.forTrain, car: model, interior: lead.getObjectByName('cab_interior') };
}

/**
 * @param {THREE.Scene} scene
 * @param {THREE.Object3D} rig posed as the lead car every frame by cameras.js
 * @param {object} track from createTrack
 * @param {(loaded: number, total: number) => void} [onProgress] bytes of both car files, for the loading screen
 * @param {{line: string, destination: string, direction: string}} service what the train's own signs say (trainSigns.js)
 * @param {number} startS where the train's front stands as the trip begins
 */
export async function createCar(scene, rig, track, onProgress, service, startS) {
  // All files download at once; progress adds up their bytes.
  let leads = setLeads(track.stations, startS, service.direction);
  const isC = (i) => isCCar(CAR, i, CAR.count, leads);
  const hasC = Array.from({ length: CAR.count - 2 }, (_, i) => i + 1).some(isC); // a legacy C car among the middle ones
  const files = [CAR.url, CAR.middleUrl, ...(hasC ? [CAR.cUrl] : [])];
  const bytes = files.map(() => ({ loaded: 0, total: 0 }));
  const report = (i) => (event) => {
    bytes[i] = { loaded: event.loaded, total: event.total };
    onProgress?.(bytes.reduce((sum, b) => sum + b.loaded, 0), bytes.reduce((sum, b) => sum + b.total, 0));
  };
  const [lead, middle, cCar] = await Promise.all(files.map((url, i) => loadGltf(url, report(i))));
  const interior = lead.getObjectByName('cab_interior');
  const exterior = lead.getObjectByName('exterior');
  if (!interior || !exterior) throw new Error(`${CAR.url} has no cab_interior or exterior node`);
  // Measured before the lead car goes on the rig, while every model stands at its own origin.
  const leadSpec = measureCar(lead);
  const cabCarSpec = measureCar(exterior);
  const middleSpec = measureCar(middle);
  const cBody = cCar && (cCar.getObjectByName('exterior') ?? cCar); // its cab is not drawn in the middle of a train
  const cSpec = cBody && measureCar(cBody);
  fitWipers(lead, CAR.wiper); // the real wipers in place of the models' bars, before the outside goes into its batch
  if (cCar) fitWipers(cCar, TRAINS.legacy_c.car.wiper);
  CAR.kinds.forEach((kind, i) => addNumberPlates([lead, middle][i], kind)); // inside, under the end signs, before the batches
  if (cCar) addNumberPlates(cCar, 'c');
  const signs = createTrainSigns([exterior, middle, ...(cBody ? [cBody] : [])], service, track.stations);
  const cabGlass = createCabGlass(exterior); // before the exterior's meshes go into the batch
  const saloonGlass = createSaloonGlass(scene, exterior); // and so are the saloon's panes
  await nextFrame(); // the train is built a frame at a time, so the loading bar moves meanwhile
  // Every copy of each model is drawn through shared instanced meshes (carBatch.js).
  const cabCars = batchCar(scene, exterior, lead.animations, SEEN_FROM_CAB);
  await nextFrame();
  const middleCars = batchCar(scene, middle, middle.animations);
  await nextFrame();
  const cCars = cCar && batchCar(scene, cBody, cCar.animations);
  rig.add(lead);
  lead.add(cabGlass.group);
  lead.traverse((o) => o.isMesh && trainShadows(o));
  const [leadKind, middleKind] = CAR.kinds;
  const set = numbersOf(CAR, CAR.count, leads);
  const carNumbers = [numberCar(exterior, leadKind, set[0])]; // lead car first, for the cab screens
  const createDisplays = (await CAR.displays?.()) ?? createCabDisplays;
  const displays = createDisplays(interior, track, carNumbers);
  await nextFrame();
  cabGlass.group.traverse((o) => (o.castShadow = false));
  const cabLight = createCabLight(interior, track, scene);
  // Every car's saloon, of this train and the others, for the passengers inside (riders.js).
  const saloons = [];
  const listed = (car) => {
    const saloon = car.getObjectByName('saloon');
    if (saloon) saloons.push(saloon);
    return car;
  };
  listed(exterior);
  saloonGlass.addCar(exterior);
  let doors = [{ doors: createCarDoors(exterior, lead.animations), turned: false }];

  // The rest of the consist, drawn with the loaded cars' batches. The last car is a
  // D car turned round, so the train ends in a cab with its tail lights on. Two trains of five
  // joined have two more D cars where they meet, nose to nose and dark.
  let followers = [];
  for (let i = 1; i < CAR.count; i++) {
    const last = i === CAR.count - 1;
    const c = isC(i);
    const joined = joinedCab(CAR, i, CAR.count);
    const cab = last || joined !== null;
    const car = listed((cab ? cabCars : c ? cCars : middleCars).copy());
    hide(car, darkLamps(i, CAR.count));
    if (last) tailMarker(car);
    if (cab) saloonGlass.addCar(car);
    carNumbers.push(numberCar(car, cab ? leadKind : c ? 'c' : middleKind, set[i]));
    await nextFrame();
    car.visible = false;
    scene.add(car);
    const turned = cab ? joined !== 'front' : xEndAhead(i);
    followers.push({ car, spec: cab ? cabCarSpec : c ? cSpec : middleSpec, turned });
    doors.push({ doors: createCarDoors(car, (cab ? lead : c ? cCar : middle).animations), turned });
  }
  hide(exterior, ['taillight_left', 'taillight_right']);
  glare([exterior]); // before the saloon is photographed: marked by the first train to come after, the lamps' shaders were new again to a seat's windows
  // In the cab view the saloon shows through the window of the cab's door, and nothing else of the outside does.
  const shell = new THREE.Group();
  shell.name = 'exterior_shell';
  for (const part of [...exterior.children]) if (!SEEN_FROM_CAB.test(part.name)) shell.add(part);
  exterior.add(shell);
  // The cab carries a copy of the wiper, as the exterior (with its own wiper) is hidden in
  // the cab view; outside, the exterior's wiper is the one to show.
  const cabWiper = interior.getObjectByName('cab_wiper');
  const cabRain = createCabRain(cabGlass.material, cabWiper, lead, cabGlass.group); // the rain on its glass, which the wiper clears
  if (cabWiper) drawOverGlass(cabWiper, cabGlass.group); // no drop shows on the wiper

  const carRain = createCarRain(lead); // and the rain on every car's windows, from a seat and from outside
  const nearestAt = new THREE.Vector3();
  const bodyAt = new THREE.Vector3();
  /** The middle of the train's car nearest the eye. */
  function nearestCar(eye) {
    let nearestM = Infinity;
    for (let i = 0; i < consist.length; i++) {
      const { rearCouplerZ, frontCouplerZ } = consist[i].spec;
      bodyAt.set(0, MID_WINDOW_M, (rearCouplerZ + frontCouplerZ) / 2).applyMatrix4((i ? followers[i - 1].car : lead).matrixWorld);
      const m = bodyAt.distanceTo(eye);
      if (m >= nearestM) continue;
      nearestM = m;
      nearestAt.copy(bodyAt);
    }
    return nearestAt;
  }

  // The player's train for consist.js: the lead car, E cars either way round, and the D car turned round.
  const inOrder = () => [{ spec: leadSpec }, ...followers.map(({ spec, turned }) => ({ spec, turned }))];
  let consist = inOrder();
  const placeConsistOnce = placeOnce(); // standing still in the outside view the cars are not worked out again each frame
  let endsChanged = false;
  let outside = false;
  let doorClock = null; // the run's clock at the last door update
  const platformSide = platformSides(track);
  const passingCab = (inside, model) => createPassingCab(inside, model);
  const ownCab = passingCab(interior, CAR); // the player's own cab, seen from outside
  const tailCab = passingCab(interior, CAR); // and the one at its tail, as a passing train has: a new car has nothing there, and the seats showed through the glass
  let otherCab = null; // what lights the cab of the other kind of legacy train
  let newCabLight = null; // and of a new train beside a legacy one; its screens face away and stay dark
  function otherLegacyCab(model, id) {
    const inside = model.getObjectByName('cab_interior');
    otherCab = { displays: createDisplays(inside, track), light: createCabLight(inside, track, scene) };
    return passingCab(inside, TRAINS[id].car);
  }
  const templates = { passingCab: passingCab(interior, CAR), playerFront: () => (outside ? exterior : null), copyCabCar: (own) => listed(cabCars.copy(own)), copyMiddleCar: (own) => listed(middleCars.copy(own)), cabClips: lead.animations, middleClips: middle.animations, cabCarSpec, middleSpec, signsFor: signs.forTrain, car: CAR };
  /** A legacy train like the player's on the other track, but with the other cab car at its ends. */
  const endedBy = (cars, clips, spec, kind) => ({ ...templates, passingCab: null, playerFront: null, copyCabCar: (own) => listed(cars.copy(own)), cabClips: clips, cabCarSpec: spec, car: TRAINS[kind].car });
  // The templates of each kind of train that is in (trains.js TRAINS). The C car in the player's own train serves for others' ends too.
  const kinds = { [CAR.kind]: templates, ...(cCars && { legacy_c: { ...endedBy(cCars, cCar.animations, cSpec, 'legacy_c'), passingCab: otherLegacyCab(cCar, 'legacy_c') } }) };

  /** The other end leads: every car stays where it stood, with its number and its riders (carOf). */
  function changeEnds() {
    endsChanged = !endsChanged;
    followers = changedEnds([null, ...followers]).slice(1);
    doors = changedEnds(doors);
    consist = inOrder();
    carNumbers.reverse(); // the cab screens read this list
    numberCar(exterior, leadKind, carNumbers[0]);
    numberCar(followers.at(-1).car, leadKind, carNumbers.at(-1));
  }

  /** Every car opens or shuts its doors on the side of the platform the train stands at. */
  function updateDoors(run, cameraPosition) {
    // A first update or a restarted run jumps the doors to where they should be.
    const instant = doorClock === null || run.clock < doorClock;
    const dt = instant ? 0 : run.clock - doorClock;
    doorClock = run.clock;
    const { platform, turned: turnedRound } = platformSide(run);
    const open = doorsWanted(run);
    for (const car of doors) {
      car.doors.set(open, carSide(platform, car.turned), instant || turnedRound);
      car.doors.update(dt, cameraPosition);
    }
  }

  return {
    /**
     * After each frame is drawn in the cab view: the rain on its glass keeps a small copy of it to show in each drop (cabRain.js).
     * @param {THREE.WebGLRenderer} renderer
     * @param {THREE.Texture} frame the frame's picture (grade.js picture)
     */
    seeThroughRain(renderer, frame) {
      if (!outside) cabRain.capture(renderer, frame);
    },

    /**
     * Each car's body, front to back, for the shadow on the ground under it (ambientOcclusion.js):
     * the car and its coupler faces along its own z. The cars behind the lead are hidden in the cab view.
     */
    bodies: [lead, ...followers.map(({ car }) => car)].map((object, i) => ({ object, zFrom: consist[i].spec.rearCouplerZ, zTo: consist[i].spec.frontCouplerZ })),

    /** The "saloon" node of every car there is, the other trains' too as they are made (riders.js). */
    saloons,

    /** Whose riders sit in a saloon: the end cars' go with their car when the train changes ends (riders.js). */
    carOf: (saloon) => (endsChanged ? otherEnd(saloons, CAR.count, saloon) : saloon),

    /**
     * The loaded car models of a kind of train, for otherTrains.js to copy: the lead car's outside and the middle car (each
     * copy joins its batch). Null for a kind that is not in: beside a legacy train the others come with loadOtherKinds.
     * @param {string} kind an id of trains.js
     */
    templatesOf: (kind) => kinds[kind] ?? null,

    /**
     * Fetch the other cars that ran beside the legacy train, once the ride is under way. Nothing beside the current one.
     * @param {(root: THREE.Object3D) => Promise<void>} prepare readies a mesh for the graphics card (scene.js)
     */
    async loadOtherKinds(prepare) {
      if (CAR.train !== 'legacy') return;
      if (!kinds.fotf) {
        const { interior: inside, ...cars } = await loadTemplates(scene, TRAINS.fotf.car, service, track.stations, listed, prepare);
        newCabLight = createCabLight(inside, track, scene);
        kinds.fotf = { ...cars, doors: TRAINS.fotf.doors, passingCab: passingCab(inside, TRAINS.fotf.car) };
      }
      const other = CAR.kind === 'legacy' ? 'legacy_c' : 'legacy';
      if (kinds[other]) return;
      const cab = await loadGltf(TRAINS[other].car.url);
      fitWipers(cab, TRAINS[other].car.wiper);
      const body = cab.getObjectByName('exterior');
      const spec = measureCar(body);
      signs.add(body);
      await nextFrame();
      const cars = batchCar(scene, body, cab.animations);
      await readyBatches([cars], prepare);
      kinds[other] = { ...endedBy(cars, cab.animations, spec, other), passingCab: otherLegacyCab(cab, other) };
    },

    /** Photograph the cab for its windows to mirror (cabGlass.js), once its light is set. */
    mirrorCab: (renderer) => cabGlass.capture(renderer, scene, interior),

    /** Photograph the lead car's saloon for its windows to mirror from a seat (saloonGlass.js), and its poles in every car (carBatch.js). `samples`: grade.js samples. */
    mirrorSaloon: (renderer, samples) => {
      saloonGlass.capture(renderer, exterior, samples);
      saloonSteelLight(saloonGlass.steelLight(renderer, exterior));
    },

    /** Before each frame: from a seat, the walls' windows mirror the saloon as it is now (saloonGlass.js). */
    mirrorWindows(renderer, camera) {
      carRain.draw(renderer); // the drops on them first
      saloonGlass.mirror(renderer, camera);
    },

    /** 'cab' shows the cab interior only, 'outside' the whole train. */
    setMode(mode) {
      outside = mode === 'outside';
      shell.visible = outside;
      // In the cab the car rides exactly on the rig, which carries the operator's eye.
      if (!outside) {
        lead.position.set(0, 0, 0);
        lead.quaternion.identity();
      }
      if (cabWiper) cabWiper.visible = !outside;
      cabGlass.group.visible = !outside;
      interior.visible = !outside;
      if (!outside) {
        ownCab.showIn(null);
        tailCab.showIn(null);
      }
      for (const { car } of followers) car.visible = outside;
    },

    /**
     * Place the cars of a train whose front is at s (consist.js; the lead car hangs from
     * the rig), or in the cab view, draw the run's state on the cab screens. The doors
     * follow the run in both views, so they are right when the view changes.
     * @param {number} s
     * @param {object} run
     * @param {THREE.Vector3} cameraPosition
     */
    update(s, run, cameraPosition) {
      if (leads !== setLeads(track.stations, s, service.direction)) {
        leads = !leads;
        changeEnds();
      }
      updateDoors(run, cameraPosition);
      signs.update(run);
      if (otherCab) {
        otherCab.light.update(s, run.clock);
        otherCab.displays.update(run);
      }
      newCabLight?.update(s, run.clock);
      if (!outside) {
        displays.update(run);
        cabLight.update(s, run.clock);
        cabGlass.light(cabLight.brightness);
        cabRain.update(run.train.v, run.waitedS + run.clock); // run.clock alone goes back to 0 at the first departure, and new drops were laid (operation.js depart)
        return;
      }
      cabLight.update(s, run.clock); // a passing train's cab takes its light from this one (passingCab.js)
      if (CAR.displays) displays.update(run); // and a legacy one its lamps; a new cab's screens face away
      const placed = placeConsistOnce(track, s, consist);
      poseCar(lead, placed[0], leadSpec);
      ownCab.showIn(lead);
      tailCab.showIn(followers.at(-1)?.car ?? null); // the last car, also after a change of ends
      followers.forEach(({ car }, i) => poseCar(car, placed[i + 1], consist[i + 1].spec));
      carRain.update(run.train.v, run.waitedS + run.clock, nearestCar(cameraPosition));
    },
  };
}
