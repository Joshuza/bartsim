// Stations, floors and made-up bodies for the tests of the passengers: the real src/people.js runs on them in node.
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import * as THREE from 'three';
import { CAR } from '../src/config.js';
import { floorInRouteFrame, isFree, isSolid } from '../src/peopleFloor.js';
import { AISLE_ALONG_M, exitsAt } from '../src/peopleFlow.js';
import { LOWER_LEVEL, PLATFORMS, doorOffsets } from '../src/peoplePlacement.js';
import { createTrack, loadChained } from '../src/track.js';

export const asset = (path) => JSON.parse(readFileSync(new URL(`../../assets${path}`, import.meta.url), 'utf8'));
const CLIPS = ['idle', 'wait', 'phone', 'call', 'walk', 'run', 'sit', 'sitphone'];
const floors = asset('/people/floors.json');
const red = asset('/people/platforms_red.json').stations;
const line = (file) => asset(`/sf/${file}.json`).stations;
const stations = Object.fromEntries(['centerline_red_millbrae', 'centerline_red'].flatMap(line).map((st) => [st.name, st]));
// the Red line each way as the game drives it, SFO's reversal included
const route = async (file) => createTrack(await loadChained(`/sf/${file}.json`, async (url) => asset(url)));
const ROUTES = { north: await route('centerline_red_millbrae'), south: await route('centerline_red_toward_millbrae') };

/** The Red line the way the game drives it, 'north' or 'south'. */
export const routeOf = (way) => ROUTES[way];

/** A station's row of the centre line file; a lower level has its station's. */
export const redStation = (name) => stations[name.replace(LOWER_LEVEL, '')];

/** A station's platform with its floor, and its exits, in the Red north frame. */
export function floorOf(name) {
  const platform = PLATFORMS[name] ?? red[name].platform;
  return { platform: { ...platform, floor: floorInRouteFrame(floors.stations[name], floors.cell, platform, 0, 0, 1) }, exits: exitsAt(name, red[name]?.exits) };
}

/** One made-up triangle of a body on one bone for each person in people.json (staff.json for staff.glb), with all the clips. */
function bodies(url = '') {
  const root = new THREE.Group();
  root.animations = [];
  const staff = url.endsWith('/staff.glb') ? asset('/people/staff.json') : null;
  for (const { node } of Object.values(staff?.props ?? {})) root.add(Object.assign(new THREE.Group(), { name: node }));
  for (const { name, clips } of (staff ?? asset('/people/people.json')).people) {
    const bone = new THREE.Bone();
    bone.name = `${name}_hips`;
    const geometry = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 1, 0), new THREE.Vector3(1, 0, 0)]);
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Array(12).fill(0), 4));
    geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], 4));
    const body = new THREE.SkinnedMesh(geometry, new THREE.MeshStandardMaterial());
    body.add(bone);
    body.bind(new THREE.Skeleton([bone]));
    const person = new THREE.Group();
    person.name = name;
    person.add(body);
    root.add(person);
    for (const clip of staff ? Object.keys(clips) : CLIPS) root.animations.push(new THREE.AnimationClip(`${name}_${clip}`, 1, [new THREE.VectorKeyframeTrack(`${bone.name}.position`, [0, 1], [0, 0, 0, 0, 1, 0])]));
  }
  return root;
}

// people.js loads its files through these two, which need a browser.
globalThis.testPeople = { bodies, asset };
const STAND_INS = {
  './scene.js': 'export const loadGltf = async (url) => testPeople.bodies(url);',
  './fetchAsset.js': 'export const fetchAsset = async (url) => ({ ok: true, json: async () => testPeople.asset(url) });',
};
registerHooks({
  resolve: (name, context, next) => (STAND_INS[name] && context.parentURL?.endsWith('/people.js')
    ? { url: `data:text/javascript,${encodeURIComponent(STAND_INS[name])}`, shortCircuit: true } : next(name, context)),
});
export const { createPeople } = await import('../src/people.js');

/** A station on a straight track with a level floor, at `time` (17:30), alone or with the others of its route (a track). Returns { scene, track, people }. */
export async function onStraightTrack(station, route, time = '17:30') {
  const scene = new THREE.Scene();
  const ground = new THREE.Mesh(new THREE.BoxGeometry(60, 0.2, 2000), new THREE.MeshBasicMaterial());
  ground.name = 'station_floor';
  Object.assign(ground.userData, { s0: -1e6, s1: 1e6 });
  ground.position.set(0, (PLATFORMS[station.name] ?? red[station.name].platform).top - 0.1, -station.s_center);
  scene.add(ground);
  scene.updateMatrixWorld();
  const track = { start: -1e6, length: 1e6, modelDir: 1, modelS: (s) => s, stations: route?.stations ?? [station], at: (s, out) => Object.assign(out, [0, 0, -s]), stopPoint: route?.stopPoint ?? ((st) => st.s_center + (CAR.count * CAR.pitchM) / 2) };
  return { scene, track, people: await createPeople(scene, track, { enabled: () => true, timeOfDay: () => time }) };
}

/**
 * The passengers of one station; frame(t) runs them to second t. The doors are open from second 20 to 45.
 * @param {'north' | 'south'} [way] with the route's other stations, so people.js can tell which way it runs
 * @param {string} [time] the time of day, 17:30 if not given
 * @param {number} [visit] which time the train comes: each draws the station's people anew, so a test can try several
 * @param {number} [shuts] the second the doors shut, to catch the lines still moving
 */
export async function peopleAt(name, way, time, visit = 1, shuts = SHUTS_S) {
  const station = way ? ROUTES[way].stations.find((st) => st.name === name) : redStation(name);
  const { track, people } = await onStraightTrack(station, ROUTES[way], time);
  const at = track.stations.indexOf(station) + 1;
  const camera = new THREE.PerspectiveCamera();
  const run = { clock: 0, target: at, service: { line: 'Red' }, train: { s: 0, v: 0 } };
  for (let k = 1; k < visit; k++) { // the train comes near and goes again before anyone is placed
    run.train.s = track.stopPoint(station);
    people.update(run, [], camera);
    run.train.s = FAR_S;
    people.update(run, [], camera);
  }
  const frame = (t) => {
    const open = t >= OPENS_S && t < shuts;
    Object.assign(run, { clock: t, target: at, phase: open ? 'dwell' : 'running', doors: open ? 'open' : 'closed' });
    run.train.s = track.stopPoint(station) - Math.max(0, OPENS_S - t) * 5;
    people.update(run, [], camera);
  };
  const doorsS = doorOffsets(CAR.count).map((d) => track.stopPoint(station) - d);
  return { people, frame, station, doorsS };
}

const [OPENS_S, SHUTS_S] = [20, 45]; // the train's doors at the stop
const FAR_S = -1e7; // where no station is near
const THROUGH_S = 3; // and whoever is in a doorway as they shut is inside the car by then
const AT_DOOR_M = AISLE_ALONG_M + 0.5; // how far along the car from a door people come from and go to

/** Whether somebody at platform height is past the platform's edge, over a track. Only an island has a track on both sides. */
export const isOverTrack = (platform, l) => l < platform.edge - 0.1 || (platform.kind !== 'side' && l > 2 * platform.centre - platform.edge + 0.1);

/** Whether the train at the stop gives somebody at s something to stand on t seconds in: they are at a door of it, open or just shut. */
export const isInTrain = (doorsS, s, t) => t >= OPENS_S && t < SHUTS_S + THROUGH_S && doorsS.some((d) => Math.abs(d - s) < AT_DOOR_M);

/**
 * Follows everyone through one stop and returns what went wrong, a line for each person and kind: walking through something,
 * walking where there is no floor (but for the steps to a door or a stair), walking on the spot, or being over a track,
 * walking or not, with no car there.
 */
export async function faultsAt(name, way, { fps = 20, seconds = 75 } = {}) {
  const { people, frame, station, doorsS } = await peopleAt(name, way);
  const place = way === 'south' && name + LOWER_LEVEL in PLATFORMS ? name + LOWER_LEVEL : name;
  const { platform, exits } = floorOf(place);
  const { floor } = platform;
  const centre = redStation(name).s_center;
  // at the reversal the train comes in on the track it leaves by, so s runs back there and l does not turn over
  const turned = platform.kind !== 'side' && !station.reverse;
  const onMap = (p) => (way === 'south' || station.reverse
    ? { s: centre - (p.s - station.s_center), l: turned ? 2 * platform.centre - p.l : p.l } : p);
  const nearExit = ({ s, l }) => exits.some((e) => Math.abs(e.l - l) < 1 && Math.abs(e.s - s) < 5);
  const inside = (l) => l > platform.edge + 0.6 && (platform.kind === 'side' || l < 2 * platform.centre - platform.edge - 0.6);
  const last = new Map(); // where each walker was when they last got on by half a metre
  const sat = new Map(); // when each sitter was last in their seat: they start from inside the bench
  const faults = new Map();
  let walkers = 0;
  for (let i = 0; i < seconds * fps; i++) {
    const t = i / fps;
    frame(t);
    for (const p of people.where()) {
      if (/_sit/.test(p.clip)) sat.set(p.id, t);
      const at = onMap(p);
      if (p.station === name && Math.abs(p.u - platform.top) < 0.05 && isOverTrack(platform, at.l) && !isInTrain(doorsS, p.s, t) && !faults.has(`${p.id} over`)) {
        faults.set(`${p.id} over`, `${place}, ${way ?? 'north'}: ${p.state} person is over the track at s ${at.s.toFixed(1)}, l ${at.l.toFixed(2)}, second ${t.toFixed(0)}, with no car there`);
      }
      const walking = p.station === name && !(t - sat.get(p.id) < RISE_S) && /_(walk|run)$/.test(p.clip) && Math.abs(p.u - platform.top) < 0.05;
      const was = last.get(p.id);
      if (!was || !walking || was.state !== p.state || Math.hypot(p.s - was.s, p.l - was.l) > 0.5) last.set(p.id, { s: p.s, l: p.l, t, state: p.state });
      if (!walking) continue;
      walkers += 1;
      const { s, l } = at;
      const fault = isSolid(floor, s, l) ? 'walks through something' : inside(l) && !nearExit({ s, l }) && !nearFloor(floor, s, l) ? 'leaves the floor'
        : t - last.get(p.id).t > 5 ? 'walks on the spot' : null;
      if (fault && !faults.has(`${p.id} ${fault}`)) faults.set(`${p.id} ${fault}`, `${place}, ${way ?? 'north'}: ${p.state} person ${fault} at s ${s.toFixed(1)}, l ${l.toFixed(2)}, second ${t.toFixed(0)}`);
    }
  }
  return { walkers, faults: [...faults.values()] };
}

const RISE_S = 2; // to get up and be clear of the bench

/** Whether there is free floor within two cells: a body's width, the room people are given at a wall. */
const nearFloor = (floor, s, l) => [-0.4, 0, 0.4].some((a) => [-0.4, 0, 0.4].some((b) => isFree(floor, s + a, l + b)));
