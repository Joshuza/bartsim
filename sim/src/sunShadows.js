// Sun shadows in the open air. The shadow maps come from three.js's SunLight (an r187
// addon), which fits two cascades to the camera's view each time they are drawn: a sharp one near
// the camera and a coarser one out to SUN_SHADOW's range. The light is kept out of the scene and
// only draws the maps; the scene's own sun (environment.js) casts nothing. The ambient occlusion
// pass (ambientOcclusion.js) tests each pixel against the maps once and takes the sun's share of
// the light off the pixels in shadow.
//
// Why not let the materials read the maps, as three does for a light that casts shadows: with
// the shadow code in every lit material the open air cost 1.6 ms at Daly City and 3.5 ms at El
// Cerrito Plaza at 1440x810, even with every map read skipped (the trees draw many layers of
// leaves, and each one ran it). Per pixel, once, it costs the same wherever the leaves are.
//
// The maps are drawn only while daylight reaches the camera and the effects level has them,
// each of the two every other frame, in turn. A level turns them off by their strength, so nothing recompiles.
//
// Past the cascades a third map (createFarShadow) covers the ground round the train out to
// FAR_SHADOW.rangeM. Only what never moves casts in it, so it is drawn once and kept until the
// camera has gone FAR_SHADOW.redrawM or a few seconds have passed. Without it every tree and house
// past 120 m stood on bare light.
import { Box3, BufferAttribute, BufferGeometry, DirectionalLight, Matrix4, Mesh, MeshBasicMaterial, MeshDepthMaterial, PerspectiveCamera, Scene, Texture, Vector3, WebGLRenderTarget } from 'three';
import { SunLight } from 'three/addons/lights/SunLight.js';
import { DAYLIGHT } from './config.js';
import { PLACE } from './placeLight.js';
import { SLICE_MS, createRest } from './nextFrame.js';

// three draws shadow maps only inside a render, for the lights that render sees. The maps are drawn
// by rendering a scene of the caster alone, with the real scene listed among its children so its
// meshes cast, through a camera that sees only this layer: nothing is drawn but the maps. Its own
// scene keeps its own light state, so the real scene's materials are never re-keyed.
const SHADOW_LAYER = 30;
const STILL_LAYER = 29; // what casts in the far map: it never moves
const JUMP_M = 5; // a camera that moved this far since the last frame jumped: both cascades are drawn anew

export const SUN_SHADOW = {
  // models.js kinds. Tunnels are never in the sun. Stations carry their light baked in, and
  // Daly City's alone was 180 of the 477 cascade draws there.
  cast: new Set(['above_ground', 'track']),
  // Materials of things that lie flat or stand a few centimetres high: their shadows are finer than
  // the near map's texels (about 6 cm), and they were a tenth of the triangles in the maps.
  tooLow: /^(street_paint|lm_street_paint|lineside_line|wo_edge_kit|fastener|oa_rail_(ballast|tie))/,
  // The sun's light on a surface square to it, against the sky's and the ground's bounce together
  // (DAYLIGHT.sunIntensity 5.5 over about 1.7). A surface facing the sun at a cosine f loses
  // f * this / (f * this + 1) of its light in shadow: 0.61 of it on level ground, as the sun is 29
  // degrees up. A flat 0.7 times f took only 0.34, and the shadows hardly showed.
  sunToSky: 3.2,
  normalBiasM: 0.15, // the point tested is moved this far off its surface, about a far-cascade texel
  bias: 0.0005, // and this far towards the sun in the map's depth (0 to 1 over the cascade's depth)
  radiusTexels: 1.5, // the soft edge
  // Closer than this the cab's fittings are finer than a near-cascade texel (about 6 cm), so the
  // shadow fades in over it: the cab keeps its light, and the train's own shadow shows outside it.
  // In the cab view only: seen from outside, a floor in shade would turn bright in front of the camera.
  fromM: [2.5, 4],
  // One cascade a frame, in turn: drawing both each frame cost 2 to 2.5 ms at Daly City and tripled its
  // draw calls (353 to 991). Both on every other frame cost the same in all, but made every second frame
  // the slow one. Only a moving shadow lags, by a frame.
  cascades: 2,
  // Past the range the far map takes over (FAR_SHADOW).
  levels: {
    best: { mapSize: 4096, rangeM: 120, farMapSize: 4096 },
    high: { mapSize: 2048, rangeM: 120 },
    balanced: { mapSize: 1024, rangeM: 80 },
    performance: null, // off
    phone: null,
  },
};

export const FAR_SHADOW = {
  rangeM: 450,
  redrawM: 60, // the camera's way between two drawings: about 2 s at line speed
  redrawFrames: 150, // or this many frames, for scenery that has loaded since
  fadeM: [300, 390], // it fades out before the edge the camera is furthest from (rangeM less redrawM)
  mapSize: 2048, // a texel is half a metre; Best has more (SUN_SHADOW.levels farMapSize)
  depthM: 900, // the map's depth, along the sun
  towardSunM: 1.2, // a point is tested this far nearer the sun: what half a metre of slope needs at 29 degrees
  // A far pixel's facing cannot be read from the depth buffer, whose steps are coarse out there, so
  // between these distances it goes over to level ground's.
  facingFadeM: [60, 140],
};

/** The light that draws the far map: straight rays, a square of ground round the camera. Not added to the scene. */
export function createFarShadow(scene) {
  const caster = new DirectionalLight(0xffffff, 1);
  caster.castShadow = true;
  caster.layers.set(SHADOW_LAYER);
  caster.target.layers.set(SHADOW_LAYER);
  const { shadow } = caster;
  shadow.autoUpdate = false;
  shadow.mapSize.set(FAR_SHADOW.mapSize, FAR_SHADOW.mapSize);
  Object.assign(shadow.camera, { left: -FAR_SHADOW.rangeM, right: FAR_SHADOW.rangeM, top: FAR_SHADOW.rangeM, bottom: -FAR_SHADOW.rangeM, near: 1, far: FAR_SHADOW.depthM });
  shadow.camera.layers.mask = 1 << STILL_LAYER;
  const root = new Scene();
  root.matrixWorldAutoUpdate = false;
  root.children.push(caster, caster.target, scene);
  const view = new PerspectiveCamera();
  view.layers.set(SHADOW_LAYER);
  caster.userData = { at: new Vector3(Infinity, 0, 0), frames: 0, root, view, target: new WebGLRenderTarget(1, 1) };
  return caster;
}

/** Draw the far map round the camera when it has gone far enough since the last time. @returns {boolean} whether it did */
export function drawFarShadow(renderer, camera, caster) {
  const { userData } = caster;
  const { at, root, view, target } = userData;
  const { elements } = camera.matrixWorld;
  userData.frames += 1;
  const near = Math.hypot(elements[12] - at.x, elements[14] - at.z) < FAR_SHADOW.redrawM;
  if (near && userData.frames < FAR_SHADOW.redrawFrames && caster.shadow.map) return false;
  userData.frames = 0;
  at.setFromMatrixPosition(camera.matrixWorld);
  caster.target.position.copy(at);
  caster.position.set(...PLACE.sunToward).setLength(FAR_SHADOW.depthM / 2).add(at);
  caster.target.updateMatrixWorld();
  caster.updateMatrixWorld();
  caster.shadow.needsUpdate = true;
  const previous = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  renderer.render(root, view);
  renderer.setRenderTarget(previous);
  return true;
}

// three.js gives each cut-out material (leaves, ivy) a depth material of its own, which keeps the shader of the map it
// was first drawn into, and the cascades' shader (a SunLight's) is keyed apart from the far map's (a DirectionalLight's).
// A tree first drawn into the far map compiled its shader there, in the first frame of open air: 44 to 534 ms.
// So a stand-in of each new sort of caster is drawn into each map while loading, and kept: both shaders stay made.
const standIns = [];

/** A copy of a material for its depth shaders to be made with: blank pictures in place of its own, so none are kept. */
function standIn(material) {
  const copy = material.clone();
  for (const key of ['map', 'alphaMap']) {
    if (!copy[key]) continue;
    const blank = new Texture();
    blank.channel = copy[key].channel; // the shader reads the picture through this UV set
    copy[key] = blank;
  }
  standIns.push(copy);
  return copy;
}

/** Draw the far map from the meshes on these layers alone; the next drawFarShadow draws it whole. */
function drawFarAlone(renderer, camera, caster, layersMask) {
  const shadowCamera = caster.shadow.camera;
  const kept = shadowCamera.layers.mask;
  shadowCamera.layers.mask = layersMask;
  caster.userData.at.set(Infinity, 0, 0);
  drawFarShadow(renderer, camera, caster);
  shadowCamera.layers.mask = kept;
  caster.userData.at.set(Infinity, 0, 0);
}

/**
 * Make the depth shaders a new sort of caster needs in a caster's maps, for scene.js prepare() while the model is out
 * of sight: the mesh is drawn into the maps with a stand-in of its material (see standIns). Each map is drawn whole
 * again before it is next read.
 * @param {import('three').WebGLRenderer} renderer
 * @param {import('three').PerspectiveCamera} camera
 * @param {SunLight | DirectionalLight} caster createSunShadow or createFarShadow
 * @param {import('three').Mesh} mesh on the given layers, alone
 * @param {number} layersMask the layers whose meshes cast
 */
export function warmShadowMaps(renderer, camera, caster, mesh, layersMask) {
  const sun = Boolean(caster.userData.casters);
  const draw = () => (sun ? drawSunMaps(renderer, camera, caster, layersMask) : drawFarAlone(renderer, camera, caster, layersMask));
  // three.js draws a render's shadow maps before it sets up that render's lights, so a caster's first drawing makes
  // shaders keyed to no light at all: that one only sets the lights up.
  if (!caster.userData.warmed) draw();
  caster.userData.warmed = true;
  const { material } = mesh;
  mesh.material = Array.isArray(material) ? material.map(standIn) : standIn(material);
  try {
    draw();
  } finally {
    mesh.material = material;
  }
  if (sun) caster.userData.stale = true;
}

/**
 * The light that draws the shadow maps, off until setSunShadowLevel turns it on. Not added to the scene.
 * @param {import('three').Scene} scene the scene whose meshes cast
 */
export function createSunShadow(scene) {
  const caster = new SunLight(0xffffff, 0);
  caster.position.set(...DAYLIGHT.sunDirection);
  caster.layers.set(SHADOW_LAYER);
  caster.updateMatrixWorld();
  caster.castShadow = true;
  caster.shadow.autoUpdate = false;
  caster.shadow.intensity = 0;
  const root = new Scene();
  root.matrixWorldAutoUpdate = false; // the real scene's matrices are current from its own render
  const casters = [caster, scene]; // listed, not added: the scene keeps no parent
  const view = new PerspectiveCamera();
  view.layers.set(SHADOW_LAYER);
  view.matrixWorldAutoUpdate = false;
  // turn: the cascade drawn last; only: the one being drawn, or null for both; stale: drawn from another camera (scene.js drawAlone)
  caster.userData = { turn: 0, stale: false, root, casters, view, target: new WebGLRenderTarget(1, 1), only: null, at: new Vector3(Infinity, 0, 0) };
  drawInTurn(caster);
  return caster;
}

/**
 * Let the maps be drawn one cascade at a time: userData.only says which, or null for both. three.js asks the
 * light how many to draw and where each goes. It also empties the whole map first, so drawSunMaps() holds
 * that to the cascade's half.
 */
function drawInTurn(caster) {
  const { shadow, userData } = caster;
  const kept = new Matrix4();
  const picked = (list) => (i) => list[userData.only ?? i];
  shadow.getViewportCount = () => (userData.only === null ? SUN_SHADOW.cascades : 1);
  shadow.getCamera = picked(shadow._cameras);
  shadow.getFrustum = picked(shadow._frustums);
  shadow.getViewport = picked(shadow._viewports);
  const fit = shadow.updateMatrices;
  shadow.updateMatrices = function (light, camera) {
    const other = userData.only === null ? null : this._matrices[1 - userData.only];
    if (other) kept.copy(other);
    fit.call(this, light, camera);
    if (other) other.copy(kept); // the half not drawn now was fitted to an earlier view
    // The scene joins only here, for its meshes to cast: listed earlier, three.js would first go through all of it for things to draw.
    userData.root.children = userData.casters;
  };
}

// While the near maps are drawn: their range, and how far a shadow reaches along the ground for each metre of height.
let nearRangeM = Infinity;
let shadowPerM = 0;
const lastDrawn = { rangeM: 0, shadowPerM: 0 }; // the same, kept from the last drawing for what is set out before the next

/**
 * How far ahead of the camera, along its view, something this tall can still shade what the near maps cover, as of their
 * last drawing; 0 before any. traffic.js draws only the far cars within it into the maps.
 * @param {number} tallM
 */
export const nearShadowReachM = (tallM) => lastDrawn.rangeM + tallM * lastDrawn.shadowPerM;

/**
 * A mesh the near maps leave out while every copy it draws stands too far off to shade anything in their range.
 * The tree crowns beyond 260 m cost about 2 ms a frame in the near maps at High in open air, and shaded nothing there.
 * The far map still draws them. The mesh's userData says how near its nearest copy stood when last looked at (nearestM),
 * and how high it reaches (tallM): at noon its shadow falls 25 m from a crown 15 m high, near sunset 170 m.
 * @param {import('three').Mesh} mesh
 */
export function castsInRangeOnly(mesh) {
  const own = mesh.intersectsFrustum;
  mesh.intersectsFrustum = function (frustum) {
    if (this.userData.nearestM > nearRangeM + this.userData.tallM * shadowPerM) return false;
    return own.call(this, frustum);
  };
}

/**
 * A mesh of many copies that lays out first the ones near enough to shade what the near maps cover: they draw only those
 * A grove is one mesh, and through Trackside's long lens its fuller trees stand up to 1.5 km off. The mesh's userData
 * says how many copies come first (casters), and how far from the camera a copy may stand at most to be one of them (castersM).
 * With the shadows longer than that every copy is drawn, as in the far map.
 * @param {import('three').InstancedMesh} mesh
 */
export function castsNearFirst(mesh) {
  let all = 0;
  mesh.onBeforeShadow = () => {
    all = mesh.count;
    if (nearRangeM + mesh.userData.tallM * shadowPerM <= mesh.userData.castersM) mesh.count = Math.min(mesh.userData.casters, all);
  };
  mesh.onAfterShadow = () => (mesh.count = all);
}

/**
 * Draw the shadow maps now, fitted to the camera's view, from the meshes on the given layers.
 * @param {import('three').WebGLRenderer} renderer
 * @param {import('three').PerspectiveCamera} camera
 * @param {SunLight} caster createSunShadow
 * @param {number} layersMask the layers whose meshes cast
 * @param {0 | 1 | null} [only] the cascade to draw, or both
 */
export function drawSunMaps(renderer, camera, caster, layersMask, only = null) {
  const { root, view, target } = caster.userData;
  const { map, mapSize } = caster.shadow;
  caster.userData.only = map ? only : null;
  root.children = [caster];
  if (map) {
    map.scissorTest = only !== null;
    map.scissor.set(only === 1 ? mapSize.x : 0, 0, only === null ? map.width : mapSize.x, map.height);
  }
  view.near = camera.near;
  view.far = camera.far;
  view._reversedDepth = camera.reversedDepth;
  view.projectionMatrix.copy(camera.projectionMatrix);
  view.projectionMatrixInverse.copy(camera.projectionMatrixInverse);
  view.matrixWorld.copy(camera.matrixWorld);
  view.matrixWorldInverse.copy(camera.matrixWorldInverse);
  caster.shadow.camera.layers.mask = layersMask | (1 << SHADOW_LAYER);
  caster.shadow.needsUpdate = true;
  const [x, y, z] = PLACE.sunToward;
  nearRangeM = caster.shadow.camera.far;
  shadowPerM = y > 0.02 ? Math.hypot(x, z) / y : Infinity; // the sun on the horizon: every shadow may reach
  lastDrawn.rangeM = nearRangeM;
  lastDrawn.shadowPerM = shadowPerM;
  const previous = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  try {
    renderer.render(root, view);
  } finally {
    nearRangeM = Infinity;
    renderer.setRenderTarget(previous);
  }
}

/**
 * @param {SunLight} caster createSunShadow
 * @param {'best' | 'high' | 'balanced' | 'performance'} level renderQuality.js effects
 * @param {DirectionalLight} [far] createFarShadow
 */
export function setSunShadowLevel(caster, level, far) {
  const settings = SUN_SHADOW.levels[level];
  caster.shadow.intensity = settings ? 1 : 0;
  if (settings) caster.shadow.camera.far = settings.rangeM;
  sizeMap(caster.shadow, settings?.mapSize ?? OFF_MAP_PX);
  if (far) sizeMap(far.shadow, settings ? (settings.farMapSize ?? FAR_SHADOW.mapSize) : OFF_MAP_PX);
}

const OFF_MAP_PX = 256; // with the shadows off their shaders are still made while loading (scene.js), in a map of this size

/** Give a shadow map this size: three makes it again when it is next drawn. */
function sizeMap(shadow, px) {
  if (shadow.mapSize.x === px) return;
  shadow.mapSize.set(px, px);
  shadow.map?.dispose();
  shadow.map = null;
}

const eye = new Vector3(); // reused: drawSunShadow runs every frame

/**
 * Once a frame, before the frame: draw the shadow maps when they are due.
 * @param {import('three').WebGLRenderer} renderer
 * @param {import('three').PerspectiveCamera} camera
 * @param {SunLight} caster
 * @param {number} daylight above 0 where any ground in daylight can be in view
 * @param {boolean} [both] draw both cascades now: while the camera follows the train, a cascade drawn a frame earlier
 *   shows the train's own shadows where the train was then, and they shook every other frame
 * @returns {boolean} whether the maps hold a shadow to read this frame
 */
export function drawSunShadow(renderer, camera, caster, daylight, both = false) {
  if (!(daylight > 0 && caster.shadow.intensity > 0)) return false;
  const { userData } = caster;
  userData.turn = (userData.turn + 1) % SUN_SHADOW.cascades;
  const jumped = userData.at.distanceTo(eye.setFromMatrixPosition(camera.matrixWorld)) > JUMP_M;
  userData.at.copy(eye);
  const whole = both || jumped || userData.stale || !caster.shadow.map;
  caster.position.set(...PLACE.sunToward); // it follows the clock (dayTime.js)
  caster.updateMatrixWorld();
  drawSunMaps(renderer, camera, caster, camera.layers.mask | (1 << MERGED_LAYER), whole ? null : userData.turn);
  userData.stale = false;
  return true;
}

// three.js draws every solid caster with one depth material. A shape drawn in many copies at once needs another
// shader than a single one, so going from one sort to the other looked the shader up again, 22 times a frame in
// the open air. So each sort gets a depth material of its own: single, copies, or copies with a colour each, by the
// sides it shows. three.js also hands the depth material each caster's picture. A solid one's depth needs none, and with it
// came yet more shaders, made in the frame that first drew them, for up to 165 ms: these take no picture.
const depthOfSolids = new Map();

function depthOfSolid(sort) {
  if (!depthOfSolids.has(sort)) depthOfSolids.set(sort, Object.defineProperty(new MeshDepthMaterial(), 'map', { get: () => null, set() {} }));
  return depthOfSolids.get(sort);
}

/** Let a mesh cast the sun's shadow. */
export function castsShadow(mesh) {
  mesh.castShadow = true;
  const materials = [mesh.material].flat();
  if (mesh.isSkinnedMesh || mesh.isBatchedMesh || mesh.morphTargetInfluences) return;
  if (materials.some((m) => m.alphaTest > 0 || m.alphaToCoverage)) return; // three.js gives those one each
  mesh.customDepthMaterial = depthOfSolid(`${Boolean(mesh.isInstancedMesh)} ${Boolean(mesh.instanceColor)} ${materials[0].shadowSide ?? materials[0].side}`);
}

/**
 * Mark a loaded model's meshes to cast the sun's shadow, by its kind (models.js).
 * @param {import('three').Object3D} root
 * @param {string | undefined} kind
 */
export function shadowsByKind(root, kind) {
  if (!SUN_SHADOW.cast.has(kind)) return;
  root.traverse((o) => {
    if (!o.isMesh) return;
    if ([o.material].flat().every((m) => SUN_SHADOW.tooLow.test(m.name))) return;
    castsShadow(o);
    if (kind !== 'track') o.layers.enable(STILL_LAYER); // the track's own shadows are too fine for the far map
  });
}

// three.js draws each mesh into a shadow map on its own, though all a map takes from a plain material is the depth,
// the same for every one. A glTF mesh of many materials loads as a group of meshes, one a material: El Cerrito
// Plaza's platforms are 164 of them, about 300 of the 580 draws a frame in its cascades. So the plain casters of a group
// cast as one copy of their triangles instead, on a layer only the shadow maps see (drawSunShadow), and the maps hold
// the same depths. Left as they are: cut-outs and copies (their own depth materials), meshes with something of their
// own to do as they are drawn, and big ones, which splitByPlace.js cut up so that the maps draw less of them.
const MERGED_LAYER = 28;
export const ONE_DRAW = {
  mostTriangles: 18_000, // splitByPlace.js SPLIT.triangles times 1.5: what it leaves whole
  spreadM: 200, // a group further across than this keeps its own draws, which the maps can leave out one by one
};

/** Whether a mesh casts a plain depth, the same as a merged copy of its triangles would. */
function castsPlain(o) {
  if (!o.isMesh || !o.castShadow || o.isInstancedMesh || o.isSkinnedMesh || o.isBatchedMesh || o.children.length) return false;
  if ((o.customDepthMaterial && ![...depthOfSolids.values()].includes(o.customDepthMaterial)) || o.onBeforeShadow !== Mesh.prototype.onBeforeShadow || o.onBeforeRender !== Mesh.prototype.onBeforeRender) return false;
  const { geometry: g, material: m } = o;
  if (Array.isArray(m) || !m.visible || m.wireframe || m.alphaTest > 0 || m.alphaToCoverage || (m.displacementMap && m.displacementScale !== 0) || m.clippingPlanes?.length) return false;
  if (!g.index || !g.attributes.position || g.morphAttributes.position || g.drawRange.start !== 0 || g.drawRange.count !== Infinity) return false;
  return g.index.count / 3 <= ONE_DRAW.mostTriangles;
}

const STEP = 4096; // points or corners between looks at the clock (splitByPlace.js CHECK_EVERY): the West Oakland track's casters hold 700,000
const castMaterials = new Map(); // by side: the merged copies are drawn plainly only once, while loading (scene.js prepare)
const placeBox = new Box3();
const point = new Vector3();

/** One mesh of these meshes' triangles in their parent's frame, casting in their place. */
async function mergedCaster(meshes, rest) {
  let vertices = 0;
  let corners = 0;
  for (const { geometry } of meshes) {
    vertices += geometry.attributes.position.count;
    corners += geometry.index.count;
  }
  const position = new Float32Array(vertices * 3);
  const index = vertices > 65535 ? new Uint32Array(corners) : new Uint16Array(corners);
  let v = 0;
  let c = 0;
  for (const mesh of meshes) {
    const from = mesh.geometry.attributes.position;
    for (let k = 0; k < from.count; k++) {
      if (k % STEP === STEP - 1) await rest();
      point.fromBufferAttribute(from, k).applyMatrix4(mesh.matrix).toArray(position, (v + k) * 3);
    }
    const list = mesh.geometry.index;
    for (let k = 0; k < list.count; k++) {
      if (k % STEP === STEP - 1) await rest();
      index[c + k] = list.getX(k) + v;
    }
    await rest();
    v += from.count;
    c += list.count;
    mesh.castShadow = false;
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(position, 3));
  geometry.setIndex(new BufferAttribute(index, 1));
  geometry.computeBoundingSphere();
  const { side, shadowSide } = meshes[0].material;
  const key = `${side} ${shadowSide}`;
  if (!castMaterials.has(key)) castMaterials.set(key, new MeshBasicMaterial({ side, shadowSide, colorWrite: false }));
  const caster = new Mesh(geometry, castMaterials.get(key));
  caster.name = 'one shadow draw';
  castsShadow(caster);
  caster.layers.set(MERGED_LAYER);
  if (meshes[0].layers.isEnabled(STILL_LAYER)) caster.layers.enable(STILL_LAYER);
  caster.raycast = () => {}; // the meshes it stands for are there to be hit
  caster.userData.castsFor = meshes;
  return caster;
}

/**
 * Let each group of plain casters in a model that just loaded cast as one mesh (models.js, before it joins the scene).
 * @param {import('three').Object3D} root
 * @param {number} [sliceMs] how long to work before letting a frame be drawn
 * @returns {Promise<number>} the draws saved in each shadow map
 */
export async function oneShadowDraw(root, sliceMs = SLICE_MS) {
  const rest = createRest(sliceMs);
  const byParent = new Map();
  root.traverse((o) => {
    if (!castsPlain(o)) return;
    o.updateMatrix();
    const key = `${o.material.side} ${o.material.shadowSide} ${o.layers.isEnabled(STILL_LAYER)}`;
    const groups = byParent.get(o.parent) ?? new Map();
    byParent.set(o.parent, groups);
    groups.set(key, [...(groups.get(key) ?? []), o]);
  });
  let saved = 0;
  for (const [parent, groups] of byParent) {
    for (const meshes of groups.values()) {
      if (meshes.length < 2) continue;
      placeBox.makeEmpty();
      for (const { geometry, matrix } of meshes) {
        if (!geometry.boundingBox) {
          await rest(); // together they held a frame for 46 ms
          geometry.computeBoundingBox();
        }
        placeBox.union(geometry.boundingBox.clone().applyMatrix4(matrix));
      }
      if (Math.max(placeBox.max.x - placeBox.min.x, placeBox.max.z - placeBox.min.z) > ONE_DRAW.spreadM) continue;
      parent.add(await mergedCaster(meshes, rest));
      saved += meshes.length - 1;
    }
  }
  return saved;
}

/** A shape that casts the sun's shadow and is never seen itself (stationShade.js). It must not move. */
export function castsUnseen(geometry) {
  const mesh = new Mesh(geometry, new MeshBasicMaterial({ colorWrite: false }));
  castsShadow(mesh);
  mesh.layers.set(MERGED_LAYER);
  mesh.layers.enable(STILL_LAYER);
  mesh.raycast = () => {};
  return mesh;
}

/** Road paint draws after the road (scene.js leavesLast sorts by it). */
export const PAINT_ORDER = 1;

/**
 * Draw paint on a road (lane lines, crosswalks, arrows) as a decal: nearer than the road by a depth offset, after
 * it, and without writing depth. The sun's shadow and the ambient occlusion read the depth the road left, so the
 * lines take the shadows that fall on the road and lay no dark band of their own beside them.
 */
export function drawAsDecal(mesh) {
  for (const m of [mesh.material].flat()) Object.assign(m, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, depthWrite: false });
  mesh.renderOrder = PAINT_ORDER;
  mesh.castShadow = false;
}

const STICKERS = /_saloon_signs$/;
/** A piece of a train casts the sun's shadow; its glass lets the sun through, and its printed signs lie flat on what casts it. */
export function trainShadows(mesh) {
  if ([mesh.material].flat().some((m) => m.transparent || STICKERS.test(m.name))) mesh.castShadow = false;
  else castsShadow(mesh);
}
