// The street lamps themselves: the whole post near the camera, and a point of light for every one farther off.
// The model is made in blender/street_lamp.py. Where the lamps stand comes from pipeline/night_lamps.py, and the lights of
// the streets and houses beyond those, out to the hills, from pipeline/far_lights.py.
import * as THREE from 'three';
import { fetchAsset } from './fetchAsset.js';
import { LAMPS_LOOK } from './config.js';
import { farPoints, nearPoints, pointMaterial, POST_M, STREET_KINDS, vec3 } from './farLights.js';
import { createLampLight, LAMP_ROW } from './lampLight.js';
import { unpackLamps } from './packedLamps.js';
import { bringLater } from './nextFrame.js';
import { lightAs, PLACE } from './placeLight.js';
import { loadGltf } from './scene.js';

const MODEL_URL = '/sf/street_lamp.glb';
const PLACES_URL = '/sf/lamps.bin';
const FAR_URL = '/sf/far_lights.bin';
const POSTS = 1200; // the most that stand within POST_M
const LIST_AGAIN_M = 30;
// How far each kind's light hangs over its post's foot (pipeline/night_lamps.py HEAD_M), and the model's own (blender/street_lamp.py):
// a post is drawn that long, so a main road's foot stands on its ground as a side street's does.
export const HANG_M = [8.5, 10.5, 18.0];
const MODEL_HANG_M = 8.5;

function postMaterial() {
  const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5 });
  material.name = 'street_lamp';
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = `varying float vFace;\n${shader.vertexShader}`.replace('#include <color_vertex>', '#include <color_vertex>\n  vFace = step(0.95, color.a);');
    shader.fragmentShader = `varying float vFace;\n${shader.fragmentShader}`
      .replace('#include <color_fragment>', 'diffuseColor.rgb *= vColor.rgb;')
      .replace('#include <emissivemap_fragment>', `totalEmissiveRadiance = hour.y * ${vec3(LAMPS_LOOK.lampColour)} * ${LAMPS_LOOK.near.toFixed(1)} * vFace;`);
  };
  return material;
}

const bytesOf = (url) => fetchAsset(url).then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`${url} answered ${r.status}`))));

/**
 * The lamps. The posts stand by day as well, so lamps.bin (1.2 MB) and the model are fetched the first time the open air
 * is ahead. Their light, the points of the lamps past the posts and far_lights.bin wait until the lamps first come
 * on (dayTime.js): a trip by day never makes them.
 * @param {THREE.WebGLRenderer} renderer
 * @param {THREE.Scene} scene
 * @param {(root: THREE.Object3D) => Promise<unknown>} prepare compiles the materials ahead of time (scene.js)
 * @param {(bringing: Promise<unknown>) => void} [onAsked] told once, when the lamps are asked for
 */
export async function createStreetLamps(renderer, scene, prepare, onAsked = () => {}) {
  let lamps = null;
  let asked = false;
  return {
    /** Draw the lamps' light on the ground again, after a lost graphics context. */
    stale: () => lamps?.stale(),
    /**
     * @param {THREE.Camera} camera @param {number} daylight above 0 where a street can be in view: in the open, or within 600 m of a portal (game.js)
     * @param {boolean} [soon] the open air is ahead (tripStart.js opensSoon): fetched and compiled then, the lamps' shader
     *   is not made in the frames at the portal
     */
    update(camera, daylight, soon = false) {
      if (lamps) return lamps.update(camera, daylight);
      if (asked || !(daylight > 0 || soon)) return;
      asked = true;
      onAsked(bringLater(async () => { lamps = await loadStreetLamps(renderer, scene, prepare); }, (error) => console.error('The street lamps did not load', error)));
    },
  };
}

async function loadStreetLamps(renderer, scene, prepare) {
  const [root, rows] = await Promise.all([loadGltf(MODEL_URL), bytesOf(PLACES_URL).then(unpackLamps)]);
  const eye = new THREE.Vector3();
  const drawn = new THREE.Vector4(); // where on the canvas the picture is drawn
  const placed = new THREE.Matrix4();
  const stretched = HANG_M.map((m) => new THREE.Matrix4().makeScale(1, m / MODEL_HANG_M, 1));
  const posts = postMaterial();
  lightAs([posts], 'OUTDOORS');
  // A compressed copy of the model keeps its points in a box of its own, and the way out of it in its matrix.
  const model = root.getObjectByName('street_lamp');
  model.updateMatrix();
  const post = new THREE.InstancedMesh(model.geometry, posts, POSTS);
  post.frustumCulled = false;
  post.count = 1;
  const group = new THREE.Group();
  group.name = 'street lamps';
  group.add(post);
  // Hidden until it is ready: shown meanwhile, the first frame to draw it waited for the compile (42 ms at the first open
  // air out of a tunnel, on a cold start). In the scene all the same, as prepare() passes over what is not.
  group.visible = false;
  scene.add(group);
  await prepare(group);
  const listedAt = new THREE.Vector3(Infinity, 0, 0); // where the posts were last listed; the points of light skip their lamps
  let night = null;
  const lightUp = () => {
    const look = pointMaterial();
    look.uniforms.postsAt.value = listedAt;
    const lights = new THREE.Group().add(nearPoints(rows, look));
    prepare(lights).then(() => group.add(lights)).catch((error) => console.error('The lamps did not light', error));
    bytesOf(FAR_URL).then((bytes) => lights.add(farPoints(bytes, look))).catch((error) => console.error('The far lights did not load', error));
    return { light: createLampLight(rows), lights, look };
  };
  return {
    stale: () => night?.light.stale(),
    /** @param {THREE.Camera} camera @param {number} daylight above 0 where a street can be in view: in the open, or within 600 m of a portal (game.js) */
    update(camera, daylight) {
      eye.setFromMatrixPosition(camera.matrixWorld);
      const on = PLACE.hour[1];
      group.visible = daylight > 0;
      if (on > 0) night ??= lightUp();
      if (night) {
        night.lights.visible = on > 0;
        night.look.uniforms.heightPx.value = renderer.getViewport(drawn).w * renderer.getPixelRatio(); // the picture's, not the canvas's (grade.js)
        night.light.update(renderer, eye, on);
      }
      if (listedAt.distanceTo(eye) < LIST_AGAIN_M || !group.visible) return;
      listedAt.copy(eye);
      let count = 0;
      for (let i = 0; i < rows.length && count < POSTS; i += LAMP_ROW) {
        if (rows[i + 4] >= STREET_KINDS || Math.abs(rows[i] - eye.x) >= POST_M || Math.abs(rows[i + 2] - eye.z) >= POST_M) continue;
        post.setMatrixAt(count++, placed.makeRotationY(rows[i + 5]).setPosition(rows[i], rows[i + 1], rows[i + 2]).multiply(stretched[rows[i + 4]]).multiply(model.matrix));
      }
      post.count = count;
      post.instanceMatrix.needsUpdate = true;
    },
  };
}
