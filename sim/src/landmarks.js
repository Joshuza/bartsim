// The landmarks: buildings and bridges a local knows by sight, each modelled after the real one in Blender
// (blender/landmark_kit.py). assets/landmarks/landmarks.json lists them, with where each stands, a close-up
// model and a plain one for far away, and the outlines of the plain buildings it stands in for.
//
// Two jobs here: leave those plain buildings out of the scenery as it loads (leaveRoom), and show each
// landmark at the right level for how far the camera is from it (createLandmarks).
import { BufferAttribute, Vector3 } from 'three';
import { fetchAsset } from './fetchAsset.js';
import { addContainerSteel } from './containerSteel.js';
import { addFloodlight, addLandmarkGlass, GLASS } from './landmarkGlass.js';
import { addWallWear } from './wallWear.js';
import { createRest } from './nextFrame.js';
import { lightAs } from './placeLight.js';
import { unlessStalled } from './steadyFetch.js';
import { castsShadow, drawAsDecal, SUN_SHADOW } from './sunShadows.js';

const INDEX_URL = '/landmarks/landmarks.json';
// The shader chunk in placeLight.js reads this: a landmark fades into the haze only this far, so the San
// Francisco skyline still stands out pale blue across the bay, 8 km off, as in the cab film at West Oakland.
const HAZE_SHARE = '0.4';
const LOAD_EARLY_M = 400; // fetch a level this long before it is due
const KEEP_M = 60; // and hold on to the close-up this much longer, so it never flips back and forth

// The materials the plain buildings are drawn with. The ground, the roads, the trees and the track are never cut.
const BUILDINGS = /^(far_city|far_walls|oa_coloured|oa_facade|oa_glass|oa_plaster|oa_deck_opening|red_ground_wall)/;
// Three of those draw a building as a closed box. It goes whole or stays whole, as half a box looks broken.
const BOXES = /^(far_city|far_walls|red_ground_wall)/;
const CLOSE_M = 1; // a wall stands on its outline, so its middle may fall just outside it
const STEP = 500; // triangles sorted before asking whether this frame has had its share
const BOX_REACH_M = 450; // the longest box, an airport terminal, so that a box touching a plot is seen whole

/** The landmark list, or an empty one when it was never built. */
export async function loadLandmarkList() {
  const response = await unlessStalled(fetchAsset(INDEX_URL)).catch(() => null);
  if (!response?.ok || !response.headers.get('content-type')?.includes('json')) return [];
  const { landmarks } = await response.json().catch(() => ({}));
  return Array.isArray(landmarks) ? landmarks : [];
}

/** Whether (x, y) is inside an outline or within a margin of its edge. */
export function standsOn(outline, x, y, margin) {
  let inside = false;
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i, i += 1) {
    const [ax, ay] = outline[j];
    const [bx, by] = outline[i];
    if (ay > y !== by > y && x < ax + ((y - ay) * (bx - ax)) / (by - ay)) inside = !inside;
    const [dx, dy] = [bx - ax, by - ay];
    const t = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
    const offX = x - ax - t * dx, offY = y - ay - t * dy;
    if (Math.sqrt(offX * offX + offY * offY) <= margin) return true;
  }
  return inside;
}

/**
 * Sorts triangles into boxes: the ones that share a corner belong to one box.
 * @param {{at: number, corners: number[][]}[]} triangles each with its three corners as [x, y, height]
 * @param {() => Promise<void>} rest
 */
async function boxesOf(triangles, rest) {
  const boxAt = new Map(); // from a corner to the box it is on
  const boxes = new Set();
  for (const [n, triangle] of triangles.entries()) {
    if (n % STEP === 0) await rest();
    const keys = triangle.corners.map((p) => p.join());
    const touching = [...new Set(keys.map((key) => boxAt.get(key)).filter(Boolean))];
    const [box = { triangles: [], keys: [] }, ...others] = touching.sort((p, q) => q.keys.length - p.keys.length);
    for (const other of others) {
      box.triangles.push(...other.triangles);
      box.keys.push(...other.keys);
      for (const key of other.keys) boxAt.set(key, box);
      boxes.delete(other);
    }
    box.triangles.push(triangle);
    box.keys.push(...keys);
    for (const key of keys) boxAt.set(key, box);
    boxes.add(box);
  }
  return [...boxes];
}

const within = (plot, x, y, margin) => x > plot.x0 - margin && x < plot.x1 + margin && y > plot.y0 - margin && y < plot.y1 + margin;

/** Whether a box stands on a plot: its middle does, or a point halfway from there to a corner. A neighbour only touches it. */
function boxStandsOn(plots, { triangles }) {
  const corners = triangles.flatMap((t) => t.corners);
  const [xs, ys] = [corners.map((p) => p[0]), corners.map((p) => p[1])];
  const middle = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  return [middle, ...corners].some((corner) => {
    const [x, y] = [0, 1].map((k) => (middle[k] + corner[k]) / 2);
    return plots.some((p) => within(p, x, y, 0) && standsOn(p.outline, x, y, 0));
  });
}

/** Take the triangles that stand on one of the `plots` out of a mesh. */
async function cut(mesh, plots, rest) {
  const point = new Vector3();
  const { geometry } = mesh;
  if (!geometry.index || mesh.isInstancedMesh) return;
  geometry.computeBoundingSphere();
  point.copy(geometry.boundingSphere.center).applyMatrix4(mesh.matrixWorld);
  const reach = geometry.boundingSphere.radius * mesh.matrixWorld.getMaxScaleOnAxis() + CLOSE_M;
  const near = plots.filter((p) => within(p, point.x, -point.z, reach));
  if (!near.length) return;
  const boxes = BOXES.test(mesh.material.name);
  const { index, attributes: { position } } = geometry;
  const c = new Float64Array(9); // a triangle's corners, x, y and height each; most stand near no plot, so no lists are made for them
  const gone = new Set(); // the first index of each triangle to leave out
  const maybe = [];
  for (let i = 0; i < index.count; i += 3) {
    if (i % (3 * STEP) === 0) await rest();
    for (let k = 0; k < 3; k++) {
      point.fromBufferAttribute(position, index.getX(i + k)).applyMatrix4(mesh.matrixWorld);
      c[3 * k] = point.x;
      c[3 * k + 1] = -point.z;
      c[3 * k + 2] = point.y;
    }
    const x = (c[0] + c[3] + c[6]) / 3, y = (c[1] + c[4] + c[7]) / 3;
    if (boxes) {
      if (near.some((p) => within(p, x, y, BOX_REACH_M))) maybe.push({ at: i, corners: [[c[0], c[1], c[2]], [c[3], c[4], c[5]], [c[6], c[7], c[8]]] });
    } else if (near.some((p) => within(p, x, y, CLOSE_M) && standsOn(p.outline, x, y, CLOSE_M))) gone.add(i);
  }
  for (const [n, box] of (await boxesOf(maybe, rest)).entries()) {
    if (n % 50 === 0) await rest();
    if (boxStandsOn(near, box)) for (const { at } of box.triangles) gone.add(at);
  }
  if (!gone.size) return;
  const kept = new index.array.constructor(index.count - gone.size * 3);
  let [from, to] = [0, 0];
  for (const at of [...gone].sort((a, b) => a - b).concat(index.count)) {
    kept.set(index.array.subarray(from, at), to);
    to += at - from;
    from = at + 3;
  }
  geometry.setIndex(new BufferAttribute(kept, 1));
}

/**
 * Makes the function that takes the landmarks' plain buildings out of a model that just loaded. A tile of the city
 * takes up to 100 ms of sorting, so it is done over several frames.
 * @param {{hide?: number[][][], hideMeshes?: string[]}[]} landmarks
 * @returns {(root: import('three').Object3D, sliceMs?: number) => Promise<import('three').Object3D>} changes the model
 *   in place and returns it
 */
export function leaveRoom(landmarks) {
  const named = new Set(landmarks.flatMap((l) => l.hideMeshes ?? []));
  const plots = landmarks.flatMap((l) => l.hide ?? []).filter((o) => o.length > 2).map((outline) => {
    const [xs, ys] = [outline.map((p) => p[0]), outline.map((p) => p[1])];
    return { outline, x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
  });

  return async (root, sliceMs) => {
    if (!plots.length && !named.size) return root;
    root.updateMatrixWorld(true);
    const buildings = [];
    root.traverse((o) => {
      if (!o.isMesh || Array.isArray(o.material)) return;
      if (named.has(o.name) || named.has(o.material.name)) o.geometry.setIndex([]); // nothing left to draw
      else if (BUILDINGS.test(o.material.name)) buildings.push(o);
    });
    const rest = createRest(sliceMs);
    for (const mesh of buildings) await cut(mesh, plots, rest);
    return root;
  };
}

const RETRY_FIRST_MS = 2_000; // before a landmark that did not load is asked for again, then twice as long each time

/**
 * Show the landmarks, each at the level its distance calls for.
 * @param {import('three').Scene} scene
 * @param {object[]} landmarks from loadLandmarkList
 * @param {(url: string) => Promise<import('three').Object3D>} load scene.js loadGltf
 * @param {(root: import('three').Object3D) => Promise<void>} [prepare] gets a model ready to draw (scene.js)
 */
export function createLandmarks(scene, landmarks, load, prepare) {
  const materials = new Map(); // one of each for all the landmarks, but for the glass, which every building has its own of
  const places = landmarks.map((entry) => ({ entry, x: entry.at[0], y: entry.at[2], z: -entry.at[1], near: null, far: null, failures: 0 }));
  const waiting = new Set(); // the loads under way

  function dress(root, entry) {
    root.traverse((o) => {
      if (!o.isMesh) return;
      const { name } = o.material;
      const kind = GLASS.test(name) ? `${name} ${entry.id}` : name;
      if (!materials.has(kind)) {
        lightAs([o.material], 'OUTDOORS');
        o.material.defines.HAZE_SHARE = HAZE_SHARE;
        addContainerSteel([o.material]); // the containers' ribs and weather
        addWallWear([o.material]);
        addLandmarkGlass([o.material], entry); // darker glass with panes and sky in the upper floors
        addFloodlight([o.material]);
        materials.set(kind, o.material);
      }
      o.material = materials.get(kind);
      // Lines on paving: the paving is drawn as if nearer (models.js gainPaint) and hid them, so they are a decal on it.
      if (name === 'lm_street_paint') drawAsDecal(o);
    });
  }

  function fetchLevel(place, level) {
    const slot = { root: null };
    place[level] = slot;
    const loading = load(`/${place.entry[level]}`)
      .then(async (root) => {
        dress(root, place.entry);
        if (level === 'near') root.traverse((o) => o.isMesh && !SUN_SHADOW.tooLow.test(o.material.name) && castsShadow(o));
        root.position.set(place.x, place.y, place.z);
        root.visible = false;
        scene.add(root);
        root.updateMatrixWorld(true);
        root.updateMatrixWorld = () => {}; // it never moves (models.js holdStill)
        await prepare?.(root)?.catch((error) => console.error(`${place.entry[level]} could not be prepared ahead`, error));
        slot.root = root;
      })
      .catch((error) => {
        console.error(`${place.entry[level]} did not load`, error);
        // update() asks for it again after a while, if it is still near: a server now and then refuses a file.
        setTimeout(() => (place[level] = null), RETRY_FIRST_MS * 2 ** place.failures);
        place.failures += 1;
      })
      .finally(() => waiting.delete(loading));
    waiting.add(loading);
  }

  return {
    places,

    /** Resolves once everything asked for so far has loaded. */
    settled: () => Promise.all(waiting),

    /**
     * @param {{x: number, y: number, z: number}} eye the camera
     * @param {boolean} openInView whether any open air can be seen from it
     * @param {boolean} [openSoon] whether the train comes out into it soon, so they are there by then (tripStart.js)
     */
    update(eye, openInView, openSoon = openInView) {
      for (const place of places) {
        const { entry } = place;
        const dx = eye.x - place.x, dz = eye.z - place.z; // Math.hypot makes new numbers, for 150 places in every frame
        const away = Math.max(0, Math.sqrt(dx * dx + dz * dz) - entry.radius); // from its nearest edge
        if (openSoon && !place.far && away < entry.showM + LOAD_EARLY_M) fetchLevel(place, 'far');
        if (openSoon && !place.near && away < entry.nearM + LOAD_EARLY_M) fetchLevel(place, 'near');
        const near = place.near?.root, far = place.far?.root;
        const close = Boolean(near) && away < entry.nearM + (near.visible ? KEEP_M : 0);
        if (near) near.visible = openInView && close;
        if (far) far.visible = openInView && !close && away < entry.showM;
      }
    },
  };
}
