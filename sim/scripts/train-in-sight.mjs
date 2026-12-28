// Is the train in the picture? Rides Outside at both ends of the train and Trackside along the whole Red Line, both ways, at the
// line's own speed, and looks from the camera at the train through the models: ground, walls, tunnels, stations, bridges and houses, but not leaves.
// For Trackside not through trees either, chosen anywhere and at each angle E goes to. Prints the longest stretches where no train shows, those where leaves close by fill most of the picture, and every place where Outside's camera goes through something on its way. test/trainInSight.test.js checks them.
//   node scripts/train-in-sight.mjs [CARS]     about 40 s, in four processes
import { spawn } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { acceleratedRaycast, MeshBVH } from 'three-mesh-bvh';
import { createCameras } from '../test/cameraStage.js'; // stands in for the browser
import { AUDIO, CAR_COUNTS, setCars, TRAIN } from '../src/config.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';
import { nearestTrackS } from '../src/outsideView.js';
import { createPlaces } from '../src/views/places.js';
import { createTrackPoints } from '../src/views/trackPoints.js';
import { eachTriangle, readGlb } from './clearance.mjs';
import { ASSETS, json } from './room-round.mjs';

// The line is worked on in parts that meet here: in tunnels, or where Outside keeps its usual angle for 100 m around both ways and at both ends (outside-path.mjs).
const PARTS_MEET_M = [-14010, -9000, -3705, -1050, 200, 6000, 12000, 17000, 19900, 22500, 24250, 30000, 33600, 35200, 38760, 41400];
const PROCESSES = 4;
const HZ = 20;
const LOOK_EVERY = 3; // frames
const CRUISE = 0.96; // of the speed limit
const AROUND_M = 700; // of the world before and after what is ridden
const TIGHT_M = 0.7; // nearer to something than this the camera is against it
const STRUCK_TOGETHER_M = 40;
const STRUCK_M = 0.3; // and than this it goes into it
const CAR_TALL_M = 3.3;
export const LEAD_M = 500; // ridden before the part, so the view is where it would be
const CELL_M = 20;
const REACH_M = 45; // from the track: what stands farther off is seldom between it and a camera
const ROOFTOPS = /buildings/; // as models.js has them, and the next
const GROUND = /:(red_ground_near_s-?\d|red_ground_far_|far_ground|ag_ortho|oa_bank)/;
const SEEN_THROUGH = /fence|chainlink|glass|mesh|screen|leaf|clear$|^:tunnel_lamp_glow_blue_halo$/; // wire, panes, leaves and the glow round a blue light
const LEAVES = /leaf|ivy/;
const LEAVES_HIDE = 3; // this many cards of leaves one behind another let an eighth through
const CROWN_M = 20; // from the track: Outside and Trackside stand no farther off it than this
const IN_CROWN = { withinM: 12, rays: [14, 9], through: 0.5, most: 0.5 }; // leaves this near are over the picture: each card of them lets about half through, and this much of the picture is most of it
const PRESS = { everyM: 20, angles: 4, settleS: 1.5 }; // Trackside is chosen this often along the line, and E pressed until it comes round
const NOT_READ = /far_|water|mileposts|roads_outer/;
export const RIDES = [['outside', 1], ['outside', -1], ['trackside', 1]];
const SHOWS = { everyM: 5, least: 2, well: 6, size: { outside: 0.025, trackside: 0.06 } }; // the train is in the picture when this many places along it are, and well in it with so many; a car's height is this share of the picture there. From the platform at MacArthur a train under 0.06 was a speck
const BODY = [[1.3, 3.25], [-1.3, 3.25], [1.6, 2], [-1.6, 2], [0, 2.4]]; // [left, up] of the points looked at

export async function lineOf(way) {
  const data = await loadChained(LINES.find((line) => line.id === 'red').directions[way === 'north' ? 0 : 1].centerlineUrl, json);
  const track = createTrack(data);
  return { data, track, sections: sectionsAlong(await json(AUDIO.sectionsUrl), data), points: createTrackPoints(track) };
}

/** What stands near the two tracks between two places of the models' arclength: {solid, ground, leaves}, meshes a ray finds its way in quickly. */
export async function worldNear(lines, m0, m1) {
  const cells = new Set();
  const crowns = new Set();
  const n = Math.ceil(REACH_M / CELL_M);
  for (const { track } of lines) for (let s = track.start; s < track.length; s += CELL_M / 2) {
    const m = track.modelS(s);
    if (m < m0 || m > m1) continue;
    const [x, , z] = track.at(s);
    for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) {
      const cell = (Math.floor(x / CELL_M) + i) * 100003 + Math.floor(z / CELL_M) + j;
      cells.add(cell);
      if (Math.max(Math.abs(i), Math.abs(j)) * CELL_M <= CROWN_M) crowns.add(cell);
    }
  }
  const lists = { solid: [], ground: [], leaves: [] };
  const { models } = await json('sf/models.json');
  for (const { url, s0, s1, route } of models) {
    if (s0 > m1 || s1 < m0 || NOT_READ.test(url) || (route && route !== 'red')) continue;
    const glb = readGlb(new URL(url, ASSETS));
    eachTriangle(glb, (a, b, c, name) => {
      const material = name.slice(name.lastIndexOf(':'));
      if (LEAVES.test(material)) {
        if (crowns.has(Math.floor(a[0] / CELL_M) * 100003 + Math.floor(a[2] / CELL_M))) lists.leaves.push(...a, ...b, ...c);
        return;
      }
      if (SEEN_THROUGH.test(material)) return;
      const x0 = Math.floor(Math.min(a[0], b[0], c[0]) / CELL_M), x1 = Math.floor(Math.max(a[0], b[0], c[0]) / CELL_M);
      const z0 = Math.floor(Math.min(a[2], b[2], c[2]) / CELL_M), z1 = Math.floor(Math.max(a[2], b[2], c[2]) / CELL_M);
      if ((x1 - x0) * (z1 - z0) > 400) return;
      let near = false;
      for (let x = x0; x <= x1 && !near; x++) for (let z = z0; z <= z1 && !near; z++) near = cells.has(x * 100003 + z);
      if (!near) return;
      lists.solid.push(...a, ...b, ...c);
      if (GROUND.test(name) && !ROOFTOPS.test(name)) lists.ground.push(...a, ...b, ...c);
    }, { instanced: true });
  }
  const mesh = (list) => {
    const geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(Float32Array.from(list), 3));
    const made = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.FrontSide }));
    made.raycast = acceleratedRaycast;
    if (list.length) geometry.boundsTree = new MeshBVH(geometry);
    return made;
  };
  return { solid: mesh(lists.solid), ground: mesh(lists.ground), leaves: mesh(lists.leaves) };
}

/** Whether anything is this near a point. The search may return something farther off, so the distance counts. */
export const within = (tree, point, metres) => (tree?.closestPointToPoint(point, {}, 0, metres)?.distance ?? Infinity) < metres;

/** Whether something stands in a ray's way before `far`: anything solid, or so many leaves that little shows through. */
export function blocked(solid, leaves, ray, far) {
  if (solid.geometry.boundsTree?.raycastFirst(ray, THREE.DoubleSide, 0, far)) return true;
  return (leaves?.geometry.boundsTree?.raycast(ray, THREE.DoubleSide, 0, far).length ?? 0) >= LEAVES_HIDE;
}

/** How much of the train shows from the camera, with its front at s: at how many places along it, large enough and with nothing between. */
export function createEye({ track, points }, solid, least = SHOWS.size.outside, leaves = null) {
  const at = new THREE.Vector3();
  const flat = new THREE.Vector3();
  const seen = new THREE.Matrix4();
  const ray = new THREE.Ray();
  return function placesSeen(camera, s) {
    seen.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse.copy(camera.matrixWorld).invert());
    const tall = CAR_TALL_M / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
    const shows = (place) => ([l, h]) => {
      flat.copy(points.at(place, [0, l, h], at)).applyMatrix4(seen);
      if (Math.abs(flat.x) > 0.98 || Math.abs(flat.y) > 0.98 || Math.abs(flat.z) > 1) return false;
      const far = ray.direction.subVectors(at, ray.origin.copy(camera.position)).length();
      ray.direction.divideScalar(far);
      return tall / far >= least && !blocked(solid, leaves, ray, far - 0.3);
    };
    let count = 0;
    for (let d = 1; d < TRAIN.lengthM && count < SHOWS.well; d += SHOWS.everyM) if (s - d > track.start && BODY.some(shows(s - d))) count += 1;
    return count;
  };
}

/** How much of the picture is leaves close to the camera, 0 to 1. */
export function createLeafEye(leaves) {
  const tree = leaves.geometry.boundsTree;
  const ray = new THREE.Ray();
  const [across, down] = IN_CROWN.rays;
  return function leafShare(camera) {
    if (!within(tree, camera.position, IN_CROWN.withinM / 2)) return 0;
    let share = 0;
    for (let i = 0; i < across; i++) for (let j = 0; j < down; j++) {
      ray.origin.copy(camera.position);
      ray.direction.set(((i + 0.5) / across) * 2 - 1, ((j + 0.5) / down) * 2 - 1, 0.5).unproject(camera).sub(camera.position).normalize();
      share += 1 - IN_CROWN.through ** tree.raycast(ray, THREE.DoubleSide, 0, IN_CROWN.withinM).length;
    }
    return share / (across * down);
  };
}

/** Whether something lies between two points: the camera would go through it. */
const between = new THREE.Ray();
export function passes(tree, a, b) {
  const long = a.distanceTo(b);
  if (!tree || long < 0.01) return false;
  between.origin.copy(a);
  between.direction.subVectors(b, a).divideScalar(long);
  return Boolean(tree.raycastFirst(between, THREE.DoubleSide, 0, long));
}

/**
 * Ride one view over a part of the line. gone: the stretches with no train, {from, to: of its front, seconds, eyes: the track beside the
 * camera}; seconds: how long the ride was, showed no train or little of it, or stood against something; struck: where Outside's camera went through something, or as good as. each: called at every look.
 */
export function rideAlong(line, world, [view, end], from, to, { leadM = LEAD_M, each } = {}) {
  const { data, track, sections } = line;
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, track, sections, data, { now: () => t, calm: () => false });
  const { camera } = cameras;
  camera.aspect = 1.6;
  camera.updateProjectionMatrix();
  cameras.keepOver(() => [world.ground]);
  const placesSeen = createEye(line, world.solid, SHOWS.size[view], view === 'trackside' ? world.leaves : null);
  const leafShare = createLeafEye(world.leaves);
  const tree = world.solid.geometry.boundsTree;
  const first = Math.max(from - leadM, track.start + TRAIN.lengthM + 5);
  cameras.update(first);
  cameras.show(view);
  cameras.update(first);
  if (end < 0) cameras.nextSpot();
  const spotAt = view === 'trackside' ? tracksideSpots(track, data) : () => undefined;
  const gone = [];
  const leafy = [];
  const seconds = { all: 0, hidden: 0, little: 0, tight: 0, leaves: 0 };
  const struck = [];
  const trees = [tree, world.leaves.geometry.boundsTree];
  const eye = new THREE.Vector3();
  let lastEye = null; // where the camera was at the last look, unless it was dark since
  let run = null;
  let crown = null;
  let frame = 0;
  for (let s = first; s < Math.min(to, track.length - 5); frame++) {
    s += (CRUISE * track.limitAt(s)) / HZ;
    t += 1 / HZ;
    cameras.update(s);
    const dark = Number(canvas.style.opacity || 1) < 0.5;
    if (dark) lastEye = null;
    if (s < from || frame % LOOK_EVERY || dark) continue; // in the dark there is nothing to see
    if (view === 'outside') {
      eye.copy(camera.position);
      if (trees.some((t) => within(t, eye, STRUCK_M) || (lastEye && passes(t, lastEye, eye)))) {
        if (struck.length && s - struck.at(-1).to < STRUCK_TOGETHER_M) struck.at(-1).to = s;
        else struck.push({ from: s, to: s, seconds: 0 });
        struck.at(-1).seconds += LOOK_EVERY / HZ;
      }
      lastEye = (lastEye ?? new THREE.Vector3()).copy(eye);
    }
    const count = placesSeen(camera, s);
    const step = LOOK_EVERY / HZ;
    seconds.all += step;
    if (count < SHOWS.least) seconds.hidden += step;
    else if (count < SHOWS.well) seconds.little += step;
    if (within(tree, camera.position, TIGHT_M)) seconds.tight += step;
    const share = leafShare(camera);
    if (share < IN_CROWN.most) crown = null;
    else {
      seconds.leaves += step;
      if (!crown) leafy.push((crown = { from: s, to: s, seconds: 0, eyes: [], spot: spotAt(cameras.s) }));
      Object.assign(crown, { to: s, seconds: crown.seconds + step });
      crown.eyes.push(nearestTrackS(track, camera.position, s - TRAIN.lengthM / 2, 400));
    }
    each?.({ camera, cameras, count, s });
    if (count >= SHOWS.least) {
      run = null;
      continue;
    }
    if (!run) gone.push((run = { from: s, to: s, seconds: 0, t, eyes: [], spot: spotAt(cameras.s) }));
    Object.assign(run, { to: s, seconds: t - run.t + step });
    run.eyes.push(nearestTrackS(track, camera.position, s - TRAIN.lengthM / 2, 400));
  }
  return { gone, leafy, struck, seconds };
}

/** Trackside chosen every few metres, and E pressed until it comes round: the stretches where the same press shows no train, {from, to: of its front, press}. */
export function pressAlong(line, world, from, to) {
  let t = 0;
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const cameras = createCameras(canvas, line.track, line.sections, line.data, { now: () => t, calm: () => false });
  const { camera } = cameras;
  camera.aspect = 1.6;
  camera.updateProjectionMatrix();
  const placesSeen = createEye(line, world.solid, 0, world.leaves);
  const settle = (s) => {
    for (let i = 0; i < 3; i++) (t += PRESS.settleS / 3, cameras.update(s));
    camera.updateMatrixWorld();
  };
  const blind = [];
  for (let s = Math.max(from, line.track.start + TRAIN.lengthM + 5); s < Math.min(to, line.track.length - 5); s += PRESS.everyM) {
    cameras.show('cab');
    settle(s);
    cameras.show('trackside');
    settle(s);
    const first = camera.position.clone();
    for (let press = 0; press < PRESS.angles; press++) {
      if (press) {
        if (cameras.spot === null) break;
        cameras.nextSpot();
        settle(s);
        if (camera.position.distanceTo(first) < 0.05) break;
      }
      if (placesSeen(camera, s) >= SHOWS.least) continue;
      const run = blind.find((b) => b.press === press && s - b.to < PRESS.everyM * 1.5);
      if (run) run.to = s;
      else blind.push({ from: s, to: s, press });
    }
  }
  return blind;
}

/** Both tracks, and what stands near them between these places of the models' arclength. */
export async function worldFor(m0, m1) {
  const lines = { north: await lineOf('north'), south: await lineOf('south') };
  return { lines, world: await worldNear(Object.values(lines), m0 - LEAD_M - AROUND_M, m1 + LEAD_M + AROUND_M) };
}

/** That part in the line's own arclength, [from, to], or null. Past a reversal the line runs back over it, which is left out. */
export function partOf({ track }, m0, m1) {
  let range = null;
  for (let s = track.start; s < track.length; s += 10) {
    const m = track.modelS(s);
    if (m < m0 || m >= m1 || track.modelDir * (track.modelS(s + 1) - m) < 0) continue;
    range = [range?.[0] ?? s, s + 10];
  }
  return range;
}

/** Which of Trackside's spots is this far along the line. */
function tracksideSpots(track, data) {
  const { spots, nearer } = createPlaces(track, data);
  return (s) => [...spots, ...nearer].find((p) => Math.abs(Math.min(p.s, p.from + 1) - s) < 0.01);
}

/** One part of the line on both tracks, for each of these train lengths: every view with the first, only Outside with the others. */
export async function part(m0, m1, lengths) {
  const { lines, world } = await worldFor(m0, m1);
  const found = [];
  for (const cars of lengths) for (const [way, line] of Object.entries(lines)) {
    setCars(cars);
    const range = partOf(line, m0, m1);
    if (range) for (const ride of RIDES) {
      if (cars !== lengths[0] && ride[0] !== 'outside') continue;
      const { gone, leafy, struck } = rideAlong(line, world, ride, ...range);
      for (const [what, list] of [['train', gone], ['leaves', leafy], ['struck', struck]]) for (const { eyes, spot, t, ...stretch } of list) found.push({ cars, way, view: ride[0], end: ride[1], what, ...stretch });
    }
    if (range && cars === lengths[0]) for (const stretch of pressAlong(line, world, ...range)) found.push({ cars, way, view: 'trackside', end: 1, what: 'pressed', seconds: 0, ...stretch });
  }
  return found;
}

/** Everything a script finds on the whole line, run on its parts in several processes: `node script m0 m1` prints a list. */
export async function inParts(script, cars = CAR_COUNTS.default) {
  const { track } = await lineOf('north');
  const ends = [track.start, ...PARTS_MEET_M, track.length];
  const parts = ends.slice(1).map((to, i) => [ends[i], to]);
  const found = [];
  await Promise.all(Array.from({ length: PROCESSES }, async () => {
    for (let next = parts.pop(); next; next = parts.pop()) found.push(...await inOwnProcess(script, [...next, cars]));
  }));
  return found;
}
const inOwnProcess = (script, range) => new Promise((done, fail) => {
  const child = spawn(process.execPath, [fileURLToPath(script), ...range.map(String)], { stdio: ['ignore', 'pipe', 'inherit'] });
  let out = '';
  child.stdout.on('data', (data) => (out += data));
  child.on('close', (code) => (code === 0 ? done(JSON.parse(out)) : fail(new Error(`${range}: exit ${code}`))));
});

/** `cars`: one train length, or several with commas between, which share the loaded models. Every stretch of the line where a view shows no train (what: 'train'), is full of leaves ('leaves') or goes through something ('struck'), the longest first. */
export const wholeLine = async (cars) => (await inParts(import.meta.url, cars)).sort((p, q) => q.seconds - p.seconds);

export const describe = ({ way, view, end, from, to, seconds }) => `${seconds.toFixed(1)} s  ${way} ${view}${view === 'outside' ? (end > 0 ? ' front' : ' rear') : ''}, front at ${from.toFixed(0)} to ${to.toFixed(0)}`;

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  if (process.argv.length > 3) {
    console.log(JSON.stringify(await part(Number(process.argv[2]), Number(process.argv[3]), process.argv[4].split(',').map(Number))));
  }
  else {
    const found = await wholeLine(process.argv[2]);
    for (const [what, title] of [['train', 'no train'], ['leaves', 'leaves'], ['struck', 'through something']]) for (const [view, end] of RIDES) {
      const own = found.filter((f) => f.what === what && f.view === view && f.end === end);
      console.log(`\n${title}, ${view} ${end > 0 ? 'front' : 'rear'}: ${own.length} stretches, ${own.reduce((sum, f) => sum + f.seconds, 0).toFixed(0)} s in all`);
      for (const f of own.filter((f, i) => i < 5 || f.seconds >= 1)) console.log(`  ${describe(f)}`);
    }
  }
  process.exit(0);
}
