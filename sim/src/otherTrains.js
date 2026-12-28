// The trains on the other track, of the player's kind, or mixed beside the legacy train (trains.js trainOfTrip), running BART's weekday timetable the
// other way to the player, on the whole line, past and toward the player's train. Where each one is
// comes from otherTrainsSchedule.js; this file only places copies of the loaded car models
// (the player's own, and the other kind's, from car.js) on the other track, with headlights on the
// front and tail lights on the rear, which light the track round them (trainLights.js). While a
// train stands at a platform its cars open their doors on the platform side and close them for
// departure, with the player's timing, and each car shows its interior near the camera (doors.js).
// Placement and lights only: no geometry is made here.
//
// Reads the line the other way and its timetable (config.js OTHER_TRAINS; game.js fetches them).
// The clock: the time of day the player's train leaves its first station, as one of BART's trains does
// (game.js, otherTrainsSchedule.js ownDeparture), then running with the run's own clock, so pausing stops them too.
//
// For the sound: `nearby` lists the running trains near the player each frame (see update()).
import { Frustum, Matrix4, Vector3 } from 'three';
import { CAB_LAMPS, poseCar } from './car.js';
import { numberCar } from './carNumbers.js';
import { placeConsist, xEndAhead } from './consist.js';
import { CAR, consistLength, TRAIN } from './config.js';
import { carSide, createCarDoors } from './doors.js';
import { SLICE_MS, createRest } from './nextFrame.js';
import { besideTrack, createOtherTrack, createSchedule, doorsOpenAt, driveLegs } from './otherTrainsSchedule.js';
import { createTrainLights, glare } from './trainLights.js';
import { joinedCab, TRAINS } from './trains.js';
import { tailMarker } from './trainSigns.js';

// Cars are drawn only this far ahead of and behind the player's front, along the player's track: about
// as far as a tunnel's pieces are shown (config.js MODELS). In the open a train 700 m off covers some 50
// of a full screen's 6 million pixels, and drawing to 1500 m cost 1.1 to 1.4 ms and 114 draws a train.
// Cars are drawn in batches (carBatch.js), so a hidden car costs little but its instances.
const SHOW_AHEAD_M = 700;
const SHOW_BEHIND_M = 350;
// A train beyond that is still drawn as long as the camera sees any of it within SHOW_AHEAD_M: looking back from the train
// or standing beside the track, it was gone while it was in full view.
const CAR_REACH_M = 15; // a car is seen while the picture comes this close to its place
const HEARING_M = 600; // trains this close (along the line) are listed in `nearby`
// At 12th and 19th Street the two tracks are on two floors, 5.5 m apart. A train further than this above or
// below the player's track is behind concrete: it is not heard, lights nothing and lets no one out beside us.
const SAME_LEVEL_M = 3.5;
const RENUMBER_WHOLE_M = 600; // a train this close takes all its new numbers at once: seen near, they changed car by car
const MAX_CARS = 10; // a full-length BART train
const POOL = 4; // trains drawn at once at most; more than three are never near one place
const FRONT_LIGHTS = ['headlight_left', 'headlight_right'];
const REAR_LIGHTS = ['taillight_left', 'taillight_right'];
const NO_TRIP = { line: '', destination: '', standing: false, nextStop: null }; // what a train's signs are made with before it runs
const CLOCK_JUMP_S = 10; // a clock step longer than this (a new time of day) jumps the doors

/** Whether the car at index i of a train of the pool is a cab car: its two ends, and the two after them (placeInTrain). */
const isCabCar = (i) => i === 0 || i >= MAX_CARS - 1;

function showNodes(root, names, on) {
  for (const name of names) {
    const node = root.getObjectByName(name);
    if (node) node.visible = on;
  }
}

/**
 * The place in a train of n cars, from its front, of the car at index i of a train of the pool, or null when that train does not
 * use it. The first car and the tenth are the ends. The eleventh and twelfth are the two cabs in the middle of a train made of
 * two (trains.js joinedCab), instead of the cars that stand there in any other.
 */
export function placeInTrain(i, n, model) {
  if (i === 0) return 0;
  if (i === MAX_CARS - 1) return n - 1;
  const first = model.joined?.[n];
  if (i >= MAX_CARS) return first ? first - 1 + i - MAX_CARS : null;
  return i < n - 1 && !joinedCab(model, i, n) ? i : null;
}

/**
 * Ten car copies for one train: a D car leading, E cars, and a D car turned round at the back,
 * and two more D cars for the middle of a train made of two, each with its doors, and the signs they share, first for the train `about` (describe()).
 * One car at a time, so that a train can be made over many frames: after each it yields what that added to the scene.
 */
function* consistSteps(scene, templates, about) {
  const [cabKind, middleKind] = templates.car.kinds;
  const signs = templates.signsFor(about);
  yield []; // its signs take a frame of their own to draw
  const cars = [];
  const doors = [];
  for (let i = 0; i < MAX_CARS + (templates.car.joined ? 2 : 0); i++) {
    const had = scene.children.length;
    const isCab = isCabCar(i);
    const car = isCab ? templates.copyCabCar(signs.materials) : templates.copyMiddleCar(signs.materials);
    if (i >= MAX_CARS) showNodes(car, CAB_LAMPS, false); // dark between the two trains
    else if (isCab) {
      showNodes(car, FRONT_LIGHTS, i === 0);
      showNodes(car, REAR_LIGHTS, i > 0);
      if (i > 0) tailMarker(car);
      else glare([car]); // now, before its shaders are built: marked as it came near, its lamps held that frame
    }
    numberCar(car, isCab ? cabKind : middleKind);
    car.visible = false;
    scene.add(car);
    cars.push(car);
    doors.push(createCarDoors(car, isCab ? templates.cabClips : templates.middleClips, templates.doors));
    yield scene.children.slice(had);
  }
  const lamps = (car, names) => names.map((name) => car.getObjectByName(name)).filter(Boolean);
  return {
    templates,
    cars,
    doors,
    signs,
    tripId: null,
    numberedFor: null, // the trip its cars' numbers were drawn for
    toNumber: [], // its cars still to take that trip's numbers, one a frame
    kind: null, // of the train it is now (trains.js)
    placedAtS: null, // where the train stood when `placed` (consist.js) was worked out
    placed: [],
    // Where its lights shine from (trainLights.js), filled in by lampEnd each frame.
    frontLamps: lamps(cars[0], FRONT_LIGHTS),
    tailLamps: lamps(cars[MAX_CARS - 1], REAR_LIGHTS),
    frontEnd: { position: new Vector3(), forward: new Vector3() },
    tailEnd: { position: new Vector3(), forward: new Vector3() },
  };
}

/** A whole train at once, for one that is in view before makeReady() has got to it. */
function makeConsist(...args) {
  const steps = consistSteps(...args);
  let step = steps.next();
  while (!step.done) step = steps.next();
  return step.value;
}

/**
 * A train of the pool takes new car numbers for each trip after its first, or the same ten cars ran every trip
 * It is still 700 m off when it starts one, so a car a frame keeps the redrawing to a few small pictures a frame.
 * One already `near`, after a jump of the clock, has them all at once.
 */
export function renumber(consist, tripId, near = false) {
  if (consist.numberedFor !== tripId) {
    if (consist.numberedFor !== null) consist.toNumber = consist.cars.map((_, i) => i);
    consist.numberedFor = tripId;
  }
  const [cabKind, middleKind] = consist.templates.car.kinds;
  for (const i of consist.toNumber.splice(near ? 0 : -1)) numberCar(consist.cars[i], isCabCar(i) ? cabKind : middleKind);
}

const carOrigin = new Vector3();
const lampAt = new Vector3();

/**
 * The point between an end car's two lamps and the way they face, level and out of the train
 * (away from `inner`, the car coupled behind it), in the scene frame, written into `end`; null
 * when the model has no such lamps. The car's own origin will not do for the direction: it sits
 * near the nose, ahead of the lamps.
 */
function lampEnd(inner, lamps, end) {
  if (lamps.length === 0) return null;
  end.position.set(0, 0, 0);
  for (const lamp of lamps) {
    lamp.updateWorldMatrix(true, false);
    end.position.add(lamp.getWorldPosition(lampAt));
  }
  end.position.divideScalar(lamps.length);
  end.forward.subVectors(end.position, inner.getWorldPosition(carOrigin)).setY(0).normalize();
  return end;
}

/**
 * The other track and its trains' legs, made a few legs a frame: createOtherTrains' `ahead`.
 * Same arguments as createOtherTrains.
 */
export async function prepareOtherTrains(mainTrack, otherData, timetable, playerPoints) {
  const other = createOtherTrack(otherData, mainTrack, playerPoints);
  return { other, driven: await driveLegs(timetable, other.track, other.forwardToOwn, createRest(SLICE_MS)) };
}

/**
 * @param {import('three').Scene} scene
 * @param {(kind: string) => {copyCabCar: () => import('three').Object3D, copyMiddleCar: () => import('three').Object3D, cabClips: import('three').AnimationClip[],
 *   middleClips: import('three').AnimationClip[], signsFor: (about: object) => object, car: object} | null} templatesOf the loaded car models of the
 *   train with an id of trains.js, their door animations, signs and measures (car.js), or null while they are not in
 * @param {object} mainTrack the player's track (createTrack)
 * @param {object} otherData the other track's centerline
 * @param {object} timetable its trains, other_trains_southbound.json or other_trains_northbound.json
 * @param {{enabled: () => boolean, startS: () => number}} settings read every frame; startS, seconds after midnight
 *   when the player's train leaves its first station
 * @param {number[][]} [playerPoints] the points of the player's centerline (createOtherTrack)
 */
export function createOtherTrains(scene, templatesOf, mainTrack, otherData, timetable, settings, playerPoints, ahead = null, lights = createTrainLights(scene)) {
  const { track, sMainAt, forwardToOwn } = ahead?.other ?? createOtherTrack(otherData, mainTrack, playerPoints);
  const schedule = createSchedule(timetable, track, forwardToOwn, ahead?.driven);
  const siding = timetable.siding && besideTrack(track, timetable.siding);
  /** The rails a train is on: those of Daly City's platform 3 for one that ends there. */
  const railsOf = (train) => (train.trip.siding && siding ? siding : track);
  const pool = [];
  let making = null; // the templates of the train makeReady is at work on: its place in the pool is taken
  const frontCars = []; // the front cars whose amber lamp may get the point light, filled again each frame
  let lastClock = null;
  const cabKinds = new Set(); // the cabs of the kinds in the pool (passingCab.js), whose light follows ours
  function keep(consist) {
    pool.push(consist);
    const { passingCab } = consist.templates;
    if (!passingCab) return;
    cabKinds.add(passingCab);
    for (const end of [consist.cars[0], consist.cars[MAX_CARS - 1]]) passingCab.fit(end);
  }

  /**
   * Whether a train can be there: at once if it is of the player's kind. The others' cars come once the ride is under way,
   * and until makeReady has made some, a train of theirs is neither seen, heard nor boarded: drawn as the player's kind
   * meanwhile, every train met in the first minutes was of one fleet.
   */
  const hasCars = ({ train: { kind } }) => kind === CAR.kind || pool.some((c) => c.templates === templatesOf(kind));
  const missed = new Set(); // trains that came near before their cars were made
  const isMissed = ({ train }) => missed.has(train.trip.id);
  /**
   * Find the trains that came near before their cars were made. They stay away until neither the player nor the camera is
   * near them, as they would appear beside the cab; without a camera (a hidden tab) none comes back.
   */
  function findMissed(running, playerS, camera) {
    for (const where of running) {
      const made = hasCars(where);
      if (made && !isMissed(where)) continue;
      const near = Math.abs(gapTo(where, where.train, playerS)) <= SHOW_AHEAD_M || reachOf(where, where.train, playerS, camera);
      if (near && !made) missed.add(where.train.trip.id);
      else if (!near && camera) missed.delete(where.train.trip.id);
    }
  }
  const roomFor = (templates) => pool.filter((c) => c.templates === templates).length + (making === templates ? 1 : 0) < POOL;

  const consists = new Map(); // the car list for consist.js, by kind and number of cars
  const consistOf = (n, templates) => {
    const key = `${templates.car.url}|${n}`;
    if (!consists.has(key)) {
      const middle = Array.from({ length: n - 2 }, (_, i) => {
        const cab = joinedCab(templates.car, i + 1, n);
        return cab ? { spec: templates.cabCarSpec, turned: cab === 'back' } : { spec: templates.middleSpec, turned: xEndAhead(i + 1) };
      });
      consists.set(key, [{ spec: templates.cabCarSpec }, ...middle, { spec: templates.cabCarSpec, turned: true }]);
    }
    return consists.get(key);
  };

  const sides = new Frustum();
  const toPicture = new Matrix4();
  /** What the camera sees this frame. */
  function lookThrough(camera) {
    camera.updateWorldMatrix(true, false);
    sides.setFromProjectionMatrix(toPicture.copy(camera.matrixWorld).invert().premultiply(camera.projectionMatrix));
  }
  // Its near and far planes are left out: how far a train is drawn is SHOW_AHEAD_M.
  const inPicture = (at) => sides.planes.every((plane, i) => i > 3 || plane.distanceToPoint(at) > -CAR_REACH_M);

  const carAt = new Vector3();
  /**
   * Whether a train is to be drawn ('drawn'), only to keep its cars because the camera may turn to it ('kept'), or neither
   * (null). The whole of it at once: cut car by car it showed a train with its end cars missing.
   */
  function reachOf(where, train, playerS, camera) {
    const [a, b] = [sMainAt(where.s), sMainAt(where.s - train.lengthM)];
    if (Math.min(a, b) < playerS + SHOW_AHEAD_M && Math.max(a, b) > playerS - SHOW_BEHIND_M) return 'drawn';
    if (!camera) return null;
    const rails = railsOf(train);
    let reach = null;
    for (let i = 0; i <= train.trip.cars; i++) {
      carAt.fromArray(rails.at(where.s - (i / train.trip.cars) * train.lengthM, otherPoint));
      const far = carAt.distanceTo(camera.position);
      if (far > SHOW_AHEAD_M + train.lengthM) return null; // none of it can be nearer
      if (far > SHOW_AHEAD_M) continue;
      if (inPicture(carAt)) return 'drawn';
      reach = 'kept';
    }
    return reach;
  }

  /**
   * Place one train's cars and work their doors; returns whether any car is drawn.
   * The doors open and close at the times of its kind of train (otherTrainsSchedule.js doorsOpenAt).
   * `jump` sets them without moving (a train that has just come into use).
   */
  function place(consist, where, train, drawn, dt, jump, cameraPosition) {
    const n = train.trip.cars;
    const { car: model } = consist.templates;
    const lastNoseBehindM = consistLength(n, model) - 2 * model.noseOverhangM;
    const open = doorsOpenAt(where, TRAINS[consist.kind].doors);
    const rails = railsOf(train);
    const platform = where.station == null ? undefined : rails.stations[where.station]?.platform_side;
    let any = false;
    // Every car on the rails, coupled to the next (consist.js): the D car, E cars, the D car turned round (and see placeInTrain).
    const specs = consistOf(n, consist.templates);
    consist.cars.forEach((car, i) => {
      const wasVisible = car.visible;
      const isTail = i === MAX_CARS - 1;
      const place = placeInTrain(i, n, model);
      const used = place !== null;
      // Each car's front and back on the other track (as car.js places the player's cars).
      const front = i === 0 ? where.s : isTail ? where.s - lastNoseBehindM : where.s + model.noseOverhangM - place * model.pitchM - (model.leadPitchM - model.pitchM);
      const back = isTail ? front + model.leadPitchM : front - (i === 0 ? model.leadPitchM : model.pitchM);
      const lo = Math.min(front, back);
      const hi = Math.max(front, back);
      car.visible = used && lo >= train.from && hi <= train.to && drawn; // it joins and leaves the line car by car
      if (!car.visible) return;
      any = true;
      // Worked out only for a train in view, and once while it stands still.
      if (consist.placedAtS !== where.s || consist.placed.length !== n) Object.assign(consist, { placedAtS: where.s, placed: placeConsist(rails, where.s, specs) });
      poseCar(car, consist.placed[place], specs[place].spec);
      consist.doors[i].set(open, carSide(platform, Boolean(specs[place].turned)), jump || !wasVisible);
      consist.doors[i].update(dt, cameraPosition);
    });
    return any;
  }

  const otherPoint = [0, 0, 0];
  const playerPoint = [0, 0, 0];
  /** Whether the other track at its own s is on the floor the player's track beside it is on. */
  const onOurLevel = (s) => Math.abs(track.at(s, otherPoint)[1] - mainTrack.at(sMainAt(s), playerPoint)[1]) < SAME_LEVEL_M;

  /**
   * The gap along the line between the two trains, 0 while they are side by side, negative for one behind.
   * The other train runs toward smaller sMain, so its front is its end nearest the player's start.
   */
  function gapTo(where, train, player) {
    const front = sMainAt(where.s);
    if (front > player) return front - player;
    const rear = sMainAt(where.s - train.lengthM);
    const playerRear = player - TRAIN.lengthM;
    return rear < playerRear ? rear - playerRear : 0;
  }

  /** What the sound needs about one running train (see `nearby`). */
  function describe(where, train, run) {
    const gap = gapTo(where, train, run.train.s);
    const rails = railsOf(train);
    return {
      id: train.trip.id,
      line: train.trip.line,
      destination: train.trip.destination,
      cars: train.trip.cars,
      kind: train.kind, // an id of trains.js
      model: TRAINS[train.kind].car, // where its doors are (peoplePlacement.js doorOffsets)
      lengthM: train.lengthM,
      doorTimes: TRAINS[train.kind].doors,
      track: rails,
      platformOfOwn: rails !== track, // it stands at a platform across from the one people wait at (people.js)
      frontS: where.s,
      speedMps: where.v,
      standing: where.standing,
      sMainFront: sMainAt(where.s),
      sMainRear: sMainAt(where.s - train.lengthM),
      gapM: Math.abs(gap),
      // The trains run in opposite directions, so a train ahead closes at the sum of the two speeds.
      closingMps: Math.sign(gap) * (run.train.v + where.v),
      frontPosition: rails.at(where.s, [0, 0, 0]),
      rearPosition: rails.at(where.s - train.lengthM, [0, 0, 0]),
      ...stationsAround(where, train),
    };
  }

  /**
   * For the station sounds (audio/opposite.js): the station the train stands at, or the
   * next one it stops at and how far its stopping mark is, and the one it last left.
   */
  function stationsAround(where, train) {
    if (where.standing) {
      return { stationName: track.stations[where.station].name, stoodS: where.stoodS, standLeftS: where.standLeftS, nextStop: null, lastStop: null };
    }
    const next = train.stops.find((m) => m.s > where.s + 0.5);
    const last = train.stops.findLast((m) => m.s <= where.s + 0.5);
    return {
      stationName: null,
      stoodS: null,
      standLeftS: null,
      nextStop: next ? { name: next.name, toStopM: next.s - where.s, inS: where.legLeftS } : null,
      lastStop: last ? { name: last.name, sinceStopM: where.s - last.s } : null,
    };
  }

  const api = {
    schedule,
    track,
    /** The player's arclength beside a point of the other track. */
    sMainAt,
    /** Seconds after midnight now. */
    clock: 0,
    /**
     * Running trains within HEARING_M of the player's train along the line, nearest first:
     * { id, line, destination, cars, lengthM, track (the one it runs on), frontS (its front there),
     *   speedMps, standing, sMainFront, sMainRear, gapM,
     *   closingMps (positive while the gap shrinks), frontPosition, rearPosition ([x, y, z] in
     *   the scene frame), stationName and standLeftS while standing at a station, nextStop
     *   { name, toStopM, inS } and lastStop { name, sinceStopM } while moving }. Positions on the
     *   player's track are sMain (its arclength).
     */
    nearby: [],

    /**
     * Make the trains that may be needed later, one car a frame while the player drives, each readied for the
     * graphics card by prepare (scene.js). Made whole as it first came into view, a train held up that frame for
     * 50 to 90 ms; made behind the loading screen, the four took a second more to load.
     * @param {(root: import('three').Object3D) => Promise<void>} prepare
     */
    async makeReady(prepare) {
      // Four of the one kind there is. Beside a legacy train two new ones, two led by A cars and one led by C cars.
      const kinds = [...new Set(Object.keys(TRAINS).map(templatesOf).filter(Boolean))];
      for (const { passingCab } of kinds) {
        if (!passingCab || passingCab.cab.parent) continue;
        passingCab.takeLight();
        scene.add(passingCab.cab);
        await prepare(passingCab.cab);
        if (passingCab.cab.parent === scene) scene.remove(passingCab.cab);
      }
      const unmade = () => kinds.find((templates) => !pool.some((c) => c.templates === templates)); // first: its trains wait for it
      while (settings.enabled() && (unmade() || pool.length < Math.max(POOL, kinds.length + 2))) {
        const templates = unmade() ?? kinds[pool.length % kinds.length];
        making = templates;
        const steps = consistSteps(scene, templates, NO_TRIP);
        let step = steps.next();
        for (; !step.done; step = steps.next()) {
          for (const added of step.value) await prepare(added);
          await new Promise(requestAnimationFrame);
        }
        keep(step.value);
        making = null;
      }
    },

    /**
     * The next train due to stop at a station, for the platform's arrival-time line:
     * { line, destination, cars, inS } (inS: seconds until it stops), or null.
     * @param {string | undefined} stationName
     */
    nextArrival(stationName) {
      const station = track.stations.findIndex((st) => st.name === stationName);
      const heard = station >= 0 && settings.enabled() && onOurLevel(track.stations[station].s_center);
      const next = !heard ? null : schedule.nextArrival(station, api.clock, isMissed);
      return next && { line: next.train.trip.line, destination: next.train.trip.destination, cars: next.train.trip.cars, inS: next.inS };
    },

    /**
     * The trains standing at or due at a station, for its platform signs (platformSigns.js):
     * [{ destination, line, cars, inS, standing }], soonest first; none while the other trains are off.
     * @param {string} stationName
     * @param {number} count how many at most
     */
    arrivals(stationName, count) {
      const station = track.stations.findIndex((st) => st.name === stationName);
      if (station < 0 || !settings.enabled()) return [];
      return schedule.arrivals(station, api.clock, count, isMissed).map(({ train, inS, standing }) => ({
        destination: train.trip.destination,
        line: String(train.trip.line).split('-')[0], // "Yellow-S" in the timetable is the Yellow Line
        cars: train.trip.cars,
        inS,
        standing,
      }));
    },

    /** The trains on the line now for the maps, those far off whose cars are still to come among them (otherTrainsSchedule.js running). */
    running: () => schedule.running(api.clock).filter((where) => !isMissed(where)),

    /**
     * Go to the run's clock and list the trains near the player's: all the sound needs, so also while the tab is hidden.
     * @param {object} run
     * @param {import('three').Camera} [camera] none while the tab is hidden
     * @returns {object[]} the running trains whose cars are made (otherTrainsSchedule.js running)
     */
    follow(run, camera = null) {
      api.clock = settings.startS() + run.waitedS + run.clock;
      const playerS = run.train.s;
      const due = settings.enabled() ? schedule.running(api.clock) : [];
      if (camera) lookThrough(camera);
      findMissed(due, playerS, camera);
      const running = due.filter((where) => hasCars(where) && !isMissed(where));
      api.nearby = running
        .filter((where) => Math.abs(gapTo(where, where.train, playerS)) < HEARING_M && onOurLevel(where.s))
        .map((where) => describe(where, where.train, run))
        .sort((a, b) => a.gapM - b.gapM);
      return running;
    },

    /**
     * Advance to the run's clock and place the trains near the player's train.
     * @param {object} run
     * @param {import('three').Vector3} cameraPosition
     * @param {import('three').Camera} [camera] whose picture a train further off is looked for in
     */
    update(run, cameraPosition, camera = null) {
      const running = api.follow(run, camera);
      const playerS = run.train.s;
      const dt = lastClock === null ? 0 : api.clock - lastClock;
      const clockJumped = lastClock === null || dt < 0 || dt > CLOCK_JUMP_S;
      lastClock = api.clock;
      const reach = new Map(running.map((where) => [where.train.trip.id, reachOf(where, where.train, playerS, camera)]));
      // Trains that have gone give their cars back first, so that one coming in this frame can have them.
      for (const consist of pool) {
        if (reach.get(consist.tripId)) continue;
        consist.tripId = null;
        for (const car of consist.cars) car.visible = false;
      }
      const shown = new Set();
      for (const where of running) {
        const { train } = where;
        const drawn = reach.get(train.trip.id);
        if (!drawn) continue;
        const about = { ...train.trip, ...where, ...stationsAround(where, train) };
        const templates = templatesOf(train.kind);
        let consist = pool.find((c) => c.tripId === train.trip.id) ?? pool.find((c) => c.tripId === null && c.templates === templates);
        if (!consist && roomFor(templates)) keep((consist = makeConsist(scene, templates, about)));
        if (!consist) continue; // none of its kind to spare; the next train may be of the other
        const fresh = consist.tripId !== train.trip.id;
        consist.tripId = train.trip.id;
        consist.kind = train.kind;
        renumber(consist, train.trip.id, Math.abs(gapTo(where, train, playerS)) < RENUMBER_WHOLE_M);
        consist.signs.say(about);
        if (place(consist, where, train, drawn === 'drawn', clockJumped ? 0 : dt, fresh || clockJumped, cameraPosition)) shown.add(consist);
        consist.frontLights = onOurLevel(where.s);
        consist.frontEnd.track = railsOf(train); // whose walls hold its headlight in (tubeWalls.js)
        consist.frontEnd.s = where.s;
        consist.tailLights = onOurLevel(where.s - train.lengthM);
      }
      // Headlights on the nearest fronts and a tail light on the nearest tail (trainLights.js).
      const fronts = [];
      const tails = [];
      const own = templatesOf(CAR.kind).playerFront?.(); // the player's front car, when it is seen from outside
      frontCars.length = 0;
      if (own) frontCars.push(own);
      for (const consist of shown) {
        const { cars } = consist;
        const lit = cars[0].visible && consist.frontLights && lampEnd(cars[1], consist.frontLamps, consist.frontEnd);
        const glowing = cars[MAX_CARS - 1].visible && consist.tailLights && lampEnd(cars[0], consist.tailLamps, consist.tailEnd);
        if (lit) {
          fronts.push(lit);
          frontCars.push(cars[0]);
        }
        if (glowing) tails.push(glowing);
      }
      lights.update(fronts, tails, cameraPosition, frontCars);
      if (shown.size) for (const cab of cabKinds) cab.takeLight();
    },
  };
  return api;
}
