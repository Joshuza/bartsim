// Draws every copy of a car model in a few draw calls.
//
// A car model is about 110 small meshes. Drawn one call each, a ten-car train passing on the
// other track added about 900 draw calls a frame and halved the frame rate at Montgomery. Here
// the model's meshes are merged once at load, by material, within each part that moves on its
// own (a door leaf, a coupler, the saloon, which shows only near the camera), and each merged
// piece is drawn for every copy of the car at once as a three.js InstancedMesh. Each copy keeps
// an empty marker object where the piece was, so the animations, coupler swings and visibility
// switches on the copy still move and hide it: before each frame, every marker that is shown
// puts its world matrix into the instanced mesh.
//
// Door leaves at rest are drawn from one more merge of all twelve leaves in their shut pose;
// the separate leaves are drawn only for a car whose doors are moving or open (doors.js sets
// userData.doorsAtRest on the car).
//
// A copy can come with materials of its own in place of some of the model's (the signs of one
// train, trainSigns.js). Its pieces in those materials are drawn in a mesh for that train alone.
//
// Left as they are: anything made of one mesh that the sim finds by name and changes per car
// (lights, number panels, the destination sign), the cab interior, meshes the model already
// instances (the saloon's seats and straps, drawn only near the camera), and the door lamps,
// whose material doors.js swaps per car (each side's lamps are merged into one mesh).
// Placement and merging only: no new geometry is made.
import { DETAIL } from './qualityLevels.js';
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { trainShadows } from './sunShadows.js';
import { addCarDirt, isCarSide } from './carDirt.js';
import { isWetPane, placePanes, rainOnPane } from './carRain.js';
import { HALL_BOX, isPane, keepMarks, lightAs, PLACE } from './placeLight.js';
import { hallInUse } from './lowerHalls.js';
import { FLOOR_LAMPS } from './saloonFloor.js';
import { doorways } from './saloonWalls.js';
import { inClosedHall } from './sfoHall.js';

// Parts that move or hide on their own: their meshes merge among themselves, not with the body.
const MOVING_PARTS = ['saloon', 'coupler_front', 'coupler_rear', 'door_halo_left', 'door_halo_right', 'cab_from_outside'];
const UNTOUCHED = ['cab_interior'];
// Meshes the sim finds by name and changes on one car: lights switched per end, numbers drawn per car.
const PER_CAR = ['headlight_left', 'headlight_right', 'taillight_left', 'taillight_right', 'car_number_panels', 'nose_number_panel', 'roof_number_panel', 'inside_number_panels', 'destination_sign_panel', 'marker_bar', 'door_flash_left', 'door_flash_right'];
// The car models' materials carry their train's name first, fotf_ or legacy_, and the same name after it.
const LAMP_MATERIAL = /^(fotf|legacy)_door_lamp/;
let nextSeed = Math.floor(Math.random() * 500); // one for every car of every model; other dirt at each visit (carDirt.js)
const MAX_COPIES = 80; // instances per piece: a legacy B car has up to 72 copies (4 trains led by A cars, 4 by C cars, and the player's)

/** A copy of an attribute as plain floats (quantized and interleaved ones do not survive applyMatrix4). */
function floats(attribute) {
  const { count, itemSize } = attribute;
  const array = new Float32Array(count * itemSize);
  for (let i = 0; i < count; i++) for (let k = 0; k < itemSize; k++) array[i * itemSize + k] = attribute.getComponent(i, k);
  return new THREE.BufferAttribute(array, itemSize);
}

/** The mesh's geometry in `frame`'s coordinates, as plain floats with an index. */
export function geometryIn(mesh, frame) {
  const geometry = new THREE.BufferGeometry();
  for (const [name, attribute] of Object.entries(mesh.geometry.attributes)) geometry.setAttribute(name, floats(attribute));
  const index = mesh.geometry.index;
  geometry.setIndex(index ? Array.from(index.array) : [...Array(geometry.attributes.position.count).keys()]);
  const toFrame = new THREE.Matrix4().copy(frame.matrixWorld).invert().multiply(mesh.matrixWorld);
  return geometry.applyMatrix4(toFrame);
}

const signature = (mesh) =>
  `${mesh.material.uuid}|${Object.entries(mesh.geometry.attributes).map(([n, a]) => `${n}${a.itemSize}`).sort().join(',')}`;

/** Merge meshes that share a material and attributes into one geometry per group, in `frame`'s coordinates. */
function mergeByMaterial(meshes, frame) {
  const groups = new Map();
  for (const mesh of meshes) {
    const key = signature(mesh);
    if (!groups.has(key)) groups.set(key, { material: mesh.material, parts: [] });
    groups.get(key).parts.push(geometryIn(mesh, frame));
  }
  return [...groups.values()].map(({ material, parts }) => {
    const geometry = parts.length === 1 ? parts[0] : mergeGeometries(parts);
    if (!geometry) throw new Error(`Car meshes with material ${material.name} could not be merged`);
    geometry.computeBoundingSphere();
    return { material, geometry };
  });
}

/**
 * Stand a batch at the camera and list its copies from there. A copy's matrix goes to the graphics card in
 * 32-bit numbers, which are 1 to 2 mm apart this far from the world's origin (8 to 33 km): placed from the
 * origin, a moving car's corners jumped by that much every frame, and a poster was cut by the frame 3 mm
 * behind it. three.js works out the batch's own place with double the digits.
 * @param {THREE.Object3D} batch with matrixAutoUpdate off, at the top of the scene
 * @param {THREE.Camera} camera
 * @returns {THREE.Matrix4} takes a matrix in the world to one in the batch; the same object each time
 */
export function standAtCamera(batch, camera) {
  batch.matrix.makeTranslation(eye.setFromMatrixPosition(camera.matrixWorld));
  batch.matrixWorld.copy(batch.matrix);
  return fromCamera.makeTranslation(eye.negate());
}
/**
 * Where riders are measured from: the camera, or for a side of a picture of the saloon (saloonGlass.js) the eye of the
 * frame drawn last, so the glass mirrors the people that frame showed, the seat's own left empty. A window's
 * mirror is drawn before its frame, when the train has moved on, up to 0.6 m at 80 mph: it brings the seat's eye as it is
 * now. Measured from the last one, somebody standing too near the seat to be drawn came and went in the glass.
 * @param {THREE.Camera} camera @param {THREE.Vector3} eye kept between frames @returns {THREE.Vector3} eye
 */
export function seenFrom(camera, eye) {
  if (camera.userData.mirror) eye.copy(camera.userData.mirror);
  else if (camera.parent?.type !== 'CubeCamera') eye.setFromMatrixPosition(camera.matrixWorld);
  return eye;
}
const eye = new THREE.Vector3();
const fromCamera = new THREE.Matrix4();
const placed = new THREE.Matrix4();

/** Whether an object and everything above it is visible, up to a scene. */
function shown(object) {
  for (let o = object; o; o = o.parent) {
    if (!o.visible) return false;
    if (o.isScene) return true;
  }
  return false;
}

/**
 * Batch a loaded car model and every copy made of it after this.
 * @param {THREE.Scene} scene
 * @param {THREE.Object3D} template the car model (changed in place: its batched meshes become markers)
 * @param {THREE.AnimationClip[]} clips its animations, which name the parts that move
 * @returns {{copy: (own?: Map<THREE.Material, THREE.Material>) => THREE.Object3D, drawn: THREE.InstancedMesh[]}}
 */
// Every car material that takes image-based light, shared by all copies of every car model (the
// player's train and the other track's): trainLight() points them at the station's light.
// Each takes an env map from the start (trainLight's dark one until there is light to give), so
// swapping in a station's or the sky's changes only a texture and a number, never the shader.
const LIT = new Set();
let firstEnv = null;
// The saloon has its own lamps' light baked in (blender/fotf_saloon.py). The station's light on top
// of that lit it twice, and washed it out to cream.
const SALOON_BAKED = /^(fotf|legacy)_saloon_lit/;
// The saloon's poles and rails mirror the saloon they stand in, the same in a tunnel as in the open: a blurred picture
// of a saloon taken at loading (saloonGlass.js, saloonSteelLight below). With the place's light they mirrored the sky's
// blue in the open and nothing in a tunnel, and read as grey plastic.
const SALOON_STEEL = /^(fotf|legacy)_saloon_steel/;
let saloonSteel = null;
const SALOON = /^(fotf|legacy)_(saloon_(?!glow)|shell_inner)/; // the car's inside (the shell's inside is all a window far off shows, doors.js), which keeps a tunnel's fill from a seat (placeLight.js SALOON); the lamps glow anyway
const FOTF_WALLS = /^fotf_saloon_lit_saloon_body/;
function litAsCar(m) {
  if (!m?.isMeshStandardMaterial || LIT.has(m)) return;
  LIT.add(m);
  lightAs([m], 'CAR_LIT');
  if (SALOON.test(m.name)) lightAs([m], 'SALOON');
  if (/^(fotf|legacy)_saloon_glow_led/.test(m.name)) lightAs([m], 'WIDE_SOURCE'); // the ceiling panels (grade.js)
  if (STEEL.test(m.name) || WHITE_PAINT.test(m.name)) lightAs([m], 'STEEL'); // greyer in a station's light (placeLight.js)
  const floorOf = /^(fotf|legacy)_saloon_lit_saloon_body/.exec(m.name)?.[1];
  if (floorOf) m.defines = { ...m.defines, FLOOR_LAMPS: FLOOR_LAMPS[floorOf] }; // its lamps shine on the floor
  if (m.name === 'fotf_door_inside') m.defines = { ...m.defines, FLOOR_LAMPS: FLOOR_LAMPS.fotf, SALOON_DOORS: 1 }; // brushed steel (saloonWalls.js)
  if (SALOON_STEEL.test(m.name)) lightAs([m], 'PROBE_LIT'); // as bright in a tunnel as in the open
  m.userData.envMapIntensity0 = SALOON_BAKED.test(m.name) ? 0 : m.envMapIntensity;
  if (firstEnv) m.envMap = firstEnv;
}
/** Have the saloon's steel mirror `texture`, a prefiltered picture of a saloon the size of the place's light (DETAIL.reflectionPx). */
export function saloonSteelLight(texture) {
  saloonSteel = texture;
}
// Laid on the body in the model, in the same place as it: the doors' red light on the livery, the black trim on the saloon's
// shell. Drawn a little toward the eye, so they cover it instead of flickering through it (pipeline/check_flicker.py).
// side_detail: the door stickers on the leaves. The legacy sign: its box is black trim 3 to 13 mm behind it, and came through over the letters from the side.
const ON_THE_BODY = /^((fotf|legacy)_(door_halo|black_trim|side_detail)|legacy_destination_sign)/;
const OVER = { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 };
// The new train's roof lamp lies 8 mm ahead of black trim that covered it from 45 to 90 m on: seen edge-on, the roof's trim
// comes far toward the eye. In a float depth buffer this many units are 0.6 to 1.2 % of the distance, which is more.
const OVER_THE_TRIM = { ...OVER, polygonOffsetUnits: -100_000 };
function prepare(m) {
  if (m && isCarSide(m)) addCarDirt(m);
  if (m && isPane(m)) keepMarks([m]); // the floor behind keeps its mark, and so its share of the sun's shadow
  if (m && isWetPane(m) && !LIT.has(m)) rainOnPane(m); // once: a material can be shared by many meshes
  if (ON_THE_BODY.test(m?.name ?? '')) Object.assign(m, OVER);
  if (m?.name === 'fotf_emit_marker') Object.assign(m, OVER_THE_TRIM, { defines: { ...m.defines, THIN_LAMP: '' } }); // trainLights.js
  if (/_door_halo/.test(m?.name ?? '')) lightAs([m], 'LAMP_ON_PAINT'); // weaker by day (placeLight.js)
  litAsCar(m);
}
// The black sheet behind the two leaves in the C car's front (blender/legacy_c_nose.py build_doors) lies 9 mm under them, and
// drawn toward the eye as the other trim it came out through them in ragged pieces. It keeps its place in a material of its own.
function sinkBehindTheLeaves(root) {
  root.getObjectByName('nose_doors')?.traverse((o) => {
    if (!o.isMesh || !/_black_trim$/.test(o.material.name ?? '')) return;
    o.material = Object.assign(o.material.clone(), { name: 'legacy_nose_door_gap', polygonOffset: false, defines: { ...o.material.defines } }); // clone() drops the defines
  });
}
function collectLit(root) {
  sinkBehindTheLeaves(root);
  placePanes(root); // for the rain on them
  root.traverse((o) => o.isMesh && [o.material].flat().forEach(prepare));
  const doors = doorways(root); // the walls' grooves, screws and grilles are drawn from the doorways out
  if (doors) root.traverse((o) => FOTF_WALLS.test(o.material?.name ?? '') && (o.material.defines = { ...o.material.defines, SALOON_WALLS: doors }));
}

/**
 * One car's own copy of a material the cars share (its number, its tail marker), lit as the rest of
 * the car. A plain clone() is left out of LIT: the car numbers were black on the shaded side.
 */
export function ownMaterial(shared) {
  const own = shared.clone();
  own.defines = { ...shared.defines }; // clone() drops the one that turns sRGB to linear (textures.js)
  if (LIT.has(shared)) {
    own.envMapIntensity = shared.userData.envMapIntensity0;
    litAsCar(own);
  }
  return own;
}

/**
 * three.js works out the place of every object each frame, hidden ones too. Up to 49 copies of a car are
 * hidden at once, so a copy skips its parts until it is shown. Nothing moves a hidden copy (otherTrains.js, car.js).
 */
function updateWhenShown(force) {
  if (this.visible) THREE.Object3D.prototype.updateMatrixWorld.call(this, force);
}

/** Put `own` (Map: the model's material to this copy's) on the meshes of one copy that are not batched. */
function dress(car, own) {
  car.traverse((o) => o.isMesh && own.has(o.material) && (o.material = own.get(o.material)));
  return car;
}

/**
 * Draw every copy of `template` through shared instanced meshes. Parts the sim moves keep markers of their own.
 * `apart`: top-level parts to batch on their own too, each piece's marker under its part, and the shut door leaves
 * under a node of their own, door_leaves_shut, so that a view hiding the rest of the car keeps those (car.js cab view).
 */
export function batchCar(scene, template, clips, apart = null) {
  collectLit(template);
  // ?batch=0 draws every copy's own meshes, as before, for comparing frame rates.
  if (globalThis.location && new URLSearchParams(globalThis.location.search).get('batch') === '0') {
    return { copy: (own = new Map()) => dress(template.clone(), own), drawn: [] };
  }
  template.updateMatrixWorld(true);
  const animated = new Set(clips.flatMap((clip) => clip.tracks.map((t) => THREE.PropertyBinding.parseTrackName(t.name).nodeName)));
  const isLeaf = (o) => animated.has(o.name);
  const isPart = (o) => isLeaf(o) || MOVING_PARTS.includes(o.name);

  // Sort the meshes: by the part they belong to (or the body), door lamps, and those left alone.
  const byPart = new Map([[template, []]]);
  const leaves = [];
  const lamps = { left: [], right: [] };
  template.traverse((mesh) => {
    if (!mesh.isMesh) return;
    const chain = [];
    for (let o = mesh; o && o !== template; o = o.parent) chain.push(o);
    if (chain.some((o) => UNTOUCHED.includes(o.name)) || mesh.isInstancedMesh || mesh.isSkinnedMesh || mesh.morphTargetInfluences) return;
    if (LAMP_MATERIAL.test(mesh.material.name ?? '')) {
      const side = mesh.material.name.endsWith('left') ? 'left' : 'right';
      lamps[side].push(mesh);
      return;
    }
    if (chain.some((o) => PER_CAR.includes(o.name))) return;
    const part = chain.slice(1).find(isPart); // the nearest part above the mesh (not the mesh itself)
    if (!part && isPart(mesh)) return; // a part that is itself one mesh: the sim changes it directly
    const top = chain[chain.length - 1];
    const owner = part ?? (apart?.test(top.name) ? top : template);
    if (!byPart.has(owner)) byPart.set(owner, []);
    byPart.get(owner).push(mesh);
    if (part && isLeaf(part)) leaves.push(mesh);
  });

  // The pieces drawn as instances: one per part and material, plus the shut leaves.
  const pieces = [];
  for (const [owner, meshes] of byPart) {
    for (const merged of mergeByMaterial(meshes, owner)) pieces.push({ ...merged, owner, when: owner !== template && isLeaf(owner) ? 'moving' : 'always' });
  }
  const shut = Object.assign(new THREE.Object3D(), { name: 'door_leaves_shut' }); // stands where the car does
  if (leaves.length) template.add(shut);
  for (const merged of mergeByMaterial(leaves, template)) pieces.push({ ...merged, owner: shut, when: 'atRest' });

  // Each side's lamps become one ordinary mesh on the first lamp node, so doors.js still lights them.
  for (const meshes of Object.values(lamps)) {
    if (meshes.length < 2) continue;
    const holder = meshes[0].parent;
    const [{ geometry, material }] = mergeByMaterial(meshes, holder);
    for (const mesh of meshes) mesh.removeFromParent();
    holder.add(Object.assign(new THREE.Mesh(geometry, material), { name: `${holder.name}_merged` }));
  }

  // Swap the batched meshes for markers.
  for (const meshes of byPart.values()) for (const mesh of meshes) mesh.removeFromParent();
  pieces.forEach((piece, slot) => {
    const marker = new THREE.Object3D();
    marker.name = `batch_${slot}`;
    marker.userData.batchSlot = slot;
    piece.owner.add(marker);
  });

  const drawn = [];
  const layers = []; // what is drawn together: { mesh, when, users }, users as [car, its marker]
  function addLayer({ geometry, when }, material) {
    const mesh = new THREE.InstancedMesh(geometry, material, MAX_COPIES);
    mesh.name = `car_batch_${material.name}`;
    mesh.count = 0;
    mesh.matrixAutoUpdate = false;
    // Each car's own number, for the dirt on its sides (carDirt.js).
    const seeds = isCarSide(material) ? new THREE.InstancedBufferAttribute(new Float32Array(MAX_COPIES), 1) : null;
    if (seeds) geometry.setAttribute('carSeed', seeds);
    trainShadows(mesh);
    scene.add(mesh);
    drawn.push(mesh);
    const layer = { mesh, when, seeds, users: [] };
    layers.push(layer);
    return layer;
  }
  const shared = pieces.map((piece) => addLayer(piece, piece.material)); // by slot
  const separate = new Map(); // by slot and a train's own material
  let copies = 0;
  const seedOf = new Map(); // car -> its number

  function add(car, own = new Map()) {
    if (++copies > MAX_COPIES) throw new Error(`More than ${MAX_COPIES} copies of one car model`);
    seedOf.set(car, nextSeed++);
    car.traverse((marker) => {
      const slot = marker.userData.batchSlot;
      if (slot === undefined) return;
      const material = own.get(pieces[slot].material);
      const key = material && `${slot} ${material.uuid}`;
      if (key && !separate.has(key)) separate.set(key, addLayer(pieces[slot], material));
      (key ? separate.get(key) : shared[slot]).users.push([car, marker]);
    });
  }

  // Before each frame is drawn (after the scene's matrices are updated): one instance per shown marker.
  const previous = scene.onBeforeRender;
  scene.onBeforeRender = (...args) => {
    previous.apply(scene, args);
    const camera = args[2];
    for (const { mesh, when, seeds, users } of layers) {
      const toBatch = standAtCamera(mesh, camera);
      let n = 0;
      for (const [car, marker] of users) {
        const atRest = car.userData.doorsAtRest !== false;
        if ((when === 'moving' && atRest) || (when === 'atRest' && !atRest) || !shown(marker)) continue;
        if (seeds && seeds.array[n] !== seedOf.get(car)) {
          seeds.array[n] = seedOf.get(car);
          seeds.needsUpdate = true;
        }
        mesh.setMatrixAt(n++, placed.multiplyMatrices(toBatch, marker.matrixWorld));
      }
      mesh.count = n;
      mesh.visible = n > 0;
      if (n) {
        mesh.instanceMatrix.needsUpdate = true;
        mesh.computeBoundingSphere();
      }
    }
  };

  add(template);
  // Copies are made from the car as it is now. The template goes on to be the player's own car, which the views
  // change: the cab view hides its outside (car.js exterior_shell) and a seat gets its panes (saloonGlass.js). Other
  // trains made later from it came without a body.
  const pattern = template.clone();
  return {
    /** A new copy of the car, drawn through the batch, with materials of its own for those in `own`. */
    copy(own) {
      const car = pattern.clone();
      car.updateMatrixWorld = updateWhenShown;
      add(car, own);
      return own ? dress(car, own) : car;
    },
    drawn,
  };
}

// How brightly a station's own light falls on the trains in it, as a factor on the car materials'
// image-based light from the station's reflection probe (stationProbe.js). ASSUMED 1, as the
// station's own materials take the probe.
const STATION_LIGHT = 1;
// The steel sides take more of it. The probe stands over the trackway and sees mostly its dark
// walls, so the sides came out brown; in photos of trains at lit platforms they are as bright as
// the walls (Wikimedia Commons 194890618 Civic Center, 187944673 Lake Merritt).
// The factor is fitted to those two by eye. Their colour comes out greyer (placeLight.js STEEL).
const STEEL = /^(fotf|legacy)_livery/;
const STATION_LIGHT_ON_STEEL = 2.8;
// The old cars' white nose, roof and fittings too, by less, as paint is paler than steel: the nose's foot looked smeared with rust.
const WHITE_PAINT = /^legacy_(nose_paint|paint_white|rain_rail|windshield_frame|roof_white|lamp_box|lamp_ring|paddle|car_number|cast_iron)/;
const STATION_LIGHT_ON_PAINT = 1.5;
const stationShare = (name) => (STEEL.test(name) ? STATION_LIGHT_ON_STEEL : WHITE_PAINT.test(name) ? STATION_LIGHT_ON_PAINT : 1);
const STATION_MARGIN_M = 2; // the camera counts as in a station this far outside its model's box

const HALL_SPAN_M = 20; // the way along a hall: from this far behind the stop point to it
const HALL_OWN_M = 200; // a hall's picture taken farther than this from the line's nearest stop is no station of the line's

/** The level way along the track at the line's station nearest `at`, or null if none is near. @returns {number[] | null} */
export function hallAlong(track, at) {
  let best = null;
  for (const station of track.stations) {
    const stop = track.stopPoint(station);
    const [x, , z] = track.at(stop);
    const far = Math.hypot(x - at.x, z - at.z);
    if (far < HALL_OWN_M && (!best || far < best.far)) best = { far, stop };
  }
  if (!best) return null;
  const [x1, , z1] = track.at(best.stop);
  const [x0, , z0] = track.at(best.stop - HALL_SPAN_M);
  const length = Math.hypot(x1 - x0, z1 - z0);
  return length > 0 ? [(x1 - x0) / length, 0, (z1 - z0) / length] : null;
}

// At or above this daylight (environment.js daylightAt) the camera is in the open air. A station's picture is
// taken with the station alone and no sky (stationProbe.js), so at an open-air platform the cars mirrored black
// where the sky should be; there they take the sky, as on the open line.
const OPEN_AIR_DAYLIGHT = 0.99;

/**
 * Which light the trains take: the station's picture, the sky, or the dark one.
 * @param {{inStation: boolean, daylight: number, sky: boolean, roofed?: boolean}} place in a station's box; the daylight at the camera; the sky loaded; in a closed hall, SFO's or San Bruno's, that counts as open air (its trains mirrored the night sky and were black beside a bright platform)
 * @returns {'station' | 'sky' | 'dark'}
 */
export function trainLightFrom({ inStation, daylight, sky, roofed = false }) {
  if (inStation && (roofed || !(sky && daylight >= OPEN_AIR_DAYLIGHT))) return 'station';
  return sky ? 'sky' : 'dark';
}

/**
 * Light the trains as the place the camera is in. The tunnels and stations carry their light baked into their own
 * textures, so a train in a station had only the faint fill light and the headlight, and the
 * train on the other track read black from the cab. In a station the cars now take the
 * station's reflection probe (its walls and lamps as captured under the baked light) as their
 * image-based light; in open air the sky as before (scene.environment, at the scene's
 * intensity); in a tunnel a dark one. All three are blurred cube maps of the probe's size
 * (DETAIL.reflectionPx), so the cars' shaders are the same with each and a swap costs nothing.
 * @param {THREE.WebGLRenderer} renderer
 * @param {THREE.Scene} scene
 * @param {{stations: object[], at: Function, stopPoint: Function} | null} track the line, for the way along each hall
 */
export function trainLight(renderer, scene, track = null) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const cube = (size) => new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType });
  // The dark one: a cleared cube, prefiltered.
  const blank = cube(DETAIL.reflectionPx);
  const previous = renderer.getRenderTarget();
  for (let face = 0; face < 6; face++) {
    renderer.setRenderTarget(blank, face);
    renderer.clear();
  }
  renderer.setRenderTarget(previous);
  const dark = pmrem.fromCubemap(blank.texture).texture;
  blank.dispose();
  firstEnv = dark;
  for (const m of LIT) m.envMap = dark;
  let sky = null; // the sky at the probe's size, made once the photo has loaded (environment.js)
  let skySource = null;
  let skyVersion = -1;
  let skyTarget = null;
  const stations = []; // { root, box }
  const box = new THREE.Box3();
  return {
    /** A loaded model: kept if it is a station with a probe. */
    addStation(root) {
      if (root.userData.probe) stations.push({ root, box: null });
    },
    /** @param {THREE.Vector3} at the camera's position @param {number} daylight there, 0 in a tunnel to 1 in the open air */
    update(at, daylight = 0) {
      if (scene.environment && (scene.environment !== skySource || scene.environment.pmremVersion !== skyVersion)) {
        skySource = scene.environment;
        skyVersion = skySource.pmremVersion; // the mixed sky is drawn again as the sun moves (skyMix.js)
        const target = cube(DETAIL.reflectionPx).fromEquirectangularTexture(renderer, skySource);
        skyTarget = pmrem.fromCubemap(target.texture, skyTarget);
        sky = skyTarget.texture;
        target.dispose();
      }
      for (let i = stations.length - 1; i >= 0; i--) if (!stations[i].root.parent) stations.splice(i, 1);
      const station = stations.find((st) => {
        st.box ??= box.setFromObject(st.root).clone().expandByScalar(STATION_MARGIN_M);
        return st.box.containsPoint(at);
      });
      const from = trainLightFrom({ inStation: Boolean(station), daylight, sky: Boolean(sky), roofed: inClosedHall(at) });
      const inside = from === 'station' ? station : null;
      const hall = inside ? hallInUse(inside.root, at.y) : null;
      const env = hall ? hall.probe.texture : from === 'sky' ? sky : dark;
      const k = inside ? STATION_LIGHT : from === 'sky' ? scene.environmentIntensity : 0;
      PLACE.dayLevels[2] = inside ? 1 : 0; // a station's light reaches the cars wherever the sky's does not
      // The hall the windows mirror (placeLight.js): round where its picture was taken, along its track.
      const probeAt = hall?.probeAt;
      const hallBox = hall?.hallBox; // a station with a polished floor: its own (stationHalls.js)
      if (probeAt && track) inside.along = hallBox ? [hallBox.along[0], 0, hallBox.along[1]] : inside.along ?? hallAlong(track, probeAt);
      PLACE.hall.set(probeAt && inside.along ? [probeAt.x, probeAt.y, probeAt.z, hallBox ? 2 : 1] : [0, 0, 0, 0]);
      if (probeAt && inside.along) {
        PLACE.hallAlong.set(inside.along);
        PLACE.hallMin.set(hallBox?.min ?? HALL_BOX.min);
        PLACE.hallMax.set(hallBox?.max ?? HALL_BOX.max);
      }
      for (const m of LIT) {
        const own = saloonSteel && SALOON_STEEL.test(m.name);
        m.envMap = own ? saloonSteel : env; // the same kind and size of texture each time: no new shader
        m.envMapIntensity = m.userData.envMapIntensity0 * (own ? 1 : k * (inside ? stationShare(m.name) : 1));
      }
    },
  };
}
