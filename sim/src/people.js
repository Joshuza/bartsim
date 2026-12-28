// Passengers on the platforms near the train. Copies of the people in assets/people/people.glb
// (built in Blender by blender/build_people_rocketbox.py from Microsoft Rocketbox avatars and motion) live on the
// island platforms the way BART's hourly ridership says, at the time of day in Settings:
//   - A crowd is waiting when the train comes near (peoplePlacement.js says how many, and where
//     they may stand), playing idle, waiting and phone clips from a random point.
//   - More keep coming down the stairs and escalators, at the rate riders enter the station, and
//     wait near the door marks (peopleFlow.js has the stairs, the queues and the routes).
//   - When the player's train or a southbound train opens its doors, riders for it line up beside
//     the doors, the people getting off come out first and head for the stairs and escalators, then
//     the queues walk in through the doors and out of sight inside the car.
//   - Now and then somebody runs for the train late. Whether they make it is up to whoever
//     closes the doors.
// A station's people are made when the train comes within ACTIVE_AHEAD_M and dropped once it is
// ACTIVE_BEHIND_M past; the next visit makes new ones.
//
// Placement and animation only: the copies come from SkeletonUtils.clone, so they share the
// loaded meshes and materials, and each gets a three.js AnimationMixer. No geometry is made here.
// The copies are made while the loading screen is up and reused (people leave the scene when they
// go out of sight and come back as someone new), so nothing is made when a train's doors open.
// People stand on the platform height of the station's table: the station models put their floor there within 0.3 mm
// (measured at all 24), and where there is floor comes from floors.json.
//
// Reads assets/people/people.glb, people.json and ridership.json; the settings' "people" switch
// (or ?people=0) and time of day (or ?time=17:30).
import * as THREE from 'three';
import { clone as cloneSkinned } from 'three/examples/jsm/utils/SkeletonUtils.js';
import { fetchAsset } from './fetchAsset.js';
import { CAR, TRAIN } from './config.js';
import { doorsWanted } from './doors.js';
import { doorsOpenAt, stopsBeside } from './otherTrainsSchedule.js';
import { createCoverMap } from './coverMap.js';
import { floorInRouteFrame, isFree as isFreeFloor, isLineFree, isSolid, isUnderSky, stepOnFloor } from './peopleFloor.js';
import { clipAsTold } from './peopleClips.js';
import { keepClear, moved, SQUEEZE_M, STEERING_SHAPE, STEERING_START, WAIT_S, WAITS_PACE } from './peopleOrca.js';
import { DOOR_CLEAR_M, ESCALATOR_MPS, SECONDS_PER_PERSON, alightRoute, pastEdge, boardRoute, climbBlocked, comingOut, doorwayScale, entryRoute, exitRoute, exitsAt, exitsFor, heldUp, mapNextExit, nearestExit, onward, openExits, pastOpenDoors, queueSpot, toQueue, spotNearMark, steer, stepUnder, stepsAfterFit, wayOnFoot, waitsInLine, walkLegs } from './peopleFlow.js';
import { facesFloor, leaveSeat, seatCrowd, seatsInRouteFrame } from './peopleSeats.js';
import { movedOnly } from './peopleBones.js';
import { carSpread, legLoad } from './riderChoice.js';
import { BUSKER_TAKEN_M, CASE_AHEAD_M, CLEANER_STOP_S, PAIR, STAFF_IN_S, WATCH_S, between, buskerSpot, fromStair, passWay, visitStaff } from './peopleStaff.js';
import { LOWER_LEVEL, OWN_PLATFORMS, PLATFORMS, crowdAt, dealLooks, doorOffsets, hourly, inDoorLine, inDoorPath, inRouteFrame, isStandingSpot, isWaitingSpot, lineWithoutTwin, lookRoom, nearestDoor, nearestFreeSpot, pathPoints, pickClip, pickFacing, placeCrowd, seededRandom, strangerAt, towardTrack, trainExchange } from './peoplePlacement.js';
import { loadGltf } from './scene.js';
import { DETAIL } from './qualityLevels.js';
import { PEOPLE_LIGHT, PEOPLE_SHADE, RIDER_SKY, STATION_LIGHT, peopleCopy } from './peopleLight.js';
import { platformEnd } from './track.js';
import { MOVE_MPS, escalatorClock, escalatorWays, feetOnSteps } from './escalatorSteps.js';
import { createAngles } from './views/angles.js';
import { outsideStands } from './views/places.js';

const GLB_URL = '/people/people.glb';
const META_URL = '/people/people.json';
const STAFF_GLB_URL = '/people/staff.glb'; // the platform staff (blender/build_staff_rocketbox.py)
const STAFF_META_URL = '/people/staff.json';
const RIDERSHIP_URL = '/people/ridership.json'; // pipeline/people_ridership.py
const LOAD_URL = '/people/rider_load.json'; // riders per car leaving each station by hour (pipeline/rider_load.py)
// A car this full takes nobody more: the FTA's recommended most per car (BART's 2012 planning target was 107,
// crush over 200). Those left in its doors' lines wait there for the next train (platform_life.md).
const FULL_PER_CAR = 115;
// The Red line's other platforms, from the station builders, and every Red station's s_center in the
// Red north frame (pipeline/people_platforms.py); without it only the SF stations get people.
const PLATFORMS_URL = '/people/platforms_red.json';
const SEATS_URL = '/people/seats.json'; // the platform benches (pipeline/people_benches.py)
const FLOORS_URL = '/people/floors.json'; // where people can walk (pipeline/people_floors.py); a station without it gets nobody
// A crowd is placed from this far before its platform starts: the stations are 360 m or more
// apart in tunnel that curves, so the next platform's people cannot be seen from the last one.
// Past the platform end, people stay until the whole train (up to 10 cars, 213 m) has left.
const ACTIVE_AHEAD_M = 350;
const ACTIVE_BEHIND_M = 180;
// Walkers in these states step round other people (peopleFlow.js steer); those lining up at a door
// or going through it keep their places in the queue and the streams.
const EXIT_CLEAR_M = 1.1; // nobody waits this near the foot of a stair or escalator
// Nobody waits this near where the Outside view stands on a platform (views/places.js): a head
// half a metre from the lens filled a third of the picture. A body's width and an arm's length either side.
const CAMERA_CLEAR_M = 1.5;
const LENS_TURNS = 12; // the places round a camera stand tried for a corner moved out of its room
const LENS_TAKEN_M = 0.7; // the floor this near the stand is marked taken, so no walk is planned through it
const CAMERA_ROOM_M = 0.8; // and walkers keep this far from it, as from a person, so nobody walks through the lens
// The underground stand is 27 m in from either end of the train, 0.8 m from a door at the front and at one at the back,
// so the queue for that door and everyone getting off through it went past the lens and filled half the picture.
// Nobody uses a door of the player's train this near a stand along the platform: its riders take the next one, 5.3 m on.
const LENS_DOOR_M = 2.5;
const STANDING_CLEAR_M = 0.35; // a walker never steps closer than this into someone standing
const MAKE_WAY_M = 0.8; // a waiting rider this close to a walker who is squeezing past steps aside
const IN_DOORWAYS = new Set(['boarding', 'settling', 'rising', 'alighting']); // the states of those getting on and off
const PASSERS = new Set(['arriving', 'alighting', 'running', 'queueing', 'patrolling']);
// what the staff carry, hung on them where blender/build_staff_rocketbox.py made it to fit
const HELD = { cleaner: ['cart'], busker: ['guitar', 'stool', 'case'] };
// the clips each of the staff needs besides walk and idle: police watch a train, the busker plays
const STAFF_CLIPS = { police: ['look'], cleaner: [], busker: ['play'] };
const STAFF_POOL = 2; // copies of each of the staff made ahead, for two stations near each other at once
const ON_FLOOR_M = 0.05; // within this distance of the floor someone is walking on the platform, not on a stair
// someone coming in appears only where nobody stands this near, about a step on a stair (peopleFlow.js CLIMB_GAP_M):
// they waited at a stair head on the spot of the one before them
const ENTRY_ROOM_M = 0.45;
const ENTRY_HEIGHT_M = 0.3;
// At most this many get off a train at a platform across the tracks (OWN_PLATFORMS): at 17:30 the ridership's 40 to 60
// took 0.2 ms a frame, for people seen from 20 m or more.
const MOST_ACROSS = 24;
const ROOM_TO_ALIGHT = 12; // arrivals stop this far under the cap, so people can still get off
// A first crowd larger than this is thinned on both sides alike, leaving room for arrivals. By the
// ridership, Embarcadero at 17:30 would hold about 170 people waiting. Each level takes its share
// (qualityLevels.js people), and DETAIL.peopleMost caps everyone drawn at once, for the frame rate.
const MAX_CROWD = 120;
// Copies of each of the 16 people made on the loading screen, per person of the level's cap: 8 each for
// Light's 80, enough for that many drawn at random from them most of the time (more are made if needed).
const POOL_PER_PERSON = 0.1;
// A crowd is made a few people a frame: it is far ahead in the
// tunnel and nobody sees it grow. A player who starts at the platform gets it in a quarter of a second.
const SPAWNS_PER_FRAME = { ahead: 1, here: 4 };
// When a train's doors open, this many a second of the riders at the platform decide about it: all
// in one frame took 9 to 20 ms at Embarcadero.
const DECIDE_PER_S = 240;
const RELEASES_PER_FRAME = 8; // and those behind the train leave the scene this many a frame
const FULL_RATE_M = 40; // nearer than this a person's animation updates every frame,
const THROTTLE = [[120, 1 / 15], [Infinity, 1 / 5]]; // further off 15 or 5 times a second
const DOOR_REACH_M = 22; // riders for a train within this distance of one of its doors go for it
// BART: "Do not approach the train until it comes to a complete stop ... Allow passengers to exit
// before entering" (Accessibility Guide, May 2026, peopleFlow.js). So nobody moves for a door
// until it opens, and the first steps out about 1.2 s after its lamps light, the leaves (STOP.leavesOpenS) two thirds
// open, as on film.
const LEAVES_OPEN_S = 1.2;
const FIRST_OUT_S = 0.6; // and the first person at each door is up to this much slower
// They start in the aisle, out of sight (peopleFlow.js AISLE_ALONG_M), about this long a walk from the doorway: started
// that much sooner, they still step out when the leaves are two thirds open.
const UP_THE_AISLE_S = 1.0;
// "Occasional" late runners: about one train in three gets one, appearing on the
// stairs 6 to 14 s after the doors open, which with BART's 20 s dwell is sometimes too late.
const LATE_SHARE = 0.35;
const LATE_AFTER_S = [6, 14];
// A frame longer than this is walked in several steps, so on a slow computer people keep up with the train and none steps
// through another. Past the second one, as after a hidden tab, they lose the time.
const LONGEST_STEP_S = 0.1;
const LONGEST_FRAME_S = 0.5;
// The last resort against a jam: one on their way, not waiting in a line, who has not got 0.3 m from one place in this
// long walks on at a walk past whoever is in the way, through them if need be, so nobody stands frozen for good.
// Shuffling on the spot does not count as getting on; standing still on purpose, with nowhere to go or in a pause, is no jam.
const SLIP_S = 15;
const SLIP_MPS = 1;
const STILL_M = 0.3;
const STEPS_GAP_S = 0.5; // steps further apart than this were a stand without a route, so the count starts again
const MISSED_WAIT_S = 3; // a runner the doors shut on stands there this long before going back to wait
const TURN_RATE = 4; // radians a second a person turns toward where they are going
const TURNED_AWAY = 1; // and facing further off than this (radians) they turn before they walk, or they would walk backwards
// Someone who stops in a line stays stopped at least this long: going again a moment later restarts the walk
// from its first frame, a hitch in the stride. About a person's reaction time to the one ahead moving.
const LINE_HOLD_S = 0.5;
const REACHED_M = 0.05; // a walker this near the end of a leg has reached it, as they no longer turn toward it
const SET_OFF_S = 0.25; // and one who sets off from a stand walks at least this long before a line holds them
// After the one in front boards, someone standing in line takes this long to move up, at random, and each place
// further back starts STEP_GAP_S later: the line moves up as a ripple from the door (platform_life.md)
const STEP_UP_S = [0.3, 0.8];
const STEP_GAP_S = 0.4;
const STEP_LEAST_S = 0.15; // and never sooner than this after the one in front: two draws could fall on the same frame
const ONTO_RIDE_M = 0.2; // someone standing this near the foot of an escalator shuffles onto it, with no stride
// Legs move only for someone who gets on: a walk starts once a person makes this share of their pace, and ends when
// falls under the second. It is the way they get on that counts, evened out over GOING_S: rocking to and fro on one spot adds up
// to nothing. Until they start they shuffle with the feet still, a hand's width at most.
const LEGS_START = 0.3;
const LEGS_STOP = 0.15;
const GOING_S = 0.25;
const NEW_WAY_S = 0.5; // a walker pushed against a wall looks for another way this often at most
const PACE = [1.0, 1.25]; // walking clips play this much faster than captured; speed scales with it, so feet do not slide
const EYE_CLEAR_M = 1; // nobody is drawn this close to the line down from the camera
// People under open sky cast the sun's shadow, out to this far from the camera: past it a shadow is a few
// pixels, and each caster is one more skinned body in the shadow map. Under a canopy nobody casts: the stations'
// own roofs cast nothing (their light is baked in), so a person's shadow there would lie where no sun falls.
const SHADOW_M = 40;
// Views that stand on a platform hide only the person the lens is inside: half a body's width (about 0.3 m)
// and the camera's near plane (0.1 m) from them.
export const PLATFORM_CLEAR_M = 0.4;
const SPACING_M = 0.75; // a new arrival's spot is at least this far from everyone
const TWIN_STEP_M = 4; // and one who steps aside ends this far from their copy
const SPOT_TRIES = 6; // spots an arrival may try for one whose way passes no copy of a free look
const SPOT_WAIT_S = 0.5; // an arrival whose stair foot is taken tries again this much later, not every frame
export { STATION_LIGHT }; // peopleLight.js, where the light is explained
const up = new THREE.Vector3(0, 1, 0);
const cameraWorld = new THREE.Vector3();
const toEye = new THREE.Vector3();
const worldPoint = new THREE.Vector3(); // inWorld's answer
const tmp = { a: [0, 0, 0], b: [0, 0, 0] };
const behind = new THREE.Vector3();
const inTheWay = []; // who a walker steps round: one list, filled anew for each walker
const picture = new THREE.Frustum(); // what the camera sees
// A boarder whom the picture has in sight at the end of their walk stops, fading in this long into the still pose of the
// rider they become (riders.js takeOn), and only then are they let go: let go walking, they vanished in sight.
const IN_TRAIN_M = 3; // an eye past the platform's edge and no higher over its floor than this is in the train (getOff)
const SETTLE_S = 0.5;
const WALK_ONS = 3; // a boarder whose place is taken walks on to the next free one this often at most, then stands where they are
const viewProjection = new THREE.Matrix4();
/** A person's clips in a loaded file by name, as the file's list describes them. */
function clipsOf(root, { name, clips }) {
  const hips = root.getObjectByName(`${name}_Hips`);
  return Object.fromEntries(root.animations.filter((a) => a.name.startsWith(`${name}_`)).map((a) => {
    const clip = a.name.slice(name.length + 1);
    return [clip, clips?.[clip] ? clipAsTold(a, clips[clip], hips) : a];
  }));
}

const bodySphere = new THREE.Sphere(new THREE.Vector3(), 2); // round a person, with room for a stride
// frameAt() fills this one frame and returns it (it runs for every walking person every frame,
// so it makes no new objects); read it before the next call.
const frame = { p: new THREE.Vector3(), ahead: new THREE.Vector3(), left: new THREE.Vector3() };

/** Track frame at s: the point on the centre line and the unit vectors along the track and to its left. */
function frameAt(track, s) {
  const { p, ahead, left } = frame;
  p.fromArray(track.at(s, tmp.a));
  ahead.fromArray(track.at(s + 1, tmp.b)).sub(behind.fromArray(track.at(s - 1, tmp.a)));
  ahead.y = 0;
  ahead.normalize();
  left.set(ahead.z, 0, -ahead.x);
  return frame;
}

/** Add the station light (a rider's share of it in a car) to the people's shared material; returns the uniform that says where "up" is in view space. */
function lightPeople(root, upInView = { value: new THREE.Vector3(0, 1, 0) }) {
  const materials = new Set();
  root.traverse((o) => o.isMesh && materials.add(o.material));
  for (const material of materials) {
    material.onBeforeCompile = function lit(shader) {
      shader.uniforms.upInView = upInView;
      shader.uniforms.boarded = this.userData.boarded ?? OUTSIDE; // `this`: the material being compiled, or a copy (throughDoor)
      shader.fragmentShader = `uniform vec3 upInView;\n#ifdef BOARDING\nuniform float boarded;\n#endif\n${shader.fragmentShader}`.replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
${PEOPLE_LIGHT}`,
      ).replace('#include <opaque_fragment>', `#include <opaque_fragment>\n${PEOPLE_SHADE}`);
    };
  }
  return upInView;
}

const OUTSIDE = { value: 0 };
// Through a car's doorway someone goes from the station's light to a rider's, over this much of their way in past
// the platform's edge: the doorway and its threshold. Lit as a rider at once, a boarder stepped from the platform's warm
// light to the car's in one frame where they became one.
const DOORWAY_M = 0.6;

/**
 * A person's own copy of the people's material, lit between a platform's light and a rider's by userData.boarded.value
 * (BOARDING, placeLight.js and peopleLight.js): made as riders.js makes the riders' (inTheSaloon), so at 1 they are lit
 * exactly as a rider, and at 0 exactly as on the platform.
 */
function throughDoor(material) {
  const copy = peopleCopy(material, { BOARDING: '', SKY_SHARE: `mix( 1.0, ${RIDER_SKY.toFixed(2)}, boarded )` });
  copy.userData.boarded = { value: 0 };
  copy.userData.base = material;
  return copy;
}

const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/**
 * @param {THREE.Scene} scene
 * @param {object} track the player's track (createTrack)
 * @param {{enabled: () => boolean, timeOfDay: () => string, otherTrack?: object}} settings read every frame; timeOfDay as '17:30';
 *   otherTrack the centerline the other trains run on, read once, none where no other trains run
 * @param {(root: THREE.Object3D) => Promise<void>} [prepare] scene.js prepare(), to draw each person once while loading
 * @param {(event: {loaded: number, total: number}) => void} [onProgress] bytes of the people's model, for the loading screen
 */
export async function createPeople(scene, track, settings, prepare, onProgress) {
  const angles = createAngles(track);
  const [root, meta, ridership] = await Promise.all([GLB_URL, META_URL, RIDERSHIP_URL].map((url, i) =>
    i === 0 ? loadGltf(url, onProgress) : fetchAsset(url).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${url} answered ${r.status}`)))),
  ));
  // without the car loads every train has room for everyone, as before
  const load = await fetchAsset(LOAD_URL).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  // without them the platforms have riders only
  const [staffRoot, staffMeta] = await Promise.all([
    loadGltf(STAFF_GLB_URL),
    fetchAsset(STAFF_META_URL).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`answered ${r.status}`)))),
  ]).catch((error) => {
    console.warn('The platform staff did not load, so the platforms have riders only:', error.message);
    return [null, null];
  });
  const [red, benches, floors] = await Promise.all([PLATFORMS_URL, SEATS_URL, FLOORS_URL].map((url) =>
    fetchAsset(url).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`answered ${r.status}`)))).catch((error) => {
      console.warn(`${url} did not load, so the stations in it have fewer people or none:`, error.message);
      return { stations: {} };
    }),
  ));
  const variants = meta.people.map((info) => ({
    info,
    template: root.getObjectByName(info.name),
    scale: doorwayScale(info.height_m),
    clips: clipsOf(root, info),
  }));
  const riderKinds = variants.length;
  const looks = Array.from({ length: riderKinds }, (_, v) => v); // the staff come after the riders, and are never drawn as one
  const staffOf = new Map(); // role: the staff variants with it
  const held = {}; // what the staff carry, by kind
  for (const info of (staffRoot && staffMeta?.people) || []) {
    const template = staffRoot.getObjectByName(info.name);
    const clips = clipsOf(staffRoot, info);
    // one the file does not fully describe stays away, so the riders still come (a role without its clips, say)
    const usable = template?.getObjectByProperty('isSkinnedMesh', true) && info.clips?.walk?.speed_mps > 0 && clips.walk && clips.idle && STAFF_CLIPS[info.role]?.every((c) => clips[c]);
    if (!usable) {
      console.warn(`${STAFF_META_URL}: ${info.name} is left out, as the file lacks its body or clips`);
      continue;
    }
    staffOf.set(info.role, [...(staffOf.get(info.role) ?? []), variants.length]);
    variants.push({ info, template, scale: doorwayScale(info.height_m), clips, role: info.role });
  }
  for (const [kind, prop] of Object.entries((staffRoot && staffMeta?.props) || {})) held[kind] = staffRoot.getObjectByName(prop?.node);
  const canSit = (v) => Boolean(variants[v].clips.sit && variants[v].clips.sitphone);
  const upInView = lightPeople(root);
  if (staffRoot) lightPeople(staffRoot, upInView);
  const free = variants.map(() => []); // copies not in use, by variant
  const stations = track.stations
    .map((station, index) => routeStation(station, index))
    .flatMap((st) => [st, ownPlatform(st)])
    .filter((st) => st && ridership.stations[st.station.name]);
  /**
   * A station of the route with its platform and ways out in the route's frame (inRouteFrame), or null
   * where none are known. The route runs back where the Red north frame's order of its neighbours is reversed.
   */
  function routeStation(station, index) {
    const ref = red.stations[station.name];
    // the models' pieces carry s in the Red north frame: a route s back into it, for the floor rays
    const toRef = (sign) => (s) => refS(station) + sign * (s - station.s_center);
    const refS = (st) => red.stations[st?.name]?.s_center ?? (st === station ? st.s_center : undefined);
    const other = [track.stations[index + 1], track.stations[index - 1]].find((st) => Number.isFinite(refS(st)));
    const sign = other && Math.sign(other.s_center - station.s_center) !== Math.sign(refS(other) - refS(station)) ? -1 : 1;
    const twoFloors = station.name + LOWER_LEVEL in PLATFORMS;
    const place = twoFloors && sign < 0 ? station.name + LOWER_LEVEL : station.name;
    const platform = PLATFORMS[place] ?? ref?.platform;
    const exits = exitsAt(place, ref?.exits);
    const map = floors.stations[place];
    if (!platform || !exits?.length || !map) return null; // nowhere for people to come from, or to walk
    // only the player's trains stop here: nobody waits or gets off across a side platform, or where the others stop a floor
    // away or at another platform
    const oneTrack = platform.kind === 'side' || twoFloors || !stopsAcross(station, platform);
    /** What inRouteFrame gives, with the floor people walk on and only the exits they can walk to. */
    const onFloor = (back, on, sign) => {
      const floor = floorInRouteFrame(map, floors.cell, on, refS(station), station.s_center, sign);
      return { ...back, platform: { ...back.platform, kind: platform.kind, floor }, exits: openExits(back.exits, floor) };
    };
    const seatsFor = (on, sign) => seatsInRouteFrame(benches.stations[place] ?? [], on, refS(station), station.s_center, sign);
    if (station.reverse) {
      // the reversal station (SFO, track.js chainCenterlines): the train comes in on the same track the
      // other way, so the platform runs back along s, on the side the doors open going in (doors.js platformSideAt);
      // its riders are the ones it takes north after the reversal, so the ridership keeps its sides
      const asSide = { ...platform, kind: 'side' };
      const back = inRouteFrame(asSide, exits, refS(station), station.s_center, -1, station.platform_side);
      return { station, index, oneTrack, ...onFloor(back, asSide, -1), seats: seatsFor(asSide, -1), swap: false, toRef: toRef(-1), active: false, visit: 0, people: [], pending: [] };
    }
    const moved = inRouteFrame(platform, exits, refS(station), station.s_center, sign, station.platform_side);
    return { station, index, oneTrack, ...onFloor(moved, platform, sign), seats: seatsFor(platform, sign), toRef: toRef(sign), active: false, visit: 0, people: [], pending: [] };
  }

  /** Whether the trains the other way stop at the far edge of an island, its middle as far from their track as from ours. */
  function stopsAcross(station, platform) {
    if (!settings.otherTrack) return true;
    const { p, left } = frameAt(track, station.s_center);
    const at = p.clone().addScaledVector(left, (station.platform_side === 'right' ? -1 : 1) * 2 * platform.centre);
    return stopsBeside(settings.otherTrack, station.name, at.toArray());
  }

  /**
   * The platform across the tracks where some southbound trains end (OWN_PLATFORMS), as a station of its own that only those
   * trains use (leaveOnly), or null. Its near side is theirs, so the ridership's two directions trade sides (swap).
   * Known limit: only for a route running north. Going south the other trains run north, and none ends at such a platform.
   */
  function ownPlatform(st) {
    const own = OWN_PLATFORMS[st?.station.name];
    const map = floors.own?.[st?.station.name];
    if (!own || !map || st.toRef(1) < st.toRef(0)) return null;
    const { station, index, toRef } = st;
    const refCentre = toRef(station.s_center);
    const floor = floorInRouteFrame(map, floors.cell, own.platform, refCentre, station.s_center, 1);
    const moved = inRouteFrame(own.platform, own.exits, refCentre, station.s_center, 1, station.platform_side);
    return { station, index, leaveOnly: true, oneTrack: false, ...moved, platform: { ...own.platform, floor }, exits: openExits(moved.exits, floor), seats: [], swap: true,
      toRef, active: false, visit: 0, people: [], pending: [] };
  }

  escalatorWays.length = 0;
  const escalators = stations.flatMap((st) => st.exits.filter((exit) => exit.kind === 'escalator').map(({ s, l, down, rise }) => {
    const { p, left } = frameAt(track, s);
    const at = p.clone().addScaledVector(left, st.flip * l).addScaledVector(up, st.platform.top);
    escalatorWays.push({ at, down: Boolean(down) === rise > 0 }); // which way its steps run (escalatorSteps.js): toward the platform on one that brings people in
    return at;
  }));
  const coverMap = createCoverMap(track); // the sky a station's roof keeps off its platforms

  let placed = 0;
  let cameraUnknownSaid = false;
  let lastClock = null;
  let now = 0; // seconds of run clock since the people started
  let riders = null; // riders.js, once it is made: { standingFor, takeOn, leaverAt, wayFor }
  // The doorway's copies of the material not in use (throughDoor): lent to someone at the platform's edge and given back once
  // they are clear of the doorway again or let go, so there are only as many as are ever in doorways at once.
  const spareCopies = [];
  let copiesMade = 0;
  const lendCopy = (material) => {
    const i = spareCopies.findIndex((copy) => copy.userData.base === material);
    if (i >= 0) return spareCopies.splice(i, 1)[0];
    copiesMade += 1;
    return throughDoor(material);
  };

  /** A new copy of one of the people, with its clips bound to its bones ahead of time. */
  function copyOf(v) {
    const obj = cloneSkinned(variants[v].template);
    obj.scale.multiplyScalar(variants[v].scale);
    const mixer = new THREE.AnimationMixer(obj);
    for (const clip of Object.values(variants[v].clips)) mixer.clipAction(clip);
    // what the staff carry goes everywhere with them: the case lies open at the busker's feet, the rest as made
    for (const kind of HELD[variants[v].role] ?? []) {
      const thing = held[kind]?.clone();
      if (!thing) continue;
      if (kind === 'case') thing.position.z += CASE_AHEAD_M;
      obj.add(thing);
    }
    return { obj, body: obj.getObjectByProperty('isSkinnedMesh', true), variant: v, mixer, action: null, moved: movedOnly(obj), ...STEERING_SHAPE };
  }

  // Copies are made now, on the loading screen, and kept out of the scene while not in use.
  // Made when a train's doors opened, twenty people getting off at once took one long frame.
  for (const [v, pool] of free.entries()) for (let i = 0; i < (v < riderKinds ? Math.ceil(DETAIL.peopleMost * POOL_PER_PERSON) : STAFF_POOL); i++) pool.push(copyOf(v));
  if (prepare) {
    // Draw one of each once now, so the first to step off a train does not upload its body then.
    const shown = new THREE.Group();
    shown.add(...free.map((pool) => pool[0].obj));
    for (const pool of free) pool[0].body.castShadow = true; // so the shadow map's shader for a body is made now too
    // and one in a doorway (lightEveryone), so the first to board does not wait for its shader
    const doorway = free[0][1];
    if (doorway) {
      doorway.through = lendCopy(doorway.body.material);
      doorway.body.material = doorway.through;
      shown.add(doorway.obj);
    }
    scene.add(shown);
    await prepare(shown);
    for (const pool of free) pool[0].body.castShadow = false;
    if (doorway) giveBack(doorway);
    scene.remove(shown);
    shown.remove(...shown.children);
  }

  function acquire(st, v, random = st.random) {
    const person = free[v].pop() ?? copyOf(v);
    scene.add(person.obj);
    const pace = PACE[0] + (PACE[1] - PACE[0]) * random();
    Object.assign(person, { accum: 0, posed: false, route: [], h: 0, floor: st.floor, fit: st.platform, flip: st.flip, pace, door: null, exchange: null, spot: null, seat: null, late: false, exit: null, stays: null, decided: null, inLine: false, stoppedAt: 0, stepAt: Infinity, role: variants[v].role ?? null, pauseUntil: 0, pauseClip: 'idle', watched: false, going: [0, 0, 0], stuck: false, walkedOn: 0, walkTo: null, crowded: false, until: 0, after: null, stillS: NaN, stillAt: 0, steppedAt: -Infinity, setOffAt: -Infinity });
    Object.assign(person, STEERING_START);
    setGait(person, 'walk');
    st.people.push(person);
    placed += 1;
    return person;
  }

  function release(st, person) {
    giveBack(person);
    person.mixer.stopAllAction();
    person.action = null;
    scene.remove(person.obj);
    free[person.variant].push(person);
    st.people.splice(st.people.indexOf(person), 1);
    placed -= 1;
  }

  /** Play one of the person's clips, fading from the one before. */
  function play(person, clipName, phase = 0, speed = 1) {
    const clip = variants[person.variant].clips[clipName];
    const action = person.mixer.clipAction(clip);
    action.timeScale = speed;
    if (action === person.action) return;
    action.reset().play();
    action.time = phase * clip.duration;
    if (person.action) person.action.crossFadeTo(action, 0.3, false);
    person.action = action;
    // one step now, of no time: their first is due only when the clock runs on, and far off up to 0.2 s later, and till then
    // they would stand in the rest pose, arms out sideways
    if (!person.posed) person.mixer.update(0);
  }

  /** Stand and wait: the person's own idle, waiting or phone clip, turning to face wantYaw. */
  function stand(person, wantYaw) {
    person.wantYaw = wantYaw;
    play(person, person.clip, Math.random(), 0.9 + 0.2 * Math.random());
  }

  /** Walk or run at the person's pace from now on. */
  function setGait(person, gait) {
    person.gait = gait;
    const { info, scale } = variants[person.variant];
    person.speed = info.clips[gait].speed_mps * scale * person.pace; // a smaller body takes shorter strides
  }

  /** The meshes of the station model's pieces along this platform: nobody is placed before they are in the scene. */
  function stationMeshes(st) {
    const meshes = new Set();
    const [p0, p1] = [st.toRef(st.station.s_platform_start), st.toRef(st.station.s_platform_end)].sort((a, b) => a - b);
    scene.traverse((o) => {
      // underground stations name their pieces station_, the open-air ones platforms_
      if (/^(station|platforms)_/.test(o.name) && o.userData.s1 > p0 && o.userData.s0 < p1) o.traverse((m) => m.isMesh && meshes.add(m));
    });
    return [...meshes];
  }

  /** Put the person's model where they are: (s, l), h above the platform floor (below 0 on a way down), facing yaw. */
  function pose(person) {
    const { p, ahead, left } = frameAt(track, person.s);
    const mode = person.route[0]?.mode;
    const at = person.obj.position.copy(p).addScaledVector(left, person.flip * person.l);
    // standing on a moving escalator, on the tread drawn under them; walking up a stair or running up the steps, by the
    // standing steps
    const standing = mode === 'ride' && person.state !== 'running';
    if (!(standing && feetOnSteps(at, at.y + person.floor + stepsAfterFit(person.h, person.fit)))) {
      const h = mode === 'ride' || mode === 'climb' ? stepsAfterFit(stepUnder(person.h, mode), person.fit) : person.h;
      at.addScaledVector(up, person.floor + h);
    }
    const facing = ahead.applyAxisAngle(up, person.flip * person.yaw);
    person.obj.rotation.set(0, Math.atan2(facing.x, facing.z), 0); // the models face +Z
  }

  /** Whether somebody waiting at (s, l) would be in the way of the doors, or of those on their way to a stair or escalator. */
  function standsInWay(st, s, l) {
    return inDoorPath(st.platform, st.marks, s, l) || st.exits.some(({ approach }) => Math.hypot(approach.s - s, approach.l - l) < EXIT_CLEAR_M) ||
      st.cameraStands.some((stand) => Math.hypot(stand.s - s, stand.l - l) < CAMERA_CLEAR_M);
  }

  /** Whether nobody stands at (s, l), nor is on the way there. */
  function isClearOfOthers(st, s, l) {
    return st.people.every((p) => Math.hypot(p.s - s, p.l - l) >= SPACING_M && (!p.spot || Math.hypot(p.spot.s - s, p.spot.l - l) >= SPACING_M));
  }

  /** Whether a new spot is on the platform and clear of everyone, and of where arrivals are heading. */
  function isFree(st, s, l) {
    return isWaitingSpot(st.platform, st.station, s, l) && !standsInWay(st, s, l) && isClearOfOthers(st, s, l);
  }

  /** Someone from the first crowd, standing at their spot or on their seat. */
  function spawnWaiting(st, spot) {
    const person = acquire(st, spot.variant);
    Object.assign(person, { s: spot.s, l: spot.l, side: spot.side, clip: spot.clip, state: 'waiting', seat: spot.seat ?? null, yaw: spot.seat ? spot.yaw : towardTrack(spot.side) + spot.facing });
    person.wantYaw = person.yaw;
    play(person, spot.clip, spot.phase, 0.9 + 0.2 * spot.phase);
    pose(person);
    // At a trip's first station the doors are open before the crowd is all placed: the train is theirs too.
    const open = st.exchanges.find((x) => x.side === person.side && !x.closed);
    if (open) meetTrain(st, open, person);
  }

  /** Someone new on a route from start ({ s, l, u } with u above the floor); null before the floor is known. */
  function enter(st, side, start, route, state, gait = 'walk', variant = null, random = st.random) {
    if (st.floor === null) return null;
    const person = acquire(st, variant ?? strangerAt(st.people, start.s, start.l, looks, random, pathPoints(start, route)), random);
    Object.assign(person, { s: start.s, l: start.l, h: start.u, side, clip: pickClip(random), state, route });
    person.yaw = person.wantYaw = Math.atan2(route[0].l - start.l, route[0].s - start.s);
    setGait(person, gait);
    pose(person);
    // coming down a stair, one who would appear in sight starts further back, up the last steps or along the level
    if (start.u) for (const p of onward(route[0], start)) {
      if (!inPicture(person)) break;
      person.route.unshift({ s: person.s, l: person.l, u: person.h, mode: p.mode });
      Object.assign(person, { s: p.s, l: p.l, h: p.u });
      pose(person);
    }
    // one coming in where someone still stands waits out of sight until there is room; staff come as a pair
    if ((state === 'arriving' || state === 'running') && standsIn(st, person)) {
      release(st, person);
      return null;
    }
    return person;
  }

  /** Whether someone else stands within a step of where a person is, on about the same level. */
  function standsIn(st, person) {
    return st.people.some((o) => o !== person && Math.abs(o.h - person.h) < ENTRY_HEIGHT_M && (o.s - person.s) ** 2 + (o.l - person.l) ** 2 < ENTRY_ROOM_M ** 2);
  }

  /**
   * A rider comes down a stair or escalator and heads for a spot near a door mark. False if they could not come in yet:
   * still looking for a spot, or someone still standing where they would appear, when they try again shortly.
   */
  function arrive(st, side, dt) {
    if (!st.exits.length) return true;
    // a look that no one near the spot has: picked at the stair foot, they walked up beside their copy. Nor
    // anyone near the way there: in a busy crowd every look stands somewhere along a long way, so a few spots are tried
    // and the first that leaves a look free is taken, else the one that leaves the most room. One spot is tried
    // a frame, the best kept between frames: six ways found in one frame took 12 ms at Embarcadero.
    st.seek ??= { near: null, far: null };
    const seek = (st.seek[side] ??= { tries: 0, best: null, waitS: 0 });
    seek.waitS -= dt;
    if (seek.waitS > 0) return false;
    if (seek.tries < SPOT_TRIES && !(seek.best?.room >= 1)) {
      seek.tries += 1;
      const spot = spotNearMark(st.platform, side, st.marks[side], (s, l) => isFree(st, s, l), st.random);
      if (spot) {
        const ways = exitsFor(st.exits, 'in');
        const { start, route } = entryRoute(ways[Math.floor(st.random() * ways.length)], spot, st.platform.floor);
        const room = Math.max(...[...lookRoom(st.people, spot.s, spot.l, looks, pathPoints(start, route)).values()].map((r) => Math.min(r.at, r.way)));
        if (!seek.best || room > seek.best.room) seek.best = { spot, start, route, room };
        if (seek.tries < SPOT_TRIES && seek.best.room < 1) return false;
      } else seek.tries = SPOT_TRIES;
    }
    const { best } = seek;
    if (!best || !isFree(st, best.spot.s, best.spot.l)) { // none found, or taken while they looked: they look again
      st.seek[side] = null;
      return !best;
    }
    const { spot, start, route } = best;
    const person = enter(st, side, start, route, 'arriving', 'walk', strangerAt(st.people, spot.s, spot.l, looks, st.random, pathPoints(start, route)));
    if (!person) {
      seek.waitS = SPOT_WAIT_S;
      return false;
    }
    st.seek[side] = null;
    person.spot = spot;
    return true;
  }

  /** Find the station's pieces, or put the next few of the first crowd on the platform, with the train at s. */
  function placePeople(st, s) {
    if (!st.pending.length && st.floor !== null) {
      if (st.staff) placeStaff(st);
      return;
    }
    if (!st.floors?.length) {
      // The station model may still be loading (or not built yet): look for it at most once a second.
      if (performance.now() < st.nextScan) return;
      st.floors = stationMeshes(st);
      st.nextScan = performance.now() + 1000;
      return;
    }
    // no ray down to find it: the first one built search trees for the station's pieces, 8 ms in one frame
    st.floor = st.platform.top;
    const most = s < st.station.s_platform_start ? SPAWNS_PER_FRAME.ahead : SPAWNS_PER_FRAME.here;
    for (let i = 0; i < most && st.pending.length && placed < DETAIL.peopleMost; i++) spawnWaiting(st, st.pending.pop());
  }

  function activate(st, run) {
    st.visit += 1;
    st.random = seededRandom(st.index * 7919 + st.visit);
    // the cars' loads draw from their own stream, so they change nothing of where people stand or walk
    st.loadRandom = seededRandom((st.index * 7919 + st.visit) ^ 0x5bd1e995);
    // and the doors' openings from theirs: drawn from the stream every frame draws on, who got off, how soon, and whether one
    // ran for the train came out differently at each frame rate
    st.openRandom = seededRandom((st.index * 7919 + st.visit) ^ 0x2c1b3c6d);
    // The time now picks the hour of BART's ridership, as for the riders in the cars (riders.js): the far end is over an
    // hour from the departure. Each visit varies by a fifth either way.
    const [hh, mm] = settings.timeOfDay().split(':').map(Number);
    st.hours = run.timeOfDayS == null ? hh + (mm || 0) / 60 : (run.timeOfDayS / 3600) % 24;
    st.spread = 0.8 + 0.4 * st.random();
    const both = st.leaveOnly ? { near: 0, far: 0 } : crowdAt(ridership.stations[st.station.name], st.hours);
    // 'near' is the player's direction: southbound riders on a route running back; nobody waits for a track that is not here
    const mean = { near: st.swap ? both.far : both.near, far: st.oneTrack ? 0 : st.swap ? both.near : both.far };
    const thin = Math.min(1, (MAX_CROWD * DETAIL.people) / ((mean.near + mean.far) * st.spread || 1));
    const counts = { near: Math.round(mean.near * st.spread * thin), far: Math.round(mean.far * st.spread * thin) };
    // The door marks: where the player's train's doors stop on each side (whole cars back from the head end, track.js stopPoint).
    const { s_platform_start: p0, s_platform_end: p1 } = st.station;
    const near = doorOffsets(CAR.count).map((d) => track.stopPoint(st.station) - d).filter((s) => s > p0 && s < p1);
    st.marks = { near, far: near.map((s) => p0 + p1 - s) };
    // where the Outside view stands beside the end cars of the player's train; l is the people's, toward the platform as the view's
    const front = track.stopPoint(st.station);
    st.cameraStands = st.leaveOnly ? [] : outsideStands(st.station.name, undefined, p1 - front).flatMap(([inM, l, frontOnly]) => (frontOnly ? [front - inM] : [front - inM, front - TRAIN.lengthM + inM]).map((s) => ({ s, l, room: CAMERA_ROOM_M })));
    // and where Trackside's other angles stand on the platform
    const angled = st.leaveOnly ? [] : ['beside', 'behind'].map((kind) => angles.standing(kind, front, TRAIN.lengthM)).filter((place) => place?.platform);
    st.cameraStands.push(...angled.map(({ s, at }) => ({ s, l: Math.abs(at[1]), room: CAMERA_ROOM_M })));
    keepLensClear(st.platform.floor, st.cameraStands);
    if (!st.leaveOnly) planStaff(st);
    const placed = placeCrowd(st.platform, st.station, counts, st.random, (s, l) => standsInWay(st, s, l), { marks: st.marks, exitsS: st.exits.map((exit) => exit.approach.s) });
    const seated = seatCrowd(placed, st.seats.filter((seat) => facesFloor(st.platform.floor, seat)), st.random);
    Object.assign(st, { active: true, pending: dealLooks(seated, looks, canSit, st.random), floors: null, floor: null,
      events: new Set(), exchanges: [], shut: [], nextScan: undefined, playerDoors: false, seek: null });
  }

  /**
   * The floor where the Outside or Trackside view stands is marked taken for this visit, as if something stood there,
   * so walks are planned round it: at Embarcadero the way between a column and the spot past the train's front
   * passed half a metre from the lens once the crowds grew. Each visit starts from the floor as built.
   */
  function keepLensClear(floor, stands) {
    floor.bare ??= floor.free.slice();
    floor.free.set(floor.bare);
    for (const stand of stands) {
      const taken = stand.taken ?? LENS_TAKEN_M; // a busker and their things take more
      const reach = Math.ceil(taken / floor.cell);
      const i0 = Math.floor((stand.s - floor.s0) / floor.cell);
      const j0 = Math.floor((stand.l - floor.l0) / floor.cell);
      for (let j = Math.max(0, j0 - reach); j <= Math.min(floor.nl - 1, j0 + reach); j++) {
        for (let i = Math.max(0, i0 - reach); i <= Math.min(floor.ns - 1, i0 + reach); i++) {
          const s = floor.s0 + (i + 0.5) * floor.cell;
          const l = floor.l0 + (j + 0.5) * floor.cell;
          if (Math.hypot(s - stand.s, l - stand.l) < taken) floor.free[j * floor.ns + i] = 0;
        }
      }
    }
  }

  /**
   * Who of the staff is here this visit (peopleStaff.js visitStaff), from a random stream of their own: the
   * busker's spot, its floor marked taken before the riders are placed, and when the walkers come down a stair.
   */
  function planStaff(st) {
    const random = seededRandom((st.index * 7919 + st.visit) ^ 0x2545f491);
    const there = visitStaff(st.station.name, random).filter((role) => staffOf.has(role));
    const spot = there.includes('busker') ? buskerSpot(st.platform, st.station, st.exits, st.cameraStands) : null;
    // marked with the camera stands: each marking starts from the floor as built
    if (spot) keepLensClear(st.platform.floor, [...st.cameraStands, { ...spot, taken: BUSKER_TAKEN_M }]);
    // each comes down when it is time, a pair one behind the other, by the same stair and the same way
    const ins = exitsFor(st.exits, 'in');
    const outs = exitsFor(st.exits, 'out');
    const walkers = !ins.length || !outs.length ? [] : there.filter((role) => role !== 'busker').flatMap((role) => {
      const at = now + between(STAFF_IN_S, random);
      const down = ins[Math.floor(random() * ins.length)];
      const group = { role, in: down, ...fromStair(passWay(st.platform, st.station, random), down, outs), pair: {} };
      return staffOf.get(role).map((v, k) => ({ ...group, v, k, at: at + k * PAIR.afterS }));
    }).sort((a, b) => a.at - b.at);
    st.staff = { random, busker: spot, walkers };
  }

  /** The busker takes their seat once the riders are all placed, and the walkers come down a stair when it is time. */
  function placeStaff(st) {
    const plan = st.staff;
    if (plan.busker && placed < DETAIL.peopleMost) { // the staff count in the crowd's budget
      const person = acquire(st, staffOf.get('busker')[0], plan.random);
      Object.assign(person, { s: plan.busker.s, l: plan.busker.l, side: 'near', clip: 'play', state: 'busking', yaw: towardTrack('near') });
      person.wantYaw = person.yaw;
      play(person, 'play', plan.random());
      pose(person);
      plan.busker = null;
    }
    // one who would go over the crowd's budget waits for room
    while (plan.walkers.length && now >= plan.walkers[0].at && placed < DETAIL.peopleMost) walkOn(st, plan.walkers.shift(), plan);
  }

  /**
   * One of the staff comes down a stair, walks the platform's middle to near one end, then near the other, and goes
   * up a stair; the second of a pair a step beside the first. A cleaner stops with the cart at each end.
   */
  function walkOn(st, { role, v, k, way, in: down, out: up, pair }, plan) {
    const { floor } = st.platform;
    if (!way.length) return;
    // the second of a pair a step toward the middle, where there is floor for it
    const inward = Math.sign(st.platform.centre - way[0].l) || 1;
    const points = way.map((p) => {
      const beside = { s: p.s, l: p.l + inward * k * PAIR.besideM };
      return isFreeFloor(floor, beside.s, beside.l) ? beside : p;
    });
    const stop = () => (role === 'cleaner' ? between(CLEANER_STOP_S, plan.random) : 0);
    const { start, route } = entryRoute(down, points[0], floor);
    Object.assign(route.at(-1), { pause: stop(), keep: true });
    const along = points.slice(1).flatMap((p, i) => walkLegs(floor, points[i], p).map((leg, j, legs) => (j === legs.length - 1 ? { ...leg, keep: true } : leg)));
    if (along.length) along.at(-1).pause = stop();
    const out = exitRoute(up, points.at(-1), floor);
    const person = enter(st, 'near', start, [...route, ...along, ...out, ...onward(...out.slice(-2))], 'patrolling', 'walk', v, plan.random);
    if (!person) return;
    pair.pace ??= person.pace * variants[person.variant].scale * variants[person.variant].info.clips.walk.speed_mps; // a pair walk together, in step
    person.pace = pair.pace / (variants[v].scale * variants[v].info.clips.walk.speed_mps);
    setGait(person, 'walk');
  }

  /** Take a station's people away, a few each frame: call it until the station is no longer active. */
  function deactivate(st) {
    for (let i = 0; i < RELEASES_PER_FRAME && st.people.length; i++) release(st, st.people.at(-1));
    const active = st.people.length > 0;
    Object.assign(st, { active, leaving: active, pending: [], floors: null, exchanges: [], shut: [], owed: null, seek: null });
  }

  /**
   * Doors open on one side of a train. Riders for it near a door line up beside it; the people
   * getting off (how many: the ridership) come out first, one per stream at a time. again: the doors were opened at
   * this stop before (closed in Manual and opened once more), so those getting off are out already.
   * isOpen, isHere: whether the doors are still open, and whether the train still stands here.
   */
  function doorsOpened(st, side, doorsS, isOpen, isHere, train, again = false) {
    const bound = st.swap ? (side === 'near' ? 'far' : 'near') : side; // near: East Bay-bound, rider_load's north
    const { boardShare, alighting } = trainExchange(ridership.stations[st.station.name], st.hours, bound, train);
    const fits = carsFit(st, bound === 'near' ? 'north' : 'south', train?.cars ?? CAR.count, alighting);
    const doors = doorsS.map((s, k) => ({ s, fit: fits[Math.floor((k * fits.length) / doorsS.length)] }))
      .filter(({ s }) => s > st.station.s_platform_start + 1 && s < st.station.s_platform_end - 1)
      .map(({ s, fit }) => ({ s, fit, boarded: 0, out: 0, queue: { [-1]: [], [1]: [] }, turn: 1, next: now + LEAVES_OPEN_S - UP_THE_AISLE_S + FIRST_OUT_S * st.openRandom() }));
    if (!doors.length) return;
    const underLens = (d) => side === 'near' && st.cameraStands.some((stand) => Math.abs(stand.s - d.s) < LENS_DOOR_M);
    const used = doors.some((d) => !underLens(d)) ? doors.filter((d) => !underLens(d)) : doors;
    const off = Math.min(Math.round(alighting * (0.6 + 0.8 * st.openRandom())), st.leaveOnly ? MOST_ACROSS : Infinity);
    for (let k = again ? 0 : off; k > 0; k--) used[Math.floor(st.openRandom() * used.length)].out += 1;
    const late = !st.leaveOnly && st.openRandom() < LATE_SHARE ? now + LATE_AFTER_S[0] + (LATE_AFTER_S[1] - LATE_AFTER_S[0]) * st.openRandom() : null;
    // the nearest to a door line up first, so nobody has to walk past people already in the line
    const toDoor = (p) => Math.min(...doors.map((d) => Math.abs(d.s - p.s)));
    const riders = st.people.filter((p) => p.state === 'waiting' && p.side === side).map((p) => [toDoor(p), p]);
    st.marks[side] = doors.map((d) => d.s); // this train may stand a little off the marks
    for (const p of st.people) {
      // on the platform floor and out of the doors' way: not on a stair, nor in front of a door
      if (p.role !== 'police' || p.state !== 'patrolling' || p.watched || Math.abs(p.h) >= ON_FLOOR_M || inDoorPath(st.platform, st.marks, p.s, p.l)) continue;
      Object.assign(p, { watched: true, pauseUntil: now + between(WATCH_S, st.staff.random), pauseClip: 'look' });
    }
    const toMeet = riders.sort((a, b) => a[0] - b[0]).map(([, person]) => person);
    st.exchanges.push({ side, doors, used, isOpen, isHere, boardShare, late, toMeet, closed: false });
  }

  /** A waiting rider and a train with its doors open: they line up for it, or make way for the people getting off. */
  function meetTrain(st, exchange, person) {
    if (person.decided !== exchange) join(st, exchange, person); // deciding on the way (decide), they said no already
    // whoever waits for another train makes way for the people getting off, and steps out of the front of a door's
    // lines for those getting on: at Civic Center one stood at the open door the whole stop
    if (person.state !== 'waiting' || person.seat) return;
    if (!inDoorPath(st.platform, st.marks, person.s, person.l) && !inDoorLine(st.platform, st.marks, person.s, person.l)) return;
    person.stays = exchange;
    backToWaiting(st, person);
  }

  /** The next few riders decide about a train whose doors have opened: first those waiting, the nearest to a door in front. */
  function meetNext(st, exchange, dt) {
    let left = Math.ceil(DECIDE_PER_S * dt);
    while (left > 0 && exchange.toMeet.length) {
      const person = exchange.toMeet.shift();
      if (person.state !== 'waiting') continue;
      meetTrain(st, exchange, person);
      left -= 1;
    }
    for (const person of st.people) if (left > 0 && decide(st, exchange, person)) left -= 1;
  }

  /**
   * Someone on their way to wait, on the platform floor, while a train on their side stands with its doors open, decides
   * about it at once: if it is theirs they go straight for its nearest door, else on to their spot, clear of the doors.
   * Deciding at the spot, they walked on past the open doors first, and back. Returns whether they decided now.
   */
  function decide(st, exchange, person) {
    if (person.state !== 'arriving' || person.side !== exchange.side || !person.spot || Math.abs(person.h) >= ON_FLOOR_M) return false;
    if (person.decided === exchange || person.stays === exchange) return false;
    person.decided = exchange;
    join(st, exchange, person);
    if (person.state === 'arriving') person.route = pastOpenDoors(st.platform, person.side, person, person.spot);
    return true;
  }

  /** A waiting rider decides whether this train is theirs; if it is, they line up beside the nearest door. */
  function join(st, exchange, person) {
    if (st.random() >= exchange.boardShare) return;
    let s = nearestDoor(exchange.used.map((d) => d.s), person.s, DOOR_REACH_M);
    if (s === null) return;
    const up = person.seat && leaveSeat(person.seat);
    const from = up ?? person;
    const placeIn = (at, sign) => queueSpot(st.platform, exchange.side, at, sign, exchange.doors.find((d) => d.s === at).queue[sign].length);
    const lineFor = (at, sign) => toQueue(st.platform, exchange.side, from, placeIn(at, sign));
    // the side of the door they come from, unless their place in that line would be at a camera stand
    const atLens = (at, sign) => {
      const place = placeIn(at, sign);
      return st.cameraStands.some((stand) => Math.hypot(stand.s - place.s, stand.l - place.l) < CAMERA_CLEAR_M);
    };
    const sideOf = (at, from) => [from < at ? -1 : 1, from < at ? 1 : -1].find((sign) => !atLens(at, sign)) ?? 0;
    let sign = sideOf(s, person.s);
    if (!sign) return;
    let route = lineFor(s, sign);
    // from behind a wall or a stair they come out at its corner first, and take the open door nearest there: at
    // Montgomery the door nearest where they stood was 8 m back along the edge, past another open door
    const out = route.length > 1 ? nearestDoor(exchange.used.map((d) => d.s), route[0].s, DOOR_REACH_M) : null;
    if (out !== null && out !== s) {
      const other = sideOf(out, route[0].s);
      if (other) {
        [s, sign] = [out, other];
        route = lineFor(s, sign);
      }
    }
    // a way that passes an open door on the way to the line (round the end of a bench): the nearest door they
    // reach without passing one, if there is one. To pass a door is to be more than half its clear width out on one
    // side of its middle and later as far out on the other, as test 5 of peopleDoors.test.js has it: within that
    // width they are in front of it, as rounding a stair's end beside the door they join
    // Only where they see the door: inside a stair's walls they are not passing it, and coming out of one beyond a door
    // they line up on that side of it rather than across in front of it (Montgomery)
    const passes = (way) => exchange.doors.some(({ s: d }) => {
      const front = queueSpot(st.platform, exchange.side, d, 0, 0);
      let side = 0;
      for (const a of [from, ...way]) {
        const off = a.s - d;
        if (Math.abs(off) <= DOOR_CLEAR_M / 2) continue;
        if (side && Math.sign(off) !== side && isLineFree(st.platform.floor, a, front)) return true;
        side = Math.sign(off);
      }
      return false;
    });
    if (passes(route)) {
      // first the line on the other side of the same door: out of a stair's mouth just past a door they line up on the
      // stair's side of it, not across in front of it. Trying only the other doors, they went back to the one they stood
      // nearest, and on their way out of the stair passed this one (Montgomery)
      const back = atLens(s, -sign) ? 0 : -sign;
      const others = exchange.used.map((d) => d.s).filter((d) => d !== s && Math.abs(d - from.s) <= DOOR_REACH_M);
      const tries = [[s, back], ...others.sort((a, b) => Math.abs(a - from.s) - Math.abs(b - from.s)).map((at) => [at, sideOf(at, from.s)])];
      for (const [at, k] of tries) {
        const way = k ? lineFor(at, k) : null;
        if (!way || passes(way)) continue;
        [s, sign, route] = [at, k, way];
        break;
      }
    }
    const door = exchange.doors.find((d) => d.s === s);
    const line = lineWithoutTwin(door.queue, sign, person.variant, (k) => !atLens(s, k) && !passes(lineFor(s, k)));
    if (!line) return;
    if (line !== sign) [sign, route] = [line, lineFor(s, line)];
    door.queue[sign].push(person);
    Object.assign(person, { state: 'queueing', door, sign, exchange, spot: null, linePlace: null });
    person.route = route;
    if (!up) return;
    person.route.unshift(up);
    Object.assign(person, { seat: null, clip: pickClip(st.random) }); // on their feet from now on
  }

  /** Someone in a door's line walks to their place in it, as it now stands. */
  function moveUp(st, person) {
    person.stepAt = Infinity;
    const rank = person.door.queue[person.sign].indexOf(person);
    if (rank < 0) return;
    person.state = 'queueing';
    person.route = walkLegs(st.platform.floor, person, queueSpot(st.platform, person.exchange.side, person.door.s, person.sign, rank));
  }

  /** Let people through the doors: everyone getting off first, then the queues from both sides in turn. */
  function serve(st, exchange) {
    for (const door of exchange.doors) {
      if (now < door.next) continue;
      if (door.out > 0) {
        door.out -= 1;
        door.next = now + SECONDS_PER_PERSON;
        if (placed >= DETAIL.peopleMost || !st.exits.length) continue;
        const exit = nearestExit(exitsFor(st.exits, 'out'), st.platform.floor, queueSpot(st.platform, exchange.side, door.s, 1, 0));
        const person = getOff(st, exchange.side, door.s, st.random() < 0.5 ? -1 : 1, exit);
        if (person) person.exit = exit;
        continue;
      }
      door.turn = -door.turn;
      const queue = door.queue[door.turn][0]?.state === 'queued' ? door.queue[door.turn] : door.queue[-door.turn];
      // one who has just walked up stands a moment first: walking, standing and walking again inside a second reads as a
      // glitch
      if (queue[0]?.state !== 'queued' || now - queue[0].stoppedAt < WAIT_S || isFull(door) || comingOut(st.platform, exchange.side, door.s, st.people)) continue;
      door.boarded += 1;
      const person = queue.shift();
      const route = boardRoute(st.platform, exchange.side, door.s, person.sign, eyeNear(st, door.s));
      // from a queue beside a wall's corner the straight way to the doorway cut through it (SFO): round it first
      if (!isLineFree(st.platform.floor, person, route[0])) route.unshift(...walkLegs(st.platform.floor, person, route[0]).slice(0, -1));
      Object.assign(person, { state: 'boarding', route });
      let last = now;
      queue.forEach((next, rank) => {
        if (next.state === 'queued') {
          const drawn = now + STEP_UP_S[0] + (STEP_UP_S[1] - STEP_UP_S[0]) * st.random() + rank * STEP_GAP_S;
          last = next.stepAt = Math.max(drawn, last + STEP_LEAST_S);
        } else moveUp(st, next);
      });
      door.next = now + SECONDS_PER_PERSON;
    }
    if (exchange.late !== null && now >= exchange.late && placed < DETAIL.peopleMost && st.exits.length) {
      exchange.late = null;
      const door = exchange.used[Math.floor(st.random() * exchange.used.length)];
      const sign = st.random() < 0.5 ? -1 : 1;
      const [toDoor] = boardRoute(st.platform, exchange.side, door.s, sign);
      const { floor } = st.platform;
      const before = queueSpot(st.platform, exchange.side, door.s, sign, 0); // the free floor in front of the door
      const { start, route } = entryRoute(nearestExit(exitsFor(st.exits, 'in'), floor, before), before, floor);
      route.push(toDoor);
      const runner = enter(st, exchange.side, start, route, 'running', route.length > 1 ? 'run' : 'walk'); // the last leg is walked (step)
      if (runner) Object.assign(runner, { door, sign, exchange, late: true });
    }
  }

  /**
   * The share of those wanting each car of a train who fit in it, front car first: its room (the full load less
   * the riders it brings from the last station, that car fuller or emptier than the train's average, plus those
   * getting off) over its boarders (the load it leaves with less the load it brought, plus those getting off).
   * A share, so it holds however thinly the platform's crowd is drawn. All fit where the loads are unknown.
   */
  function carsFit(st, way, cars, alighting) {
    const at = load ? load.stations.indexOf(st.station.name) : -1;
    const from = at < 0 ? undefined : load.stations[way === 'north' ? at - 1 : at + 1];
    if (!from) return [1];
    const brought = legLoad(load, from, way, st.hours);
    const off = alighting / cars;
    const boarders = Math.max(0, legLoad(load, st.station.name, way, st.hours) - brought) + off;
    return Array.from({ length: cars }, () => {
      const room = FULL_PER_CAR - brought * carSpread(st.loadRandom) + off;
      return boarders > 0 ? Math.min(1, Math.max(0, room / boarders)) : 1;
    });
  }

  /** Whether a door's car has taken its share of those in the door's lines (carsFit): the rest wait for the next train. */
  const isFull = (door) => door.boarded >= Math.round(door.fit * (door.boarded + door.queue[-1].length + door.queue[1].length));

  /** The doors have shut: whoever had not reached them waits for the next train. */
  function doorsShut(st, exchange) {
    exchange.closed = true;
    for (const person of [...st.people]) {
      if (person.exchange !== exchange) continue;
      const inDoorway = person.state === 'boarding' && person.route.length < 3; // past the threshold (boardRoute's first point)
      // left by a full car, a line keeps its place for the next train
      if (person.state === 'queued' && isFull(person.door)) leftBehind(st, person);
      else if (['queueing', 'queued', 'boarding'].includes(person.state) && !inDoorway) backToWaiting(st, person);
    }
  }

  /**
   * The train has gone. Whoever was still in it or in its doorways left with it: after a hidden tab or a very slow frame
   * they were behind the clock, and would finish their walk over the open track.
   */
  function trainGone(st, { side }) {
    for (const person of [...st.people]) {
      if (person.side !== side || !IN_DOORWAYS.has(person.state)) continue;
      if (pastEdge(st.platform, side, person.l) > 0) release(st, person);
      else if (person.state === 'boarding') backToWaiting(st, person);
    }
  }

  /** One left in a full car's line waits where they stand. */
  function leftBehind(st, person) {
    // linePlace: where in the line they stood, so stepping aside for walkers (backToWaiting) cannot walk them off it
    Object.assign(person, { state: 'waiting', exchange: null, door: null, spot: null, stepAt: Infinity, linePlace: person.s });
    stand(person, towardTrack(person.side) + pickFacing(st.random, true)); // seeded, so a stop plays the same each time
  }

  /**
   * Someone walks to a free spot near where they stand to wait for a train; while a train on their side has its doors
   * open, not to the front of a door's lines, where its riders line up.
   */
  function backToWaiting(st, person, random = st.random) {
    const open = st.exchanges.some((x) => x.side === person.side && !x.closed);
    const clear = (s, l) => isFree(st, s, l) && !(open && inDoorLine(st.platform, st.marks, s, l));
    // with no room near their spot, the nearest open floor that is out of the doors' and the stairs' way
    const room = (s, l) => isStandingSpot(st.platform, st.station, s, l) && !standsInWay(st, s, l) && isClearOfOthers(st, s, l) && !inDoorLine(st.platform, st.marks, s, l);
    // and if they can, not next to their copy, standing or on the way: stepping aside they ended beside it (Embarcadero);
    // out of the doors' way comes first
    const twin = (s, l) => st.people.some((o) => o !== person && o.variant === person.variant && nearestOnWay(o, s, l) < TWIN_STEP_M);
    const apart = (ok) => (s, l) => ok(s, l) && !twin(s, l);
    const mark = [person.linePlace ?? person.s];
    const spot = spotNearMark(st.platform, person.side, mark, apart(clear), random) ?? spotNearMark(st.platform, person.side, mark, clear, random) ??
      (open ? nearestFreeSpot(st.platform, person.side, person.s, person.l, apart(room)) ?? nearestFreeSpot(st.platform, person.side, person.s, person.l, room) : null) ?? { s: person.s, l: person.l };
    Object.assign(person, { state: 'arriving', exchange: null, door: null, spot, route: walkLegs(st.platform.floor, person, spot) });
    setGait(person, 'walk');
  }

  /** How near someone is, or will come on their way, to (s, l). */
  function nearestOnWay(o, s, l) {
    const points = o.route?.length ? [o, ...pathPoints(o, o.route)] : [o.spot ?? o];
    return Math.min(...points.map((p) => Math.hypot(p.s - s, p.l - l)));
  }

  /** What a person does on reaching the end of their route. */
  function arrived(st, person) {
    switch (person.state) {
      case 'arriving': {
        Object.assign(person, { state: 'waiting', spot: null });
        stand(person, towardTrack(person.side) + pickFacing(person.role ? st.staff.random : st.random));
        const open = st.exchanges.find((x) => x.side === person.side && !x.closed);
        if (open && person.stays !== open) meetTrain(st, open, person);
        break;
      }
      case 'queueing':
        person.state = 'queued';
        person.stoppedAt = now; // they stand a moment before they go in (serve)
        stand(person, Math.atan2((person.side === 'near' ? -1 : 1) * 0.6, -person.sign)); // toward the door, half turned to the track
        break;
      case 'running':
        if (!person.exchange.closed) {
          Object.assign(person, { state: 'boarding', route: boardRoute(st.platform, person.side, person.door.s, person.sign, eyeNear(st, person.door.s)).slice(1) });
        } else {
          Object.assign(person, { state: 'missed', until: now + MISSED_WAIT_S, clip: 'wait' });
          stand(person, towardTrack(person.side));
        }
        break;
      default: // boarding and alighting: now inside the car, or up the stairs, out of sight
        if (person.state === 'boarding' && riders && inPicture(person) && settle(st, person)) break;
        release(st, person);
    }
  }

  /**
   * Who, if anyone, a step from `was` takes a walker further into: someone standing within STANDING_CLEAR_M of them, or across
   * the flow out of the train within SQUEEZE_M: one getting off and one walking or running any other way. The look-ahead
   * (peopleOrca.js) keeps those two apart, but what comes after it can bring them together: a step behind where they
   * face is dropped, and a step round those standing is added. At Downtown Berkeley one getting off walked through a
   * passenger running for the train that way.
   */
  function intoSomebody(st, person, was, squeezing = false) {
    const off = person.state === 'alighting';
    for (const o of st.people) {
      // standing: waiting, busking, or held in a line at a stair; one in their own line is waited for instead
      if (o === person || Math.abs(o.h) >= ON_FLOOR_M || (o.exit && o.exit === person.exit)) continue;
      // one crossing a stair's line who has been held up goes through its gaps, as the steering keeps them clear of it
      const standing = o.state === 'waiting' || o.state === 'busking' || (o.inLine && !(squeezing && !off));
      const crossing = (o.state === 'alighting') !== off && o.state !== 'boarding'; // those boarding crowd into the doors
      if (!standing && !crossing) continue;
      const clear = standing ? STANDING_CLEAR_M : SQUEEZE_M;
      const gap = (o.s - person.s) ** 2 + (o.l - person.l) ** 2;
      if (gap < clear ** 2 && gap < (o.s - was.s) ** 2 + (o.l - was.l) ** 2) return o;
    }
    return null;
  }

  /**
   * A step into somebody keeps only its part round them: two already nearer than SQUEEZE_M, each with the way on past the
   * other, were each stopped by every step that leaned a few mm toward the other, and stood face to face for good.
   * A step square to the line between them takes them apart; if it takes them into anyone else, they stay where they were.
   */
  function roundSomebody(st, person, was, squeezing, o) {
    const ts = o.s - was.s;
    const tl = o.l - was.l;
    const d2 = ts * ts + tl * tl;
    const ms = person.s - was.s;
    const ml = person.l - was.l;
    const along = d2 > 0 ? (ms * ts + ml * tl) / d2 : 0;
    person.s = was.s + ms - along * ts;
    person.l = was.l + ml - along * tl;
    if (!isFreeFloor(st.platform.floor, person.s, person.l) || intoSomebody(st, person, was, squeezing)) Object.assign(person, was);
  }

  /** Keep one getting off and one walking any other way SQUEEZE_M apart, or as far as they were, by sliding round. */
  function goRound(st, person, was) {
    const off = person.state === 'alighting';
    for (const o of st.people) {
      if (o === person || Math.abs(o.h) >= ON_FLOOR_M || (o.state === 'alighting') === off || !PASSERS.has(o.state)) continue;
      const clear = Math.min(SQUEEZE_M, Math.hypot(was.s - o.s, was.l - o.l));
      const gap = Math.hypot(person.s - o.s, person.l - o.l);
      if (gap >= clear || gap === 0) continue;
      person.s = o.s + ((person.s - o.s) * clear) / gap;
      person.l = o.l + ((person.l - o.l) * clear) / gap;
    }
  }

  /**
   * A corner of a walk planned inside a camera stand's room moves out to the room's edge: at Embarcadero
   * the walk round a column past the train's front turned 0.33 m from where the Trackside view stands. The free place
   * straight out is taken, else the nearest a little further round each way.
   */
  function clearOfLens(st, leg) {
    for (const stand of st.cameraStands) {
      const gs = leg.s - stand.s;
      const gl = leg.l - stand.l;
      const gap = Math.sqrt(gs * gs + gl * gl);
      if (gap >= CAMERA_ROOM_M || gap === 0) continue;
      const out = Math.atan2(gl, gs);
      for (let i = 0; i < LENS_TURNS; i++) {
        const a = out + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * (Math.PI / LENS_TURNS);
        const s = stand.s + Math.cos(a) * CAMERA_ROOM_M;
        const l = stand.l + Math.sin(a) * CAMERA_ROOM_M;
        if (!isFreeFloor(st.platform.floor, s, l)) continue;
        leg.s = s;
        leg.l = l;
        break;
      }
    }
  }

  /**
   * Whether someone on the platform is already past the end of a stair's run-out onto it, the walk leg on the level
   * before their first leg on the floor: pushed on past it by those they keep clear of, going back to it was walking
   * backwards.
   */
  function pastRunOut(person) {
    const [end, next] = person.route;
    if (end.floor || end.keep || end.mode !== 'walk' || !next?.floor || Math.abs(person.h) >= ON_FLOOR_M || Math.abs(end.u - person.h) >= ON_FLOOR_M) return false;
    return (end.s - person.s) * (next.s - end.s) + (end.l - person.l) * (next.l - end.l) < 0;
  }

  /** Move one step along the route, turning toward where the person is going. */
  function step(st, person, dt) {
    if (!(now - person.steppedAt < STEPS_GAP_S)) person.stillS = NaN;
    person.steppedAt = now;
    if (person.pauseUntil > now) {
      person.stillS = NaN;
      play(person, person.pauseClip, 0);
      return;
    }
    shortOfRiders(st, person);
    const { floor } = st.platform;
    // round a corner as soon as the way on is free
    if (person.route[0].floor && !person.route[0].keep && person.route[1]?.floor && isLineFree(floor, person, person.route[1])) person.route.shift();
    else if (pastRunOut(person) && isLineFree(floor, person, person.route[1])) person.route.shift();
    const leg = person.route[0];
    if (leg.floor && person.route.length > 1 && PASSERS.has(person.state)) clearOfLens(st, leg);
    const riding = leg.mode === 'ride' && person.state !== 'running'; // a runner runs up or down the escalator
    // waiting for the one in front, on the level or on a stair; whether they waited before sets how far ahead that one must be to go on
    // one who has just set off walks a moment before the line holds them again: someone stepping in ahead, or a corner
    // cut short, held them a frame after they set off, a stride of one frame. The stairs still hold them.
    const setOff = now - person.setOffAt < SET_OFF_S;
    const waits = climbBlocked(person, st.people) || (person.exit !== null && leg.mode === 'walk' && !setOff && waitsInLine(person, st.people));
    if (waits && !person.inLine) person.stoppedAt = now;
    person.inLine = waits || (person.inLine && now - person.stoppedAt < LINE_HOLD_S);
    // a wait in a line is no jam: they get on from where it ends, not slip at once
    if (person.inLine || !(Math.hypot(person.s - person.stillS, person.l - person.stillL, person.h - person.stillH) < STILL_M)) {
      person.stillS = person.s;
      person.stillL = person.l;
      person.stillH = person.h;
      person.stillAt = now;
    }
    const overdue = now - person.stillAt > SLIP_S;
    if (person.state !== 'running' && person.inLine) {
      play(person, 'idle', 0);
      moved(person, null, now, dt); // the others see them stop
      return;
    }
    person.way = wayOnFoot(person);
    const ds = leg.s - person.s;
    const dl = leg.l - person.l;
    const dh = leg.u - person.h;
    const left = Math.hypot(ds, dl, dh);
    const toGo = Math.hypot(ds, dl);
    const turned = toGo > 0.05 && leg.mode === 'walk' ? Math.abs(wrap(Math.atan2(dl, ds) - person.yaw)) : 0;
    // a rider goes along the floor as fast as the steps do, so they stay on their tread up a flight steeper in parts
    const walks = person.speed * Math.min(1, Math.max(0, 2 - turned / TURNED_AWAY));
    // a slip that would go into anything solid is none: they keep the usual ways round a wall, and slip once the way is clear
    const slipK = left > 0 ? Math.min(1, (Math.min(walks, SLIP_MPS) * dt) / left) : 1;
    const slips = overdue && !(isSolid(floor, person.s + ds * slipK, person.l + dl * slipK) && !isSolid(floor, person.s, person.l));
    const pace = riding ? (toGo > 0 ? (MOVE_MPS * left) / toGo : ESCALATOR_MPS) : slips ? Math.min(walks, SLIP_MPS) : walks;
    // someone sent to where they already stand has arrived, and so has one within REACHED_M of the end of their leg: at
    // 60 fps a step was shorter than the last 3 cm, so it was steered, and facing away it was cut to nothing as a step
    // behind them, for good; the head of a line stood there, and the line behind them (El Cerrito del Norte)
    const k = left > REACHED_M ? Math.min(1, (pace * dt) / left) : 1;
    const was = { s: person.s, l: person.l };
    const amid = !slips && k < 1 && (leg.floor || leg.among);
    const squeezing = amid && PASSERS.has(person.state) && heldUp(person.route.findLast((x) => x.floor), person.way, dt);
    let ms = ds * k;
    let ml = dl * k;
    let steered = false; // by ORCA, round everyone; steer() then only keeps them off the camera stands
    // on the platform floor walkers look ahead, and turn or slow to keep clear of each other
    if (!slips && k < 1 && leg.mode === 'walk' && toGo > 0 && Math.abs(person.h) < ON_FLOOR_M && (PASSERS.has(person.state) || person.state === 'boarding')) {
      person.stepPace = pace;
      const v = keepClear(person, st.people, leg, squeezing, now, dt);
      ms = v[0] * dt;
      ml = v[1] * dt;
      // never a step behind where they face: the walk plays at the pace they move, so it reads as walking backwards
      const back = Math.min(0, ms * Math.cos(person.yaw) + ml * Math.sin(person.yaw));
      ms -= back * Math.cos(person.yaw);
      ml -= back * Math.sin(person.yaw);
      steered = true;
      if (!isFreeFloor(floor, person.s + ms, person.l + ml)) {
        // a turn that would take them into a wall: on along their way, only as fast as the turn would have
        const on = Math.max(0, (ms * ds + ml * dl) / toGo) / toGo;
        ms = ds * on;
        ml = dl * on;
        if (!isFreeFloor(floor, person.s + ms, person.l + ml)) {
          // off their line already: a plain step for where they are going, which may leave the map onto a train or a
          // stair, but not into anything that stands there; then as much of it as runs along that, as stepOnFloor does
          ms = ds * k;
          ml = dl * k;
          if (isSolid(floor, person.s + ms, person.l + ml) && !isSolid(floor, person.s, person.l)) {
            if (isSolid(floor, person.s + ms, person.l)) ms = 0;
            if (ms !== 0 || isSolid(floor, person.s, person.l + ml)) ml = 0;
            // what is left runs along the wall as fast as the look-ahead would have them go, which keeps clear of the
            // others; else a few cm off their line it is a crawl and they stand for good, and any line behind them
            const most = Math.hypot(v[0], v[1]) * dt;
            if (ms !== 0) ms = Math.sign(ds) * Math.min(Math.abs(ds), most);
            if (ml !== 0) ml = Math.sign(dl) * Math.min(Math.abs(dl), most);
            if (isSolid(floor, person.s + ms, person.l + ml)) ms = ml = 0;
            // so wedged on the last flat step to a stair, a step off the floor map that nothing else finds them a way
            // to, they go back round the wall's corner to the place in front of its foot, or they stood there for good
            const stuck = Math.hypot(ms, ml) < WAITS_PACE * person.speed * dt;
            if (stuck && !leg.floor && person.exit?.approach) person.route.unshift(...walkLegs(floor, person, person.exit.approach, person.exit.far));
          }
        }
      }
    }
    person.s += ms;
    person.l += ml;
    person.h += dh * k;
    if (amid) {
      inTheWay.length = 0;
      if (PASSERS.has(person.state)) for (const o of st.people) {
        if (o === person || Math.abs(o.h) >= ON_FLOOR_M || (o.exit && o.exit === person.exit) || (o.door && o.door === person.door && o.sign === person.sign)) continue;
        // a walker held up squeezes past the others, but asks anyone standing in the way to step aside
        const standing = o.state === 'waiting' || o.state === 'busking';
        if (!steered && (!squeezing || standing)) inTheWay.push(o); // they step round those standing, even while squeezing
        if (squeezing && o.state === 'waiting' && !o.seat && Math.hypot(o.s - person.s, o.l - person.l) < MAKE_WAY_M) backToWaiting(st, o, person.role ? st.staff.random : st.random);
      }
      if (PASSERS.has(person.state) && !squeezing) inTheWay.push(...st.cameraStands); // held up between the camera and a bin, they go past it
      const aside = steer(person.s, person.l, ms, ml, inTheWay, person.yaw); // still turning, they face off their way
      if (isFreeFloor(floor, aside.s, aside.l)) Object.assign(person, aside);
      else if (leg.floor && !isFreeFloor(floor, person.s, person.l)) {
        // no room to step aside, and their own step is blocked too: they have been pushed off their way, so they look for another
        Object.assign(person, stepOnFloor(floor, was, person));
        if (now >= (person.newWay ?? 0)) {
          person.newWay = now + NEW_WAY_S;
          const kept = person.route.findIndex((x) => x.keep);
          const legs = person.route.filter((x, i) => x.floor && (kept < 0 || i <= kept));
          const goal = legs.at(-1); // the same one: it keeps count of how long they are held up
          person.route.splice(0, legs.length, ...walkLegs(floor, person, goal).slice(0, -1), goal);
          return;
        }
      }
    }
    // with no room to step round someone standing they stop, and once held up ask them to step aside; nor do
    // they step into one coming the other way out of the train, or walking against it
    // and just down a stair, on the flat steps to the floor, to its end: a runner off one ran through one getting off who
    // stood at its foot, waiting for the stair beside it (19th Street)
    const offStair = !person.exit && !leg.floor && leg.mode === 'walk' && leg.u === 0 && person.route[1]?.floor;
    const into = !slips && (k < 1 || offStair) && PASSERS.has(person.state) && (leg.floor || leg.among || offStair) ? intoSomebody(st, person, was, squeezing) : null;
    if (into) roundSomebody(st, person, was, squeezing, into);
    // on the last flat steps to a stair they go round one coming the other way: both stopping there, nobody got by
    else if (!slips && k < 1 && !amid && person.exit && leg.mode === 'walk' && leg.u === 0 && !person.route.some((x) => x.among)) goRound(st, person, was);
    // held to a crawl by those they keep clear of, they stand and wait a moment, instead of treading on the spot;
    // a wait goes on while the way ahead is still a crawl; after one they walk on at least as long before they
    // wait again, slowly if need be, so as not to flicker. A push past someone (keepClear) is slow on purpose, and for a
    // runner slower than a crawl: waiting, they stayed held up, so pushed again, and stood there for good (Balboa Park)
    const crawls = now >= person.pushTill && Math.hypot(person.s - was.s, person.l - was.l) < WAITS_PACE * person.speed * dt;
    if (steered && person.dodges && !crawls && now < person.waitsTill) person.waitsTill = now; // a step to dodge ends a wait
    const waited = now - dt < person.waitsTill; // still waiting last frame
    const holds = steered && (now < person.waitsTill || (crawls && (waited || now >= person.waitsTill + WAIT_S)));
    if (holds) {
      if (now >= person.waitsTill) person.waitsTill = now + WAIT_S;
      if (!person.dodges) Object.assign(person, was); // beside a rider getting off they shuffle aside; else they stand
    }
    moved(person, was, now, dt);
    // they look where they are going, and half the way they are stepping aside to
    const stride = Math.hypot(person.s - was.s, person.l - was.l) || 1;
    if (toGo > 0.05) person.wantYaw = Math.atan2(dl / toGo + (person.l - was.l) / stride, ds / toGo + (person.s - was.s) / stride);
    // on an escalator they stand; stepping onto one from a wait at its foot is not a stride of its own,
    // nor are the last few shuffles of someone who stood there and now turns to face it
    const shuffles = left < ONTO_RIDE_M && person.action === person.mixer.clipAction(variants[person.variant].clips.idle);
    const ontoRide = (k === 1 || shuffles) && person.route[1]?.mode === 'ride' && person.state !== 'running';
    // one who has just set off from a wait at its foot walks onto it, a stride, then stands: from a wait a third of a
    // metre short the walk lasted a frame or two
    if (riding || ontoRide) play(person, now - person.setOffAt < SET_OFF_S ? person.gait : 'idle', 0);
    else {
      // the legs go only as fast as the walker really gets on: slower on a turn or held up, so the feet do not slide
      const went = k < 1 && dt > 0 ? Math.hypot(person.s - was.s, person.l - was.l, dh * k) / (person.speed * dt) : 1;
      const walks = person.action === person.mixer.clipAction(variants[person.variant].clips[person.gait]);
      if (dt > 0) {
        const evened = walks || person.stuck ? Math.min(1, dt / GOING_S) : 1;
        const step = [person.s - was.s, person.l - was.l, dh * k];
        const pace = went / (Math.hypot(...step) || 1); // a leg's last step is short, though the walk goes on into the next leg
        for (let i = 0; i < 3; i++) person.going[i] += (step[i] * pace - person.going[i]) * evened;
      }
      const getsOn = Math.hypot(...person.going) >= (walks ? LEGS_STOP : LEGS_START);
      person.stuck = !getsOn && (walks || person.stuck);
      if (walks && !getsOn && !holds) person.waitsTill = now + WAIT_S; // they stand a moment before they try again
      // waiting for those they keep clear of to get by, or trying to and getting nowhere
      if (holds || !getsOn) play(person, 'idle', 0);
      else {
        if (!walks) person.setOffAt = now;
        play(person, person.gait, 0, person.pace * went);
      }
    }
    if (k < 1) return;
    person.route.shift();
    if (leg.pause) Object.assign(person, { pauseUntil: now + leg.pause, pauseClip: 'idle' });
    // a runner slows to a walk for the last leg to the door: running, the head rises over the doorway's lintel
    if (person.state === 'running' && person.route.length === 1) setGait(person, 'walk');
    // up a stair, one who would vanish in sight walks on until out of the picture
    if (!person.route.length || (person.route[0].onward && person.state === 'alighting' && !inPicture(person))) arrived(st, person);
  }

  /** Where a point of the world is in a station's frame ({ s, l }, as people's places), seen from the track at s near it. */
  function onPlatform(st, s, point) {
    const { p, ahead, left } = frameAt(track, s);
    toEye.subVectors(point, p);
    return { s: s + toEye.dot(ahead), l: st.flip * toEye.dot(left) };
  }

  /** Where the camera is in a station's frame. */
  const eyeNear = (st, s) => onPlatform(st, s, cameraWorld);

  /** Where a point of a station's frame ({ s, l }) is in the world, at height `y`: onPlatform the other way. Reused: copy it to keep. */
  function inWorld(st, { s, l }, y) {
    const { p, left } = frameAt(track, s);
    return worldPoint.copy(p).addScaledVector(left, st.flip * l).setY(y);
  }

  /**
   * One boarding, on their way through the doorway, on to the aisle or on to a place, walks only as far as the first
   * rider standing in the way (riders.js wayFor), and stands or walks on from there (settle): they walked straight through
   * those standing. Checked every step, as others are taken on meanwhile. With the doorway itself full, one still
   * on the platform with the doors open stays there for the next train; one past the edge, or with the doors shut, steps
   * just inside the car and stands there, close or not.
   */
  function shortOfRiders(st, person) {
    if (person.state !== 'boarding' || !riders?.wayFor || person.route.length > 2) return;
    const way = riders.wayFor(person.obj.position, inWorld(st, person.route[0], person.obj.position.y), heldBy(st, person));
    if (!way) return;
    if (way.full && !person.walkTo && pastEdge(st.platform, person.side, person.l) <= 0 && !person.exchange?.closed) {
      person.stays = person.exchange;
      backToWaiting(st, person);
      return;
    }
    person.route = [{ ...onPlatform(st, person.s, way.at), u: 0, mode: 'walk' }];
    if (person.walkTo) person.walkTo = way.at.clone(); // where they will stand now, for those choosing a place (heldBy)
  }

  /**
   * A boarder the picture has in sight at the end of their walk, in the car: they stop and stand still as the rider they
   * become (riders.js), where nobody else stands, walking on there first if need be. One who finds that place taken
   * walks on to the next free one, WALK_ONS times at most, then stands where they are, close to others or not.
   * False: no car is drawn here, or none has a standing body for them (riders.js standingFor gave nothing): they are
   * let go as before, the car's inside not drawn.
   */
  function settle(st, person) {
    const { info, clips } = variants[person.variant];
    const standing = riders.standingFor(info.name, person.obj.position, cameraWorld, heldBy(st, person));
    person.walkTo = null;
    if (!standing || !clips[standing.clip]) return false;
    if (standing.to !== 'here' && person.walkedOn < WALK_ONS && !person.crowded) {
      person.walkedOn += 1;
      person.crowded = !!standing.crowded; // sent to the roomiest spot near: they stand there, and do not search on from it
      person.walkTo = standing.to;
      person.route = [{ ...onPlatform(st, person.s, standing.to), u: 0, mode: 'walk' }];
      return true;
    }
    standStill(person, standing.clip, person.crowded || standing.to !== 'here' || !!standing.crowded);
    return true;
  }

  /** Where the others about to stand as riders will stand, in the world: settling, or walking on to a place (settle). */
  const heldBy = (st, person) => st.people.filter((o) => o !== person && (o.state === 'settling' || o.walkTo)).map((o) => o.walkTo ?? o.obj.position);

  /** A boarder stops where they are, still at the middle of their clip: the moment the rider's body is (build_riders.py). */
  function standStill(person, clip, crowded) {
    play(person, clip, 0.5, 0);
    Object.assign(person, { state: 'settling', until: now + SETTLE_S, wantYaw: person.yaw, crowded });
  }

  /**
   * Someone getting off at a door: the rider standing nearest it in the car, in their own body, where they stood
   * (riders.js leaverAt); with nobody there, one who comes from the aisle out of the picture's sight. Null: nobody comes.
   */
  function getOff(st, side, doorS, sign, exit) {
    const way = (k) => alightRoute(st.platform, side, doorS, k, exit, eyeNear(st, doorS));
    const { start, route } = way(sign);
    const onwards = [...route, ...onward(...route.slice(-2))];
    const inside = route[0]; // just inside the doorway
    const { p, left } = frameAt(track, inside.s);
    const doorway = new THREE.Vector3().copy(p).addScaledVector(left, st.flip * inside.l).addScaledVector(up, st.floor);
    // of those who could step off, one whose look already stands on the platform at this door is the last choice
    const copyOff = (number) => {
      const v = variants.findIndex((one) => one.info.name === `person${number}`);
      let near = Infinity;
      for (const o of st.people) if (o.variant === v) near = Math.min(near, Math.hypot(o.s - inside.s, o.l - inside.l));
      return near;
    };
    const leaver = riders?.leaverAt?.(doorway, cameraWorld, (at) => !seen(at), copyOff);
    const v = leaver ? variants.findIndex((one) => one.info.name === leaver.name) : -1;
    if (v >= 0 && v < riderKinds && variants[v].clips[leaver.clip]) {
      const person = enter(st, side, { ...inside, u: 0 }, onwards, 'alighting', 'walk', v);
      if (person) {
        leaver.take();
        standAsRider(st, person, leaver);
        return person;
      }
    }
    const person = enter(st, side, { ...start, u: 0 }, onwards, 'alighting');
    // seen from inside the train, the aisle on the other side of the door, or nobody: they would appear from nothing
    const inTrain = pastEdge(st.platform, side, eyeNear(st, doorS).l) > 0 && toEye.subVectors(cameraWorld, doorway).dot(up) < IN_TRAIN_M;
    if (!person || !inTrain || !inPicture(person)) return person;
    const other = way(-sign);
    Object.assign(person, { s: other.start.s, l: other.start.l, route: [...other.route, ...onward(...other.route.slice(-2))] });
    pose(person);
    if (!inPicture(person)) return person;
    release(st, person);
    return null;
  }

  /** One getting off stands a moment in the pose of the rider they were, where their body stood (leaverAt), then walks. */
  function standAsRider(st, person, { matrix, clip }) {
    const at = new THREE.Vector3().setFromMatrixPosition(matrix);
    let { s, l } = onPlatform(st, person.s, at);
    ({ s, l } = onPlatform(st, s, at)); // again from there: the track may curve
    const { p, ahead } = frameAt(track, s);
    const h = toEye.subVectors(at, p).dot(up) - person.floor;
    const facing = new THREE.Vector3().setFromMatrixColumn(matrix, 2).setY(0).normalize();
    const yaw = person.flip * Math.atan2(toEye.crossVectors(ahead, facing).dot(up), ahead.dot(facing));
    Object.assign(person, { s, l, h, yaw, wantYaw: yaw, after: person.route, route: [], state: 'rising', until: now + SETTLE_S });
    play(person, clip, 0.5, 0); // still, as the rider's body stands (build_riders.py), as a boarder stands before (settle)
    pose(person);
    person.moved();
  }

  /**
   * One who has stood still long enough becomes a rider of the car, and is let go. One the car cannot take on stands on
   * while the picture has them in sight, and tries again; they are let go once out of it.
   */
  function becomeRider(st, person) {
    person.mixer.update(person.accum); // the pose as it is now, the fade done
    person.accum = 0;
    person.moved();
    person.obj.updateMatrixWorld(true);
    const taken = riders.takeOn(person.obj, variants[person.variant].info.name, person.crowded);
    if (!taken && inPicture(person)) {
      Object.assign(person, { until: now + SETTLE_S, crowded: true }); // refused for a rider standing near: next time close or not
      return;
    }
    release(st, person);
  }

  /**
   * Everyone's light where this frame leaves them, once all have moved. Those clear of the doorways give their copies back
   * before anyone is lent one: done person by person, a boarder ahead in the list had a new copy made as another came free.
   */
  function lightEveryone() {
    for (const lending of [false, true]) {
      for (const st of stations) if (st.active && !st.leaving) for (const person of st.people) lightThrough(st, person, lending);
    }
  }

  /** In a doorway or the car, someone is lit as far toward a rider as they are in (DOORWAY_M); on the platform as before. */
  function lightThrough(st, person, lending) {
    const into = person.variant < riderKinds && person.side ? pastEdge(st.platform, person.side, person.l) : 0;
    const boarded = THREE.MathUtils.smoothstep(into, 0, DOORWAY_M);
    if (!lending) {
      if (boarded <= 0) giveBack(person);
      return;
    }
    if (boarded <= 0) return;
    person.through ??= lendCopy(person.body.material);
    person.through.userData.boarded.value = boarded;
    person.body.material = person.through;
  }

  function giveBack(person) {
    if (!person.through) return;
    person.body.material = person.through.userData.base;
    spareCopies.push(person.through);
    person.through = null;
  }

  /** Whether any of a person can be in the picture: those who cannot are walked along, but not posed. */
  function inPicture(person) {
    return seen(person.obj.position);
  }

  /** Whether the picture can have someone standing at a point of the world in sight. */
  function seen(at) {
    bodySphere.center.copy(at);
    bodySphere.center.y += bodySphere.radius / 2;
    return picture.intersectsSphere(bodySphere);
  }

  /** Everyone's next step. drawn: the last step of this frame, the only one the picture shows. */
  function animate(st, dt, drawn, cameraPosition, eyeClearM) {
    for (const person of [...st.people]) {
      try {
        animateOne(st, person, dt, drawn, cameraPosition, eyeClearM);
      } catch (error) {
        takeOut(st, person, error);
      }
    }
  }

  function animateOne(st, person, dt, drawn, cameraPosition, eyeClearM) {
    if (person.route.length) step(st, person, dt);
    if (!person.obj.parent) return; // released on arrival
    if (person.state === 'missed' && now > person.until) backToWaiting(st, person);
    if (person.state === 'queued' && now >= person.stepAt) moveUp(st, person);
    if (person.state === 'settling' && now >= person.until) return becomeRider(st, person);
    if (person.state === 'rising' && now >= person.until) Object.assign(person, { state: 'alighting', route: person.after, after: null });
    const turn = wrap(person.wantYaw - person.yaw);
    person.yaw += Math.sign(turn) * Math.min(Math.abs(turn), TURN_RATE * dt);
    const walked = person.route.length > 0 || turn !== 0 || !person.posed;
    if (walked) pose(person);
    person.accum += dt;
    person.hasMoved ||= walked;
    person.posed = true;
    if (!drawn) return;
    const distance = person.obj.position.distanceTo(cameraPosition);
    if (!Number.isFinite(distance)) throw new Error(`their distance from the camera is ${distance}`);
    const { x, z } = person.obj.position;
    person.obj.visible = distance > 2.5 || Math.hypot(x - cameraPosition.x, z - cameraPosition.z) > eyeClearM;
    person.body.castShadow = distance < SHADOW_M && isUnderSky(st.platform.floor, person.s, person.l);
    const interval = distance < FULL_RATE_M ? 0 : THROTTLE.find(([m]) => distance < m)[1];
    const steps = person.accum >= interval && inPicture(person);
    if (steps) {
      person.mixer.update(person.accum);
      person.accum = 0;
    }
    if (steps || person.hasMoved) person.moved();
    person.hasMoved = false;
  }

  let takenOut = 0;

  /**
   * One person whose update failed, as one whose position is no longer a number does (PEOPLE_NAN.md): they leave the
   * platform and are not used again, so the others still move. The first is logged in full, to find what did it.
   */
  function takeOut(st, person, error) {
    for (const exchange of st.exchanges) {
      for (const door of exchange.doors) {
        for (const line of [door.queue[-1], door.queue[1]]) if (line.includes(person)) line.splice(line.indexOf(person), 1);
      }
    }
    if (st.people.includes(person)) {
      release(st, person);
      free[person.variant].pop(); // the copy is not used again: whatever went wrong may be in it
    }
    takenOut += 1;
    if (takenOut > 1) return;
    const { state, side, s, l, h, yaw, pace, clip, route } = person;
    const { x, y, z } = person.obj.position;
    console.error(`A person at ${st.station.name} was taken off the platform after their update failed:`, error,
      { state, side, s, l, h, yaw, pace, clip, at: { x, y, z }, next: route[0], legs: route.length, variant: variants[person.variant].info.name });
  }

  /** New riders arriving, the doors of the player's train and of the southbound trains, and the door queues. */
  function trainEvents(st, run, nearby, dt) {
    mapNextExit(st.exits, st.platform.floor);
    const entries = ridership.stations[st.station.name];
    if (!st.leaveOnly && st.floor !== null && placed < DETAIL.peopleMost - ROOM_TO_ALIGHT) {
      // riders reach the platform at the rate BART counts them entering the station
      for (const [side, series] of [['near', 'toward_east_bay'], ['far', 'southbound']]) {
        const there = st.swap ? (side === 'near' ? 'far' : 'near') : side;
        if (there === 'far' && st.oneTrack) continue;
        st.owed ??= { near: 0, far: 0 }; // riders come in later while someone stands where they would appear
        if (st.random() < (hourly(entries, series, st.hours) / 3600) * st.spread * dt) st.owed[there] += 1;
        if (st.owed[there] > 0 && arrive(st, there, dt)) st.owed[there] -= 1;
      }
    }
    // Every opening of the player's doors here is an exchange of its own: closed in Manual and opened again before
    // the train leaves, they take riders once more. The key says whether this stop had an opening before.
    const key = `player${run.target}`;
    const playerDoors = !st.leaveOnly && run.target - 1 === st.index && run.phase !== 'running' && doorsWanted(run);
    if (playerDoors && !st.playerDoors) {
      const again = st.events.has(key);
      st.events.add(key);
      // A trip from SFO starts turned round (run.js turnRound), its doors past the fold, where the platform is met a
      // second time; its people stand in the frame of the way in, so the doors are put back there.
      const fold = st.station.reverse?.fold_s;
      const doorsS = doorOffsets(CAR.count).map((d) => run.train.s - d).map((s) => (s > fold ? 2 * fold - s : s));
      doorsOpened(st, 'near', doorsS, () => doorsWanted(run),
        () => run.target - 1 === st.index && run.train.v === 0, run.service, again);
    }
    st.playerDoors = playerDoors;
    st.trains = st.oneTrack ? [] : nearby ?? []; // a new list each frame (otherTrains.js nearby)
    for (const train of st.trains) {
      if (Boolean(train.platformOfOwn) !== Boolean(st.leaveOnly) || !doorsOpenAt(train) || train.stationName !== st.station.name || st.events.has(train.id)) continue;
      st.events.add(train.id);
      // a southbound train's front is its end nearest Balboa Park, so its cars run toward larger s
      const stands = () => st.trains.find((t) => t.id === train.id && t.stationName === st.station.name && t.standing);
      const isOpen = () => Boolean(stands()) && doorsOpenAt(stands());
      doorsOpened(st, st.leaveOnly ? 'near' : 'far', doorOffsets(train.cars, train.model).map((d) => train.sMainFront + d), isOpen, stands, train);
    }
    for (const exchange of [...st.exchanges]) {
      if (exchange.isOpen()) {
        meetNext(st, exchange, dt);
        serve(st, exchange);
        continue;
      }
      doorsShut(st, exchange);
      st.exchanges.splice(st.exchanges.indexOf(exchange), 1);
      st.shut.push(exchange);
    }
    for (const exchange of st.shut) if (!exchange.isHere()) trainGone(st, exchange);
    st.shut = st.shut.filter((exchange) => exchange.isHere());
  }

  return {
    /** What the riders in the trains share with them (riders.js). */
    material: variants[0].template.getObjectByProperty('isMesh', true).material,
    ridership,

    /** A copy of a person of their own in a clip, for the trains (nearRiders.js), or null if they have none such: some never sit. */
    sitter(name, clip) {
      const v = variants.findIndex((one) => one.info.name === name);
      if (v < 0 || !variants[v].clips[clip] || (clip.startsWith('sit') && !canSit(v))) return null;
      const obj = cloneSkinned(variants[v].template);
      const mixer = new THREE.AnimationMixer(obj);
      mixer.clipAction(variants[v].clips[clip]).play();
      return { obj, body: obj.getObjectByProperty('isSkinnedMesh', true), mixer, seconds: variants[v].clips[clip].duration, moved: movedOnly(obj) };
    },

    /** People placed now, for the browser checks. */
    get count() {
      return placed;
    },

    /** Whether anybody gets on or off the player's train, or is on their way to it, for the action line. */
    get boarding() {
      return stations.some((st) => st.active && st.playerDoors && (
        st.people.some((p) => p.side === 'near' && ['queueing', 'queued', 'boarding', 'running'].includes(p.state)) ||
        st.exchanges.some((x) => x.side === 'near' && x.doors.some((door) => door.out > 0 || comingOut(st.platform, 'near', door.s, st.people)))));
    },

    /** Where everyone is, for the tests: [{ id, station, side, s, l, u, state, clip, legs, late, leaving }],
     * legs the speed the walking or running clip is made for, in m/s, leaving on the way to an exit. */
    where() {
      return stations.flatMap((st) => st.people.map((p) => ({ id: p.obj.id, variant: p.variant, station: st.station.name, side: p.side, s: p.s, l: p.l, u: p.floor + p.h, state: p.state, clip: p.action?.getClip().name, legs: p.action ? p.action.timeScale * (variants[p.variant].info.clips[p.action.getClip().name.split('_')[1]]?.speed_mps ?? 0) * variants[p.variant].scale : 0, late: p.late, leaving: p.exit !== null })));
    },

    /**
     * The person on a platform nearest a point, side to side, if one is within reach: for the pigeons (pigeons.js).
     * @param {THREE.Vector3} point
     * @param {number} reach metres
     * @returns {THREE.Vector3 | null} where that person stands; do not change it
     */
    nearestTo(point, reach) {
      let found = null;
      let best = reach * reach;
      for (const st of stations) {
        if (!st.active) continue;
        for (const person of st.people) {
          const { x, y, z } = person.obj.position;
          const far = (x - point.x) ** 2 + (z - point.z) ** 2;
          if (far < best && Math.abs(y - point.y) < 2) {
            found = person.obj.position;
            best = far;
          }
        }
      }
      return found;
    },

    /** Where the platform end of each escalator of the route is, for its sound (audio/escalator.js). Do not change them. @type {THREE.Vector3[]} */
    escalators,

    /** How many doorway copies of the material were made, and how many are spare now (lightThrough), for the checks. */
    doorwayCopies: () => ({ made: copiesMade, spare: spareCopies.length }),

    /** riders.js hands itself over once it is made, to take on those who board in sight and give up those who get off. */
    handOverTo(them) {
      riders = them;
    },

    /**
     * Where the busker sits while one plays on a platform near the train, else null: for their guitar, which the
     * sound plays from there (peopleStaff.js BUSKER_SOUND). Read it every frame; it makes nothing.
     * @returns {THREE.Vector3 | null} do not change it
     */
    get busker() {
      for (const st of stations) {
        if (!st.active || st.leaving) continue;
        for (const person of st.people) if (person.state === 'busking') return person.obj.position;
      }
      return null;
    },

    /**
     * @param {object} run the run (run.js), with its doors (operation.js)
     * @param {object[]} [nearby] the southbound trains near the player (otherTrains.js `nearby`)
     * @param {THREE.Camera} camera
     * @param {number} [eyeClearM] nobody is drawn this close to the line down from it
     */
    update(run, nearby, camera, eyeClearM = EYE_CLEAR_M) {
      const cameraPosition = camera.getWorldPosition(cameraWorld); // the cab camera rides on the train's rig
      const cameraKnown = Number.isFinite(cameraPosition.x + cameraPosition.y + cameraPosition.z);
      if (!cameraKnown && !cameraUnknownSaid) {
        cameraUnknownSaid = true;
        console.error('The camera stands at no number, so the people stood still for those frames:', cameraPosition.toArray());
      }
      picture.setFromProjectionMatrix(viewProjection.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
      upInView.value.copy(up).transformDirection(camera.matrixWorldInverse);
      const gap = lastClock === null || run.clock < lastClock ? 0 : Math.min(run.clock - lastClock, LONGEST_FRAME_S);
      lastClock = run.clock;
      const steps = Math.max(1, Math.ceil(gap / LONGEST_STEP_S - 1e-6)); // one down to 10 frames a second
      const dt = gap / steps;
      const before = now;
      now += gap;
      escalatorClock.s = now; // the escalators' steps move by it, so those riding them stay on their tread
      coverMap.update(run.train.s); // with the people shown or not
      const on = settings.enabled();
      const s = run.train.s;
      for (const st of stations) {
        const near = on && s > st.station.s_platform_start - ACTIVE_AHEAD_M && s < platformEnd(st.station) + ACTIVE_BEHIND_M;
        // One thing a frame: who waits where, then the station's pieces, then the people one by one.
        if (st.active && (!near || st.leaving)) deactivate(st);
        else if (near && !st.active) activate(st, run);
        else if (st.active) placePeople(st, s);
        if (!st.active || st.leaving) continue;
        for (let k = 1; k <= steps; k++) {
          now = before + k * dt;
          trainEvents(st, run, nearby, dt);
          if (cameraKnown) animate(st, dt, k === steps, cameraPosition, eyeClearM);
        }
      }
      if (cameraKnown) lightEveryone();
    },
  };
}
