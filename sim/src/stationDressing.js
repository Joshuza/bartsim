// The small everyday things in the stations: notices, cones, alarms, pigeons, a paper left on a bench, and the gum,
// scuffs and water marks on the floors and walls. The meshes come from blender/build_station_dressing.py and share one picture
// (blender/dressing_sheet.py). Which station has what is in pipeline/dressing_mix.py, and pipeline/place_dressing.py finds where
// each thing touches its wall or floor.
// Only the station nearest the camera is dressed: two three.js BatchedMeshes, one for the things and one for the marks, are
// filled again when that changes. The pigeons are drawn and moved by pigeons.js. ?dressing=0 leaves it all out, to
// measure what it costs.
// Placement only: no geometry is made here.
import * as THREE from 'three';
import { assetUrl } from './assetUrl.js';
import { fetchAsset } from './fetchAsset.js';
import { geometryIn } from './carBatch.js';
import { dressedStations } from './dressingPlaces.js';
import { STATION_LIGHT } from './people.js';
import { createPigeons, PIGEON } from './pigeons.js';
import { KEEPS_ALPHA } from './placeLight.js';
import { DETAIL } from './qualityLevels.js';
import { loadGltf } from './scene.js';
import { halved } from './textures.js';

const MODEL_URL = '/sf/dressing.glb';
const PLACES_URL = '/sf/dressing.json';
const PICTURE_URL = '/sf/dressing.webp';
const PIGEON_URL = '/sf/pigeon.glb';
const WALKS_URL = '/sf/pigeons.json';
const SHOWN_M = 450; // from a station's middle; its platform ends 107 m from there, and a thing this size is under a pixel long before

const isMark = (kind) => kind.startsWith('mark_');

/** The picture of everything: one sheet, read the way glTF counts its corners. */
async function loadPicture() {
  const picture = await new THREE.TextureLoader().loadAsync(assetUrl(PICTURE_URL));
  if (picture.image.width >= DETAIL.mostPx) picture.image = await halved(picture.image); // on a phone
  picture.flipY = false;
  picture.colorSpace = THREE.SRGBColorSpace;
  picture.anisotropy = 8; // the marks on the floor are seen nearly edge on
  return picture;
}

/** The stations' light is baked into their own pictures, so these take the same light of their own as the people do. */
function thingMaterial(map, upInView) {
  const material = new THREE.MeshStandardMaterial({ map, roughness: 0.75 });
  material.name = 'station_dressing';
  material.onBeforeCompile = (shader) => {
    shader.uniforms.upInView = upInView;
    shader.fragmentShader = `uniform vec3 upInView;\n${shader.fragmentShader}`.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
      totalEmissiveRadiance += diffuseColor.rgb * (${STATION_LIGHT.fill.toFixed(3)} + ${STATION_LIGHT.overhead.toFixed(3)} * (0.5 + 0.5 * dot(normal, upInView)));`,
    );
  };
  return material;
}

/** Dirt only takes light away from what is under it, so it needs no light. It is drawn over its floor or wall without hiding a thing.
 * The floor's alpha is a mark for the tone-map pass (placeLight.js), and stays: blended in, a scuff under a roof lost the
 * roof's mark and was drawn as bright as in the open. */
function markMaterial(map) {
  const material = new THREE.MeshBasicMaterial({
    map, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    ...KEEPS_ALPHA,
  });
  material.name = 'station_marks';
  return material;
}

/** One draw call for all things of some kinds, with room for the station that has the most of them. */
function createBatch(shapes, kinds, stations, material) {
  const own = kinds.filter((kind) => shapes[kind]);
  const most = Math.max(1, ...stations.map(({ things }) => things.filter(({ kind }) => own.includes(kind)).length));
  const total = (count) => own.reduce((sum, kind) => sum + count(shapes[kind]), 0);
  const mesh = new THREE.BatchedMesh(most, total((g) => g.attributes.position.count), total((g) => g.index.count), material);
  mesh.sortObjects = false;
  mesh.frustumCulled = false; // three.js measures a batch once; each thing in it is still checked alone
  const ids = Object.fromEntries(own.map((kind) => [kind, mesh.addGeometry(shapes[kind])]));
  const slots = Array.from({ length: most }, () => mesh.addInstance(ids[own[0]]));
  return {
    mesh,
    fill({ at, things }) {
      mesh.position.copy(at); // things are placed from here: 32-bit numbers are 1 to 2 mm apart at the world's scale (carBatch.js)
      mesh.updateMatrixWorld();
      const mine = things.filter(({ kind }) => kind in ids);
      slots.forEach((slot, i) => {
        mesh.setVisibleAt(slot, i < mine.length);
        if (i >= mine.length) return;
        mesh.setGeometryIdAt(slot, ids[mine[i].kind]);
        mesh.setMatrixAt(slot, mine[i].matrix);
      });
    },
  };
}

/**
 * @param {THREE.Scene} scene
 * @param {(root: THREE.Object3D) => Promise<unknown>} prepare compiles the materials ahead of time (scene.js)
 * @returns {Promise<{pigeons: object, update: (camera: THREE.Camera, dt?: number, ownTrain?: object, nearby?: object[], people?: object) => void}>}
 */
export async function createStationDressing(scene, prepare) {
  const json = (url) => fetchAsset(url).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${url} answered ${r.status}`))));
  const [root, places, picture, bird, walks] = await Promise.all([loadGltf(MODEL_URL), json(PLACES_URL), loadPicture(), loadGltf(PIGEON_URL), json(WALKS_URL)]);
  root.updateMatrixWorld(true);
  const shapes = Object.fromEntries(places.kinds.map((kind) => [kind, geometryIn(root.getObjectByName(kind), root)]));
  const stations = dressedStations(places, walks);
  const upInView = { value: new THREE.Vector3(0, 1, 0) };
  const things = createBatch(shapes, places.kinds.filter((kind) => !isMark(kind) && !PIGEON.test(kind)), stations, thingMaterial(picture, upInView));
  const marks = createBatch(shapes, places.kinds.filter(isMark), stations, markMaterial(picture));
  marks.mesh.renderOrder = -1; // before panes and other see-through things, which stand in front of the walls
  const pigeons = createPigeons(bird, upInView, STATION_LIGHT, Math.max(...stations.map((st) => st.things.filter(({ kind }) => PIGEON.test(kind)).length)));
  const group = new THREE.Group().add(things.mesh, marks.mesh, pigeons.mesh);
  group.name = 'station dressing';
  scene.add(group);
  let dressed = stations[0];
  const dress = (station) => {
    dressed = station;
    things.fill(station);
    marks.fill(station);
    pigeons.mesh.position.copy(station.at);
    pigeons.mesh.updateMatrixWorld();
    pigeons.fill(station.things);
  };
  dress(dressed);
  await prepare(group);
  const eye = new THREE.Vector3();
  return {
    pigeons,
    /**
     * @param {THREE.Camera} camera
     * @param {number} [dt] seconds since the last frame, for the pigeons; with the trains and people below, see pigeons.js update
     * @param {object} [ownTrain]
     * @param {object[]} [nearby]
     * @param {object} [people]
     */
    update(camera, dt = 0, ownTrain = null, nearby = null, people = null) {
      eye.setFromMatrixPosition(camera.matrixWorld);
      const nearest = stations.reduce((best, station) => (station.at.distanceToSquared(eye) < best.at.distanceToSquared(eye) ? station : best));
      group.visible = nearest.at.distanceTo(eye) < SHOWN_M;
      if (!group.visible) return;
      if (nearest !== dressed) dress(nearest);
      upInView.value.set(0, 1, 0).transformDirection(camera.matrixWorldInverse);
      pigeons.update(camera, dressed.at, dt, ownTrain, nearby, people);
    },
  };
}
