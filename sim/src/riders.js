// Passengers in the trains, sitting and, once the seats are taken, standing, as seen through the windows.
//
// The car models say where their seats are (the numbers on the "saloon" node, blender/fotf_saloon_seats.py
// rider_places), and assets/people/standing.json where riders stand when the seats are taken
// (pipeline/rider_standing.py, from the car's floor plan). How many ride follows BART's own load per car on the Red
// line by hour, spread over the legs by its ridership (assets/people/rider_load.json, pipeline/rider_load.py): the
// stretch the train is on, seats first, then standing at the doorways and down the aisle. assets/people/riders.glb holds the platform's people once more, still and with
// fewer triangles (blender/build_riders.py): "rider" bodies sitting and "stander" bodies standing. Every rider of every
// train is drawn in one call, a three.js BatchedMesh, in the same material as the people on the platforms. The few
// nearest the camera, sitting or standing, are full bodies instead (nearRiders.js).
// Each car is filled once a trip, in the order a car fills, and shows the first so many: more or fewer change only
// at a station, those last in the order stepping off when the doors open and the new ones on when they shut. Each steps
// on or off only where no picture drawn has had them in sight for a moment (riderChoice.js showOutOfSight), and a
// boarder whom the picture has in sight as they come in stays as one of them, standing where they stopped (takeOn).
// Nobody is ever in a cab, the drivers of riders.glb included.
//
// Placement only: no geometry is made here.
import * as THREE from 'three';
import { fetchAsset } from './fetchAsset.js';
import { CAR } from './config.js';
import { geometryIn, seenFrom, standAtCamera } from './carBatch.js';
import { NEAR_M, createNearRiders, standingClip } from './nearRiders.js';
import { parseTimeOfDay } from './otherTrainsSchedule.js';
import { looksApart, seededRandom } from './peoplePlacement.js';
import { OUT_OF_SIGHT_S, STAND_CLEAR_M, carSpread, chooseSeats, clearIn, leastTwinned, legLoad, legState, offTheWall, perCarLoad, reachIn, seatsInPairs, showOutOfSight, sightClock, standingPlace, takeInto, tripLoad } from './riderChoice.js';
import { RIDER_SKY, peopleCopy } from './peopleLight.js';
import { lightAs } from './placeLight.js';
import { loadGltf } from './scene.js';

const URL = '/people/riders.glb';
const LOAD_URL = '/people/rider_load.json';
const STANDING_URL = '/people/standing.json';
const EYE_CLEAR_M = 0.9; // nobody is this close to the camera: in the passenger view it has a seat of its own (views/passenger.js)
// riders drawn at once: the cars nearest the camera are filled first, so a far car is the one left short
const MOST = 400;
const HEAD_M = { sitting: 1.2, standing: 1.6 }; // a rider's head over the floor

const local = new THREE.Matrix4();
const world = new THREE.Matrix4();
const up = new THREE.Vector3(0, 1, 0);
const head = new THREE.Vector3();
const BODY_M = 1; // a rider is inside a ball this big round their middle, for whether a picture has them in sight
const body = new THREE.Sphere(undefined, BODY_M);
const frustum = new THREE.Frustum();
const viewOf = new THREE.Matrix4();
const where = new THREE.Vector3();
const inCar = new THREE.Matrix4();
const stopAt = new THREE.Vector3(); // wayFor's answer
const FREE = ''; // a boarder taken on stands hands free, as they walked in
const IN_CAR_M = { across: 1.3, beyond: 0.8 }; // a point is in a car this near its middle line, and so far past its first and last places
const IN_M = 0.05; // one who has to go into a full car stands this far inside it (wayFor)
const LEAVE_M = 3; // one getting off is a rider who stood at most this far from the door, in plan (leaverAt)

function isShown(object) {
  for (let o = object; o; o = o.parent) if (!o.visible) return false;
  return true;
}

/** Each place as a matrix in the car's frame, from a row of numbers: x, height, z, turn. */
const placeMatrices = (row = []) => Array.from({ length: row.length / 4 }, (_, i) => local.clone().makeRotationAxis(up, row[4 * i + 3]).setPosition(row[4 * i], row[4 * i + 1], row[4 * i + 2]));

async function loadJson(url) {
  const response = await fetchAsset(url);
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

/** The people's material under the car's lamps: the sky through the windows only, and from the dark outside as bright as the saloon round them. */
function inTheSaloon(people) {
  const material = peopleCopy(people, { SKY_SHARE: RIDER_SKY.toFixed(2) });
  lightAs([material], 'SALOON');
  lightAs([material], 'RIDER');
  return material;
}

/**
 * @param {THREE.Scene} scene
 * @param {THREE.Object3D[]} saloons the "saloon" node of every car copy; the list may grow
 * @param {{material: THREE.Material, sitter: Function}} people from createPeople
 * @param {{enabled: () => boolean, timeOfDay: () => string, trip: () => {stations: string[], way: 'north'|'south'},
 *   leg?: () => {at: number, doors: string, moving: boolean, clockS: number}, carOf?: (saloon: THREE.Object3D) => THREE.Object3D | undefined}} settings read every frame; leg: the station
 *   the train stands at or last left (an index into trip's stations), its doors, whether it moves, the run's clock;
 *   carOf: the saloon whose riders sit in this one (car.js)
 * @param {(root: THREE.Object3D) => Promise<void>} [prepare] scene.js prepare(), to warm its shader while loading
 */
export async function createRiders(scene, saloons, people, settings, prepare) {
  const [root, load, standing] = await Promise.all([loadGltf(URL), loadJson(LOAD_URL), loadJson(STANDING_URL)]);
  // sitting: rider01..; standing by what the right hand holds (standing.json holds): stander01.., standerpole01.., standerup01..
  const bodies = { sitting: [], '': [], pole: [], up: [] };
  const names = []; // of the sitting bodies
  const standingBodies = { '': [], pole: [], up: [] }; // for nearRiders.js, with their names and where the wrist holds on
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh) return;
    if (o.name.startsWith('operator')) return; // its drivers are not drawn: nobody sits in a cab
    const stands = o.name.startsWith('stander');
    if (!stands) names.push(o.name);
    const kind = stands ? o.name.slice(7).replace(/\d+$/, '') : 'sitting';
    const geometry = geometryIn(o, root);
    bodies[kind]?.push(geometry);
    standingBodies[kind]?.push({ name: o.name, geometry, wrist: o.userData.wrist });
  });
  // hands free they stand only by the wall, their back to it (standing.json)
  for (const body of bodies['']) body.translate(0, 0, offTheWall(body.attributes.position.array));
  const all = Object.values(bodies).flat();
  const size = (count) => all.reduce((sum, g) => sum + count(g), 0);
  const mesh = new THREE.BatchedMesh(MOST, size((g) => g.attributes.position.count), size((g) => g.index.count), inTheSaloon(people.material));
  mesh.name = 'riders';
  mesh.matrixAutoUpdate = false; // standAtCamera places it
  mesh.sortObjects = false;
  mesh.frustumCulled = false; // three.js measures the batch once, before anyone sits; each rider is still checked alone
  const ids = Object.fromEntries(Object.entries(bodies).map(([kind, list]) => [kind, list.map((g) => mesh.addGeometry(g))]));
  const standers = Math.min(ids[''].length, ids.pole.length, ids.up.length); // the same people in each way of standing
  const lookOf = ({ kind, person }) => (kind === 'sitting' ? names[person] : standingBodies[kind][person].name).slice(-2); // rider07, stander07: person07
  const slots = Array.from({ length: MOST }, () => mesh.addInstance(ids.sitting[0]));
  scene.add(mesh);
  const standerOf = new Map(standingBodies[FREE].map(({ name }, i) => [name.slice(-2), i])); // by their number, "07"
  const sitterOf = new Map(names.map((name, i) => [name.slice(-2), i]));
  const bodyOf = (kind) => (kind === 'sitting' ? sitterOf : standerOf);
  const near = createNearRiders(scene, names.map((name, i) => ({ name, geometry: bodies.sitting[i] })), people.sitter, inTheSaloon(people.material), standingBodies);
  await prepare?.(mesh);
  if (near.first) {
    near.first.visible = true;
    await prepare?.(near.first);
    near.first.visible = false;
  }
  for (const slot of slots) mesh.setVisibleAt(slot, false);

  const cars = new Map(); // saloon: { riders: [{ at: matrix in the car, kind: sitting or what the hand holds, person }] in fill order, spread, and how many show (showOutOfSight) }
  let key = null; // the time of day the cars were filled for
  let base = 0; // riders in an average car of this train on the stretch it is on
  let leg = null; // legState: which stretch that is
  let stations = [];
  let way = 'north';
  let departed = 15 * 3600; // the trip's departure, seconds into the day
  let clockS = 0; // the run's clock, as the leg was last read
  const ahead = (i) => perCarLoad(legLoad(load, stations[i], way, (departed + clockS) / 3600), settings.bartCars?.(), CAR.count);
  let trip = 0; // and a number for the trip, so each one fills its cars with other people (the first car met was always the same three)
  let inUse = 0;

  function ridersOf(drawn) {
    const saloon = settings.carOf?.(drawn) ?? drawn;
    if (cars.has(saloon)) return cars.get(saloon);
    const random = seededRandom(trip + cars.size + 1);
    const seats = placeMatrices(seatsInPairs(saloon.userData.riders ?? []));
    const { places: row = [], holds = [] } = (standers && standing.cars[saloon.userData.car ?? seats.length]) || {}; // by the saloon's own name where it has one: both legacy cars have 60 seats
    const places = placeMatrices(row);
    const spread = carSpread(random);
    // in the order the car fills: the seats, then the standing places, which come in theirs (pipeline/rider_standing.py)
    const taken = [...chooseSeats(seats.length, 1, random).map((seat) => ({ at: seats[seat], kind: 'sitting' })), ...places.map((at, i) => ({ at, kind: holds[i] }))];
    // each as far as can be from the last who looked like them, whoever of these the load then shows
    const looks = looksApart(taken.map(({ at, kind }) => ({ s: at.elements[14], l: at.elements[12], looks: [...bodyOf(kind).keys()] })), random);
    const car = { riders: taken.map((rider, i) => ({ ...rider, person: bodyOf(rider.kind).get(looks[i]) })), spread };
    cars.set(saloon, car);
    return car;
  }

  // Every car with how far it is from the camera, kept and sorted in place each frame, so nothing new is made per frame.
  // Cars not shown are put last. The saloons list only grows at its end.
  const nearCars = [];
  const nearer = (a, b) => a.far - b.far;
  function sortNear(eye) {
    while (nearCars.length < saloons.length) nearCars.push({ saloon: saloons[nearCars.length], far: 0 });
    for (const entry of nearCars) entry.far = isShown(entry.saloon) ? where.setFromMatrixPosition(entry.saloon.matrixWorld).distanceToSquared(eye) : Infinity;
    nearCars.sort(nearer);
  }

  const sight = { saloon: null, riders: [] }; // the car inSight looks into
  /** Whether the picture being drawn, place()'s camera, has rider i of that car in sight. */
  function inSight(i) {
    body.center.setFromMatrixPosition(world.multiplyMatrices(sight.saloon.matrixWorld, sight.riders[i].at));
    body.center.y += BODY_M;
    return frustum.intersectsSphere(body);
  }

  const lastEye = new THREE.Vector3();
  const sinceSeen = sightClock();
  let nowS = 0; // by sinceSeen, as the last picture was drawn
  /** Put each car's riders in their places, once every car stands where it is drawn. */
  function place(camera) {
    const toBatch = standAtCamera(mesh, camera);
    const eye = seenFrom(camera, lastEye);
    frustum.setFromProjectionMatrix(viewOf.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
    nowS = sinceSeen(performance.now() / 1000);
    let n = 0;
    const thinned = (id, at) => {
      if (n >= MOST) return;
      mesh.setGeometryIdAt(slots[n], id);
      mesh.setMatrixAt(slots[n], at.premultiply(toBatch));
      if (n >= inUse) mesh.setVisibleAt(slots[n], true);
      n++;
    };
    near.begin();
    if (settings.enabled()) {
      sortNear(eye);
      for (let c = 0; c < nearCars.length && nearCars[c].far !== Infinity; c++) {
        const { saloon } = nearCars[c];
        const car = ridersOf(saloon);
        const { riders } = car;
        sight.saloon = saloon;
        sight.riders = riders;
        const shown = showOutOfSight(car, Math.min(riders.length, Math.round(base * car.spread)), nowS, inSight);
        // room is kept for those offered to near: the ones it leaves thinned are drawn last, and in a full train the
        // batch was full by then, so they were not drawn at all
        for (let r = 0; r < shown && n + near.offered < MOST; r++) {
          const rider = riders[r];
          const { at, kind, person } = rider;
          world.multiplyMatrices(saloon.matrixWorld, at);
          const distance = head.setFromMatrixPosition(world).setY(head.y + (kind === 'sitting' ? HEAD_M.sitting : HEAD_M.standing)).distanceTo(eye);
          if (rider.fresh !== undefined && inSight(r)) rider.fresh = nowS;
          if (rider.fresh !== undefined && nowS - rider.fresh >= OUT_OF_SIGHT_S) rider.fresh = undefined;
          // one just taken on (takeOn) keeps the full body they boarded in until no picture has them in sight
          if (distance < EYE_CLEAR_M || near.offer(person, world, rider.fresh === undefined ? distance : 0, kind)) continue;
          thinned(ids[kind][person], world);
        }
      }
      near.choose((person, at, kind) => thinned(ids[kind][person], at));
    }
    near.end(performance.now() / 1000);
    for (let i = n; i < inUse; i++) mesh.setVisibleAt(slots[i], false);
    inUse = n;
    mesh.visible = n > 0;
  }
  /** The shown car whose floor a point in the world is on, with the point (and an eye, if given) in its frame, or null. */
  function carAt(point, eyeWorld) {
    for (const saloon of saloons) {
      const car = cars.get(settings.carOf?.(saloon) ?? saloon);
      if (!car || car.shown === undefined || !isShown(saloon)) continue;
      inCar.copy(saloon.matrixWorld).invert();
      const p = point.clone().applyMatrix4(inCar);
      car.zRange ??= car.riders.reduce(([lo, hi], { at }) => [Math.min(lo, at.elements[14]), Math.max(hi, at.elements[14])], [Infinity, -Infinity]);
      if (Math.abs(p.x) < IN_CAR_M.across && p.z > car.zRange[0] - IN_CAR_M.beyond && p.z < car.zRange[1] + IN_CAR_M.beyond) {
        return { saloon, car, p, eye: eyeWorld?.clone().applyMatrix4(inCar) };
      }
    }
    return null;
  }
  // nobody is taken on so near the eye that they would not be drawn (EYE_CLEAR_M): with a head over the floor, in plan
  const awayFromEye = (eye) => (x, z) => Math.hypot(x - eye.x, z - eye.z) > EYE_CLEAR_M + 0.3;

  /**
   * For people.js: someone boarding a car whom the picture has in sight where their walk ends, at `point`.
   * The clip they stand in to become a rider; 'here' if they may stand where they are, or the point in the world to walk
   * on to first; crowded if nowhere near is free, so they stand where they are closer to others than STAND_CLEAR_M;
   * or null: no car here, or no standing body for them.
   * @param {string} name their look in people.json, "person07"
   * @param {THREE.Vector3} point @param {THREE.Vector3} eye the camera, in the world
   * @param {THREE.Vector3[]} [held] where others are about to stand as riders (people.js), in the world
   * @returns {null | {clip: string, to: 'here' | THREE.Vector3, crowded?: true}}
   */
  function standingFor(name, point, eye, held = []) {
    const number = name.slice(-2);
    if (!settings.enabled() || !standerOf.has(number) || !near.shiftOf(FREE, standerOf.get(number))) return null;
    const found = carAt(point, eye);
    if (!found) return null;
    const { saloon, car, p } = found;
    const away = awayFromEye(found.eye);
    const others = held.map((h) => h.clone().applyMatrix4(inCar));
    const fits = (x, z) => away(x, z) && others.every((o) => Math.hypot(o.x - x, o.z - z) >= STAND_CLEAR_M);
    // nearer the eye than EYE_CLEAR_M a rider is not drawn: away from it whatever else, if those about to stand leave nowhere
    const { to, crowded } = standingPlace(car, p.x, p.z, fits, away);
    const clip = standingClip(number, FREE);
    const at = to === 'here' ? to
      : to.place !== undefined ? new THREE.Vector3().setFromMatrixPosition(car.riders[to.place].at).applyMatrix4(saloon.matrixWorld)
        : new THREE.Vector3(p.x, p.y, to.z).applyMatrix4(saloon.matrixWorld);
    return crowded ? { clip, to: at, crowded } : { clip, to: at };
  }

  /**
   * For people.js: one boarding who sets off from `from` toward `to` (in the world) in a car drawn there walks only
   * as far as they can without walking through a rider it shows, or one about to stand (riderChoice.js reachIn).
   * Null if the way is clear or no car is drawn there; else at: where they stop, and full if that is short of the car,
   * the doorway full: at is then the first point of their way in the car, should they have to go in all the same.
   * @param {THREE.Vector3} from @param {THREE.Vector3} to
   * @param {THREE.Vector3[]} [held] where others are about to stand as riders (people.js), in the world
   * @returns {null | {at: THREE.Vector3, full: boolean}} at reused: copy it to keep
   */
  function wayFor(from, to, held = []) {
    const found = settings.enabled() && carAt(to);
    if (!found) return null;
    const { saloon, car, p } = found;
    const a = stopAt.copy(from).applyMatrix4(inCar);
    const others = held.map((h) => h.clone().applyMatrix4(inCar));
    const k = reachIn(car, a.x, a.z, p.x, p.z, others);
    if (k === 1) return null;
    const short = a.clone().lerp(p, k);
    const full = Math.abs(short.x) >= IN_CAR_M.across;
    // short of the car the way starts outside it, and ends in it: where it comes in, just inside
    const at = full ? a.lerp(p, Math.min(1, Math.max(0, (Math.abs(a.x) - IN_CAR_M.across + IN_M) / (Math.abs(a.x) - Math.abs(p.x))))) : a.copy(short);
    return { at: at.applyMatrix4(saloon.matrixWorld), full };
  }

  /**
   * A boarder standing still in their clip (standingFor) becomes one of the riders of the car they are in, just as they
   * stand: their thinned body, or near the eye their full one, in their place, facing their way, at their size.
   * @param {THREE.Object3D} obj their model, its matrixWorld up to date
   * @param {boolean} [crowded] stood where they were with nowhere free (standingFor, people.js settle): taken on even
   *   closer than STAND_CLEAR_M to a rider, as in a packed car
   * @returns {boolean} false: they could not be taken on (people.js lets them go once out of sight)
   */
  function takeOn(obj, name, crowded = false) {
    const person = standerOf.get(name.slice(-2));
    const shift = person === undefined ? null : near.shiftOf(FREE, person);
    const found = shift && carAt(where.setFromMatrixPosition(obj.matrixWorld));
    if (!found || (!crowded && !clearIn(found.car, found.p.x, found.p.z))) return false;
    // the thinned body stands as the full one does once moved by shift (nearRiders.js standingCopy)
    const at = inCar.clone().multiply(obj.matrixWorld).multiply(local.makeTranslation(-shift.x, -shift.y, -shift.z));
    takeInto(found.car, { at, kind: FREE, person, fresh: nowS });
    return true;
  }
  /**
   * For people.js: one getting off at a doorway, `point` in the world just inside it, is the rider standing hands
   * free nearest to it, within LEAVE_M, whom the picture either draws with the full body (near the eye) or does not
   * have in sight: they leave the car and stand where they stood, in the same body. Their place stays in the car for
   * another rider, once out of sight. Seated riders and those holding on keep their places: their poses are not ones
   * people on a platform stand in.
   * @param {THREE.Vector3} point @param {THREE.Vector3} eye the camera, in the world
   * @param {(at: THREE.Vector3) => boolean} unseen whether the picture does not have someone standing there in sight
   * @param {(number: string) => number} [copyOff] how far from the door the nearest person of that look ("07") stands on the platform
   * @returns {null | {name: string, clip: string, matrix: THREE.Matrix4, take: () => void}} their look in people.json, the
   *   clip they stand in, where their model stands, in the world, and what takes them out of the car
   */
  function leaverAt(point, eye, unseen, copyOff) {
    const found = settings.enabled() && carAt(point);
    if (!found) return null;
    const { saloon, car, p } = found;
    const could = []; // [distance from the door, rider]
    for (let r = 0; r < car.shown; r++) {
      const { at, kind, person } = car.riders[r];
      const d = Math.hypot(at.elements[12] - p.x, at.elements[14] - p.z);
      if (kind !== FREE || d >= LEAVE_M || !near.shiftOf(FREE, person)) continue;
      where.setFromMatrixPosition(world.multiplyMatrices(saloon.matrixWorld, at));
      const full = head.copy(where).setY(where.y + HEAD_M.standing).distanceTo(eye) < NEAR_M;
      if (full || unseen(where)) could.push([d, r]);
    }
    const best = leastTwinned(car, could.sort((a, b) => a[0] - b[0]).map(([, r]) => r), lookOf, copyOff);
    if (best < 0) return null;
    const rider = car.riders[best];
    const shift = near.shiftOf(FREE, rider.person);
    const number = standingBodies[FREE][rider.person].name.slice(-2);
    const matrix = new THREE.Matrix4().multiplyMatrices(saloon.matrixWorld, rider.at).multiply(local.makeTranslation(shift.x, shift.y, shift.z));
    /** Once they stand on the platform's side of things: the car no longer draws them. */
    function take() {
      car.riders.splice(car.riders.indexOf(rider), 1);
      car.riders.push(rider); // last in the car's fill order: shown again only out of sight
      car.shown -= 1;
      car.since.clear(); // the riders after them have each moved down one
    }
    return { name: `person${number}`, clip: standingClip(number, FREE), matrix, take };
  }
  people.handOverTo?.({ standingFor, takeOn, leaverAt, wayFor });

  const previous = scene.onBeforeRender;
  scene.onBeforeRender = (...args) => {
    previous.apply(scene, args);
    const now = settings.timeOfDay();
    if (now !== key) {
      key = now;
      ({ stations, way } = settings.trip());
      departed = parseTimeOfDay(now) ?? 15 * 3600;
      leg = null;
      base = perCarLoad(tripLoad(load, stations, way, departed / 3600), settings.bartCars?.(), CAR.count); // without a run's leg
      trip = [...`${now} ${way}`].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619), 2166136261) >>> 0; // FNV-1a
      cars.clear();
    }
    const at = settings.leg?.();
    if (at) {
      clockS = at.clockS;
      leg = legState(leg, at, ahead);
      base = leg.base;
    }
    place(args[2]);
  };
  return { mesh, near, get count() { return inUse + near.count; } };
}
