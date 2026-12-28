// Plans the path of Outside's camera along the Red Line, both ways and at both ends of the train: every STEP_M of track it picks how far
// left and how high the camera stands, so that nothing solid and no leaves lie on its way from one place to the next, the train shows, and it stays
// as near the usual angle and moves as little as it can. The cheapest way through such a grid is found one row at a time (dynamic programming).
//   node scripts/outside-path.mjs        writes src/views/pathTable.js, about a minute, in four processes
// Run it again after walls, ground, bridges or trees beside the line have changed.
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { createCameras } from '../test/cameraStage.js'; // stands in for the browser
import { TRAIN } from '../src/config.js';
import { openStretches } from '../src/environment.js';
import { createSpaces, FREE_FLOOR_ABOVE_RAIL_M, overCars } from '../src/outsideView.js';
import { createPlaces, rounded } from '../src/views/places.js';
import { createEye, createLeafEye, inParts, LEAD_M, lineOf, partOf, passes, within, worldFor } from './train-in-sight.mjs';

const STEP_M = 6;
const HOME = [-28, 8, 8]; // as in views/outside.js, and the next
const CENTRE = { behindM: 11, heightM: 2.2 };
const LEFT = Array.from({ length: 17 }, (_, i) => 8 - i);
const UP = [8, 9, 7, 6, 5, 4, 3];
const ROUND_M = 180; // before and after what is in the way
const HOLD_M = 28;
const IN_SIGHT = 3; // the train is, with this many places along it in the picture: one more than train-in-sight.mjs asks
const WAIT_M = 25;
const TURNS = 8;
const CHECK_M = 1.5;
const TOUCH_M = 0.45;
const ROOM = { solid: [1.1, 0.7, 0.45], leaves: [1.4, 0.9, 0.5] }; // nearer to something than these it is near it, close to it and against it
const OPPOSITE_M = 2.5; // lower than HIGH_M it stays this far from the middle of the opposite track: half a car, and room
const HIGH_M = 5;
const ROOF = { besideM: 2, underM: 5 }; // so near the middle of its own track and so low, the roof of the car under it fills half the picture
const GROUND_CLEAR_M = 1;
const COST = { through: 500, against: 60, close: 8, near: 2, hidden: 60, roof: 20, little: 1.5, leaves: 15, off: [0.05, 0.05], move: 0.6, held: 8, again: 200 }; // against, close, near: a look; hidden, little, leaves, off: a second, off for each metre from the usual angle; move: the square of the metres in one step, held: where the rounded path touched something; again: to stand where it did so or lost the train
const CRUISE = 0.96;
const nodes = LEFT.flatMap((l) => UP.map((h) => [l, h]));
const indexOf = new Map(nodes.map(([l, h], i) => [`${l},${h}`, i]));
const near = nodes.map(([l, h]) => [-2, -1, 0, 1, 2].flatMap((dl) => [-1, 0, 1].map((dh) => indexOf.get(`${l + dl},${h + dh}`))).filter((i) => i !== undefined));
const homeNode = indexOf.get(`${HOME[1]},${HOME[2]}`);

function planner(line, world, opposite, end) {
  const { data, track, sections, points } = line;
  const places = createPlaces(track, data);
  const { sky } = createSpaces(sections, openStretches(sections, data), track.stations, [track.start, track.length]);
  /** The stretch of open air the car it looks at is in, with the camera here at s; elsewhere it stands in a place of its own. */
  const airAt = (s) => sky.findIndex(([a, b]) => { const at = s - end * (HOME[0] + CENTRE.behindM); return at >= a && at <= b; });
  const canvas = Object.assign(new EventTarget(), { style: {}, clientWidth: 1440, clientHeight: 900 });
  const { camera } = createCameras(canvas, track, sections, data, { now: () => 0, calm: () => false });
  const looking = new THREE.PerspectiveCamera(camera.fov, 1.6, 0.1, 5000);
  const placesSeen = createEye(line, world.solid);
  const leafShare = createLeafEye(world.leaves);
  const [solid, leaves, ground] = [world.solid, world.leaves, world.ground].map((mesh) => mesh.geometry.boundsTree);
  const ray = new THREE.Ray();
  const centre = new THREE.Vector3();
  const DOWN = new THREE.Vector3(0, -1, 0);
  /** Where the camera is with this angle at s, the track beside it, as outside.js puts it. */
  function eyeAt(s, [l, h]) {
    const { share, angle } = places.under(s);
    const at = [HOME[0] + (angle[0] - HOME[0]) * share, l + (angle[1] * end - l) * share, h + (angle[2] - h) * share ** 3];
    points.at(s - end * (HOME[0] + CENTRE.behindM), [0, 0, CENTRE.heightM], centre);
    const eye = centre.clone().addScaledVector(points.tangent, end * (at[0] + CENTRE.behindM)).addScaledVector(points.left, end * at[1]);
    eye.y += at[2] - CENTRE.heightM;
    const [left, up] = points.off(eye, s);
    eye.y += overCars(left, Math.max(up, FREE_FLOOR_ABOVE_RAIL_M)) - up;
    ray.origin.copy(eye).y += 300;
    ray.direction.copy(DOWN);
    const hit = ground?.raycastFirst(ray, THREE.FrontSide, 0, 300 + GROUND_CLEAR_M);
    if (hit) eye.y = Math.max(eye.y, hit.point.y + GROUND_CLEAR_M);
    return { eye, low: up < HIGH_M, onRoof: Math.abs(left) < ROOF.besideM && up < ROOF.underM };
  }
  /** Whether it waits here, at a tunnel's mouth, while the train goes in or comes out. */
  const waitsAt = (s) => airAt(s + end * STEP_M) !== airAt(s);
  /** What it costs to stand there: [the cost, the camera, whether the train is out of sight]. */
  function stand(s, angle) {
    const { eye, low, onRoof } = eyeAt(s, angle);
    const seconds = STEP_M / (CRUISE * track.limitAt(s));
    let cost = (Math.abs(angle[0] - HOME[1]) * COST.off[0] + Math.abs(angle[1] - HOME[2]) * COST.off[1]) * seconds;
    if (low && opposite.some(([x, y, z]) => Math.hypot(x - eye.x, z - eye.z) < OPPOSITE_M && Math.abs(eye.y - y - CENTRE.heightM) < HIGH_M)) return [cost + COST.through, eye];
    for (const [tree, room] of [[solid, ROOM.solid], [leaves, ROOM.leaves]]) {
      if (!tree) continue;
      const far = tree.closestPointToPoint(eye, {}, 0, room[0])?.distance ?? Infinity;
      cost += far < room[2] ? COST.against : far < room[1] ? COST.close : far < room[0] ? COST.near : 0;
    }
    if (onRoof) cost += COST.roof * seconds;
    if (cost > COST.against) return [cost, eye];
    looking.position.copy(eye);
    looking.lookAt(centre.copy(points.at(s - end * (HOME[0] + CENTRE.behindM), [0, 0, CENTRE.heightM], centre)));
    looking.updateProjectionMatrix();
    looking.updateMatrixWorld();
    const front = end > 0 ? s - HOME[0] : s + HOME[0] + TRAIN.lengthM;
    const count = placesSeen(looking, front);
    if (count < IN_SIGHT) cost += COST.hidden * seconds;
    else if (count < 6) cost += COST.little * seconds;
    if (waitsAt(s)) for (let on = WAIT_M; on < TRAIN.lengthM - WAIT_M; on += WAIT_M) if (placesSeen(looking, front + end * on) < IN_SIGHT) cost += (COST.hidden * WAIT_M) / STEP_M * seconds;
    if (leaves) cost += leafShare(looking) * COST.leaves * seconds;
    return [cost, eye, count < IN_SIGHT];
  }
  const middle = new THREE.Vector3();
  const through = (a, b) => {
    if (passes(solid, a, b) || passes(leaves, a, b)) return COST.through;
    middle.lerpVectors(a, b, 0.5);
    return [2, 1].map((i) => within(solid, middle, ROOM.solid[i]) || within(leaves, middle, ROOM.leaves[i])).reduce((cost, is, k) => (cost || !is ? cost : [COST.against, COST.close][k]), 0);
  };
  /** Whether the way from a to b goes through something or comes TOUCH_M near it. */
  const touches = (a, b) => passes(solid, a, b) || passes(leaves, a, b) || within(solid, b, TOUCH_M) || within(leaves, b, TOUCH_M);
  return { stand, through, airAt, eyeAt, touches };
}

/** The same two, each place and each step worked out once. */
function remembered({ stand, through }) {
  const once = (made, key, make) => made.get(key) ?? made.set(key, make()).get(key);
  const [stood, gone] = [new Map(), new Map()];
  return {
    stand: (s, angle) => once(stood, `${s},${angle}`, () => stand(s, angle)),
    through: (a, b) => once(once(gone, a, () => new Map()), b, () => through(a, b)),
  };
}

/** How the path does once it is rounded as places.js rounds it: its cost, and where it touches something or loses the train. */
function rode(path, { stand, eyeAt, touches }) {
  const bad = [];
  let cost = 0;
  let last = null;
  for (let s = path[0][0]; s <= path.at(-1)[0]; s += CHECK_M) {
    const { eye } = eyeAt(s, rounded(path, s));
    if (touches(last ?? eye, eye)) {
      bad.push(s);
      cost += COST.through;
    }
    last = eye;
  }
  for (const [s] of path) {
    const [own, , hidden] = stand(s, rounded(path, s));
    cost += own;
    if (hidden) bad.push(s);
  }
  return { cost, bad };
}

/** The cheapest way through these places of the track, as [[s, left, up], ...], from the usual angle and back to it unless that end is a tunnel's mouth. */
function cheapest({ stand, through }, list, [fromMouth, toMouth], held, again) {
  let best = null; // for each node of the last row: the cost to get there
  let last = null;
  const from = [];
  for (const s of list) {
    const row = nodes.map((angle) => stand(s, angle));
    const usualOnly = (s === list[0] && !fromMouth) || (s === list.at(-1) && !toMouth);
    const cost = row.map(([own], i) => (usualOnly && i !== homeNode ? Infinity : own + (again.get(`${s},${i}`) ?? 0)));
    if (best) from.push(nodes.map((angle, i) => {
      const ways = near[i].map((j) => [best[j] + (held.has(s) ? COST.held : COST.move) * ((nodes[j][0] - angle[0]) ** 2 + (nodes[j][1] - angle[1]) ** 2), j]).sort((p, q) => p[0] - q[0]);
      let found = [Infinity, i];
      for (const [sum, j] of ways) {
        if (sum >= found[0]) break;
        const all = sum + through(last[j][1], row[i][1]);
        if (all < found[0]) found = [all, j];
      }
      cost[i] += found[0];
      return found[1];
    }));
    best = cost;
    last = row;
  }
  let i = best.indexOf(Math.min(...best));
  const way = [i];
  for (const row of from.reverse()) way.push((i = row[i]));
  return { path: way.reverse().map((k, n) => [list[n], ...nodes[k]]) };
}

export async function plan(m0, m1) {
  const { lines, world } = await worldFor(m0, m1);
  const found = [];
  for (const [way, line] of Object.entries(lines)) {
    const { track } = line;
    const range = partOf(line, m0, m1);
    if (!range) continue;
    const other = lines[way === 'north' ? 'south' : 'north'].track;
    const opposite = [];
    for (let s = other.start; s < other.length; s += 1) if (other.modelS(s) > m0 - LEAD_M && other.modelS(s) < m1 + LEAD_M) opposite.push(other.at(s).slice(0, 3));
    for (const end of [1, -1]) {
      const list = [];
      for (let s = range[0]; s < range[1]; s += STEP_M) list.push(s);
      const planned = planner(line, world, opposite, end);
      const { stand, through, airAt } = planned;
      const air = list.map(airAt);
      const usual = list.map((s, i) => (air[i] < 0 ? [0, null] : stand(s, HOME.slice(1))));
      const bad = usual.map(([cost, eye], i) => cost > 0.5 || (i > 0 && air[i] >= 0 && air[i] === air[i - 1] && through(usual[i - 1][1], eye) > 0));
      const round = Math.ceil(ROUND_M / STEP_M);
      const open = list.map((_, i) => air[i] >= 0 && bad.slice(Math.max(i - round, 0), i + round + 1).some(Boolean));
      for (let i = 0; i < list.length; i++) {
        if (!open[i]) continue;
        let j = i;
        while (j + 1 < list.length && open[j + 1] && air[j + 1] === air[i]) j += 1;
        const mouths = [airAt(list[i] - STEP_M) !== air[i], airAt(list[j] + STEP_M) !== air[j]];
        const stretch = list.slice(i, j + 1);
        const known = remembered({ stand, through });
        const held = new Set();
        const again = new Map();
        let best = { cost: Infinity };
        for (let turn = 0; turn < TURNS; turn++) {
          const { path } = cheapest(known, stretch, mouths, held, again);
          const { cost, bad } = rode(path, planned);
          if (cost < best.cost) best = { cost, path };
          if (!bad.length) break;
          for (const [s, l, h] of path) {
            const off = Math.min(...bad.map((hit) => Math.abs(hit - s)));
            if (off < HOLD_M + STEP_M) held.add(s);
            const key = `${s},${indexOf.get(`${l},${h}`)}`;
            if (off < STEP_M) again.set(key, (again.get(key) ?? 0) + COST.again);
          }
        }
        const { path, cost: total } = best;
        // It stands still at a mouth, and the path is rounded: the last angle holds a little farther.
        if (mouths[0]) path.unshift([path[0][0] - HOLD_M, ...path[0].slice(1)]);
        if (mouths[1]) path.push([path.at(-1)[0] + HOLD_M, ...path.at(-1).slice(1)]);
        const rows = path.map(([s, l, h]) => [Math.round(track.modelS(s)), l, h]).sort((p, q) => p[0] - q[0]);
        found.push({ way, end, total, rows });
        i = j;
      }
    }
  }
  return found;
}

/** Only the rows where the path turns. */
export const corners = (rows) => rows.filter((row, i) => {
  if (!i || i === rows.length - 1) return true;
  const steepness = ([m0, ...from], [m1, ...to]) => to.map((v, k) => (v - from[k]) / (m1 - m0));
  const after = steepness(row, rows[i + 1]);
  return steepness(rows[i - 1], row).some((v, k) => Math.abs(v - after[k]) > 0.001);
});

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  if (process.argv.length > 3) {
    console.log(JSON.stringify(await plan(Number(process.argv[2]), Number(process.argv[3]))));
    process.exit(0);
  }
  const found = await inParts(import.meta.url);
  const rows = (way, end) => corners(found.filter((f) => f.way === way && f.end === end).flatMap((f) => f.rows).sort((p, q) => p[0] - q[0]));
  for (const f of found.filter(({ total }) => total > 60)) console.log(`${f.way} ${f.end > 0 ? 'front' : 'rear'} camera at ${f.rows[0][0]} to ${f.rows.at(-1)[0]}: cost ${f.total.toFixed(0)}`);
  writeFileSync(new URL('../src/views/pathTable.js', import.meta.url), [
    '// Written by scripts/outside-path.mjs from the models. Change the script, not this file.',
    "// The path of Outside's camera at the front and at the rear end of the train: [forward arclength of the track beside it, metres to the train's left seen",
    '// from that end, metres over the rail], where it turns. Clear of walls, decks and trees, and with the train in sight.',
    'export const PATH = {',
    ...['north', 'south'].flatMap((way) => [`  ${way}: {`, ...[['front', 1], ['rear', -1]].flatMap(([name, end]) => {
      const text = rows(way, end).map((row) => `[${row.join(', ')}]`);
      return [`    ${name}: [`, ...Array.from({ length: Math.ceil(text.length / 10) }, (_, i) => `      ${text.slice(i * 10, i * 10 + 10).join(', ')},`), '    ],'];
    }), '  },']),
    '};', ''].join('\n'));
}
