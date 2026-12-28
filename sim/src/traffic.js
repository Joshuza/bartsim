// The cars beside the open-air line: traffic on the freeways and ramps, and parked cars along the
// streets and in the car parks. The vehicles are modelled in blender/build_road_vehicles.py and where
// they go comes from pipeline/road_traffic.py and trafficPlacement.js; this file only draws them there.
//
// trafficFlow.js drives the moving ones: they queue at red lights, merge and turn off, and stand still while
// the run is paused. Where a road leaves what is drawn, far from the track, a car dissolves and others come on.
// The traffic lights themselves are in streetSignals.js.
//
// Each shape is drawn for all its copies at once (InstancedMesh), in three grades: the full model for the
// few cars right by the camera, a plainer one past those, and one of about 90 triangles (160 at most) for
// the hundreds further off. Placement only: no geometry is made here. Near a change of grade a car is drawn
// in both and cross-fades from one to the other (crossFade.js), so none changes its shape as it goes by.
import * as THREE from 'three';
import { fetchAsset } from './fetchAsset.js';
import { levelAndShare, outFade } from './crossFade.js';
import { DETAIL } from './qualityLevels.js';
import { unpackLanes } from './packedPoints.js';
import { loadGltf } from './scene.js';
import { shadeMaterial, vehicleMaterial } from './vehicleMaterial.js';
import { lightAs } from './placeLight.js';
import { castsShadow, nearShadowReachM } from './sunShadows.js';
import { createSignals } from './streetSignals.js';
import { createFlow, pointOnWay, shownD, shownOf, standOnWay } from './trafficFlow.js';
import { CELL_M, GRADES, SHAPES, cellKey, parkedByCell, partsOf, sendFirst, wheelPoints } from './trafficPlacement.js';

const MODEL_URL = '/sf/road_vehicles.glb';
const PLACES_URL = '/sf/road_traffic.json';

const PARKED = 2; // in place of how much of it shows: all, with its lamps off (vehicleMaterial.js)
const PARKED_SEEN_M = 420; // past this a parked car is a couple of pixels between houses
const NOTICED = { withinM: 400, lengthM: 25 }; // at 400 m a car is nine pixels long on a 900 pixel high screen
const TRAFFIC_SEEN_M = 1300; // the elevated freeways show from further off
const DRIVEN_PAST_M = 200; // lanes are driven this far past where their cars are drawn, so that none fills up in view
const CAPACITY = { close: 100, mid: 400, far: 2500 }; // copies of each shape drawn at once at most
// The far grade's copies past the sun shadow's reach stay out of its maps: at El Cerrito Plaza on High they were 190k
// triangles and 25 draws in the near maps, nearly all too far off to shade anything there.
const SPLIT_GRADE = 'far';
const TALLEST_M = 4; // a lorry, for how far its shadow reaches

const SHADE = { seenM: 110, capacity: 1500, rimM: 0.35, carWidthM: 1.85, truckWidthM: 2.55, truckLengthM: 7 }; // the dark under each
const PARTS = SHAPES.map(partsOf);
const SPOKES_BLUR_MPS = [4, 12]; // wheels show their spokes below the first and one grey above the second

// The share of the cars on the road at each hour, ASSUMED: full from the morning to the evening rush.
const HOURLY = [0.2, 0.15, 0.12, 0.15, 0.3, 0.6, 0.9, 1, 1, 1, 0.95, 0.95, 0.95, 0.95, 1, 1, 1, 1, 1, 0.85, 0.7, 0.6, 0.45, 0.3];

const GRADE_EDGES = GRADES.slice(0, -1).map(({ toM }) => toM);

/** Room for `capacity` copies of one model: where each stands, its colour, and `moving`: how much of it shows
 * (0 to 1), the metres it has rolled, how far its spokes have blurred (0 to 1) and its cross-fade (crossFade.js). */
function copiesOf(model, material, capacity) {
  const numbers = (each) => new THREE.InstancedBufferAttribute(new Float32Array(capacity * each), each).setUsage(THREE.DynamicDrawUsage);
  const moving = numbers(4);
  model.geometry.setAttribute('moving', moving); // vehicleMaterial.js reads both of these
  const { scale, position, userData } = model;
  if (userData.wheels?.length) model.geometry.setAttribute('wheel', new THREE.BufferAttribute(wheelPoints(model.geometry.attributes.position, userData.wheels, { scale: scale.x, ...position }), 4));
  const mesh = new THREE.InstancedMesh(model.geometry, material, capacity);
  mesh.name = model.name;
  mesh.frustumCulled = false; // each car is tested on its own below
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  mesh.instanceColor = numbers(3);
  mesh.count = 0;
  mesh.userData.shadowCount = mesh.userData.drawnCount = 0;
  castsShadow(mesh);
  // The shadow pass draws only the copies at the front of the arrays (show), then all are drawn again.
  mesh.onBeforeShadow = () => { mesh.count = mesh.userData.shadowCount; };
  mesh.onAfterShadow = () => { mesh.count = mesh.userData.drawnCount; };
  model.updateMatrix();
  return { mesh, moving, ownSize: model.matrix, count: 0, beyond: 0, capacity };
}

/** The dark under each vehicle near the camera, one draw for them all. */
function createShades(model) {
  const mesh = new THREE.InstancedMesh(model.geometry, shadeMaterial(), SHADE.capacity);
  mesh.name = 'road vehicle shade';
  mesh.frustumCulled = false;
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  mesh.count = 0;
  model.updateMatrix();
  const size = new THREE.Matrix4();
  return {
    mesh,
    add({ lengthM, middle }, matrix) {
      if (mesh.count === SHADE.capacity) return;
      size.makeScale(lengthM + SHADE.rimM, 1, (lengthM > SHADE.truckLengthM ? SHADE.truckWidthM : SHADE.carWidthM) + SHADE.rimM).setPosition(middle, 0, 0);
      size.premultiply(matrix).multiply(model.matrix).toArray(mesh.instanceMatrix.array, mesh.count * 16);
      mesh.count += 1;
    },
  };
}

/** Every copy of each shape's parts in each grade, drawn together; `shadowReach` is nearShadowReachM, or a stand-in in the tests. */
export function createCopies(root, shadowReach = nearShadowReachM) {
  const group = new THREE.Group();
  group.name = 'road traffic';
  const placed = new THREE.Matrix4();
  const near = vehicleMaterial(true);
  const far = vehicleMaterial(false);
  lightAs([near, far], 'OUTDOORS');
  lightAs([near, far], 'MOVES');
  const gradesOf = (name) =>
    Object.fromEntries(GRADES.map(({ name: grade }) => {
      const model = root.getObjectByName(`${name}_${grade}`);
      if (!model?.isMesh) throw new Error(`${MODEL_URL} has no ${name}_${grade}`);
      const copies = copiesOf(model, grade === 'far' ? far : near, CAPACITY[grade]);
      copies.splits = grade === SPLIT_GRADE;
      group.add(copies.mesh);
      return [grade, copies];
    }));
  const shapes = PARTS.map((parts) => parts.map(({ model }) => gradesOf(model)));
  const shades = createShades(root.getObjectByName('shade'));
  group.add(shades.mesh);
  const all = shapes.flat().flatMap((byName) => Object.values(byName));
  let shadowReachM = 0; // nearShadowReachM, once a frame
  return {
    group,
    clear() {
      for (const grade of all) grade.count = grade.beyond = 0;
      shadowReachM = shadowReach(TALLEST_M);
      shades.mesh.count = 0;
    },
    /** Add part `k` of a vehicle of this shape, drawn out to `reachM`. */
    add(shape, k, distanceM, matrix, colour, shown, rolledM, blur, reachM) {
      const grades = shapes[shape][k];
      const [level, share] = levelAndShare(distanceM, GRADE_EDGES);
      const put = (grade, fade) => {
        if (grade.count + grade.beyond === grade.capacity) return;
        // Copies that cannot shade the near maps' ground fill the arrays from the far end; show() moves them up.
        const at = grade.splits && aheadOf(matrix) > shadowReachM ? grade.capacity - 1 - grade.beyond++ : grade.count++;
        // A compressed copy of the model keeps its points in a box of its own, and the way out of it in its matrix.
        placed.multiplyMatrices(matrix, grade.ownSize).toArray(grade.mesh.instanceMatrix.array, at * 16);
        colour.toArray(grade.mesh.instanceColor.array, at * 3);
        grade.moving.setXYZW(at, shown, rolledM, blur, fade);
      };
      if (share > 0) {
        put(grades[GRADES[level].name], -share);
        put(grades[GRADES[level + 1].name], share);
      } else put(grades[GRADES[level].name], outFade(distanceM, reachM)); // it dissolves toward the edge of its reach
      if (distanceM < SHADE.seenM && shown > 0.5) shades.add(PARTS[shape][k], matrix);
    },
    show() {
      shades.mesh.visible = shades.mesh.count > 0;
      if (shades.mesh.count) sendFirst(shades.mesh.instanceMatrix, shades.mesh.count);
      for (const { mesh, moving, count, beyond, capacity } of all) {
        const drawn = count + beyond;
        if (beyond) for (const [{ array }, n] of [[mesh.instanceMatrix, 16], [mesh.instanceColor, 3], [moving, 4]]) array.copyWithin(count * n, (capacity - beyond) * n, capacity * n);
        Object.assign(mesh.userData, { shadowCount: count, drawnCount: drawn });
        mesh.count = drawn;
        mesh.visible = drawn > 0;
        mesh.castShadow = count > 0;
        if (!drawn) continue;
        sendFirst(mesh.instanceMatrix, drawn);
        sendFirst(mesh.instanceColor, drawn);
        sendFirst(moving, drawn);
      }
    },
  };
}

// Kept from frame to frame, so drawing the cars makes no litter for the browser to clear up.
const frustum = new THREE.Frustum();
const view = new THREE.Matrix4();
const body = new THREE.Sphere();
const middle = new THREE.Vector3();
const matrix = new THREE.Matrix4();
const eye = new THREE.Vector3();
const ahead = new THREE.Vector3(); // the camera's view direction
/** Where the camera stands and looks, for this frame's copies. */
export function lookFrom(camera) {
  eye.setFromMatrixPosition(camera.matrixWorld);
  ahead.set(0, 0, -1).transformDirection(camera.matrixWorld);
}
/** How far a placed copy stands ahead of the camera, along its view. */
const aheadOf = ({ elements: e }) => (e[12] - eye.x) * ahead.x + (e[13] - eye.y) * ahead.y + (e[14] - eye.z) * ahead.z;

/** Whether a vehicle at `position` is in view, and how far off; -1 if not in view. */
function seenAt(position, lengthM, reachM) {
  const distance = eye.distanceTo(position);
  if (distance > reachM) return -1;
  body.center.copy(position);
  body.radius = lengthM * 0.6;
  return frustum.intersectsSphere(body) ? distance : -1;
}

/** Whether a car coming or going at a place would be noticed. */
const inSight = (place) => seenAt(place, NOTICED.lengthM, NOTICED.withinM) >= 0;

/** The parked cars in view. */
function addParked(copies, cells) {
  const seenM = PARKED_SEEN_M * DETAIL.traffic;
  const reach = Math.ceil(seenM / CELL_M);
  for (let i = -reach; i <= reach; i++) {
    for (let j = -reach; j <= reach; j++) {
      const parked = cells.get(cellKey(eye.x + i * CELL_M, eye.z + j * CELL_M));
      if (!parked) continue;
      for (const car of parked) {
        const distance = seenAt(car.position, SHAPES[car.shape].lengthM, seenM);
        if (distance >= 0) copies.add(car.shape, 0, distance, car.matrix, car.colour, PARKED, car.position.x, 0, seenM); // no two stopped with their spokes alike
      }
    }
  }
}

/** The moving cars in view, `share` of the way from their last step to the one before it (trafficFlow.js). */
function addTraffic(copies, flow, share) {
  const seenM = TRAFFIC_SEEN_M * DETAIL.traffic;
  for (const lane of flow.lanes) {
    if (!lane.cars.length || lane.box.distanceToPoint(eye) > seenM || !frustum.intersectsBox(lane.box)) continue;
    for (const car of lane.cars) {
      const d = shownD(car, share);
      const distance = seenAt(pointOnWay(car, d, middle), car.lengthM, seenM);
      if (distance < 0) continue;
      const shown = shownOf(car);
      const blur = THREE.MathUtils.smoothstep(car.v, ...SPOKES_BLUR_MPS);
      const parts = PARTS[car.shape];
      for (let k = 0; k < parts.length; k++) {
        if (standOnWay(matrix, car, d, parts[k])) copies.add(car.shape, k, distance, matrix, car.colour, shown, car.rolledM, blur, seenM);
      }
    }
  }
}

/** The share of the cars that are out at this time of day. */
function busyAt(timeS) {
  return HOURLY[Math.floor(timeS / 3600 + 24) % 24];
}

/**
 * Load the vehicles and their places. Call update() every frame.
 * @param {import('three').Scene} scene
 * @param {(root: import('three').Object3D) => Promise<unknown>} prepare compiles the materials ahead of time (scene.js)
 * @param {Promise<unknown> | null} [wanted] the cars' models wait for this; the roads are set out at once, behind the loading screen
 */
export async function createTraffic(scene, prepare, wanted = null) {
  const list = fetchAsset(PLACES_URL).then((r) => (r.ok ? r.json().then(unpackLanes) : Promise.reject(new Error(`${PLACES_URL} answered ${r.status}`))));
  const model = wanted ? list.then(() => wanted).then(() => loadGltf(MODEL_URL)) : loadGltf(MODEL_URL);
  model.catch(() => {}); // told below, also when the list fails first
  const places = await list;
  const flow = createFlow(places.lanes, places.crossings, busyAt);
  const cells = parkedByCell(places);
  const root = await model;
  const copies = createCopies(root);
  const signals = createSignals(root, places);
  const group = new THREE.Group().add(copies.group, signals.group);
  // In the scene first, as prepare() passes over what is not, and hidden until ready: with no car to draw yet, the frame
  // still waited 350 ms for the cars' shaders on a first ride.
  group.visible = false;
  scene.add(group);
  await prepare(group);
  group.visible = true;

  return {
    group: copies.group,
    flow,
    /**
     * @param {number} timeS the run's time of day, seconds since midnight
     * @param {import('three').PerspectiveCamera} camera
     * @param {number} daylight above 0 where a road can be in view: in the open, or within 600 m of a portal (game.js)
     * @param {number} [mostSteps] the most steps the cars are driven on now (trafficFlow.js advance)
     */
    update(timeS, camera, daylight, mostSteps = Infinity) {
      copies.clear();
      signals.group.visible = daylight > 0;
      camera.updateMatrixWorld();
      lookFrom(camera);
      frustum.setFromProjectionMatrix(view.multiplyMatrices(camera.projectionMatrix, view.copy(camera.matrixWorld).invert()), camera.coordinateSystem, camera.reversedDepth);
      // The cars drive on while the train is in a tunnel, so that coming out of it there are none to catch up on.
      const share = flow.advance(timeS, eye, daylight > 0 ? inSight : undefined, mostSteps, TRAFFIC_SEEN_M * DETAIL.traffic + DRIVEN_PAST_M);
      if (daylight > 0) {
        addParked(copies, cells);
        if (!flow.settling) addTraffic(copies, flow, share);
        signals.update(timeS, eye);
      }
      copies.show();
    },
  };
}
