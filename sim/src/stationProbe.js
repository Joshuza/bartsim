// A reflection probe for each station: the station as it looks under its own baked
// light, captured once into a cube map when the model is ready, and given to the station's
// materials as their environment. Polished quarry tile and glazed tile then reflect the lamps
// and the walls round them, the rougher the material the blurrier, as glTF's roughness says.
//
// The baked light map already holds all the light falling on a surface, so the probe may add
// only the reflection. three.js would also light the surface from the probe's average colour
// (getIBLIrradiance), counting that light twice; specularOnly() takes that line out of the
// shader for materials with a light map.
import { DETAIL } from './qualityLevels.js';
import * as THREE from 'three';
import { createCubeSides } from './cubeSides.js';
import { lightAs } from './placeLight.js';
import { POLISH_PROBE_GAIN, STATION_PROBE } from './config.js';
import { leftOutOfProbe, polishOf, stationKey } from './wetReflection.js';
import { createRest, nextFrame, spendNewShader } from './nextFrame.js';
import { drawShown, lightsOf } from './scene.js';
import { isStation, probeSpot } from './stationProbeSpots.js';
import { hallFor } from './stationHalls.js';
import { lowerHallFor } from './lowerHalls.js';
import './textures.js'; // adds its light map step to the shader text that SPECULAR_ONLY below copies

const WARM_LAYER = 26; // what warm() draws is on this layer for that draw alone
const HALL_LAYER = 27; // and the station while its picture is taken

const IRRADIANCE = 'iblIrradiance += getIBLIrradiance( geometryNormal );';
const SPECULAR_ONLY = THREE.ShaderChunk.lights_fragment_maps.replace(IRRADIANCE, '');
if (SPECULAR_ONLY === THREE.ShaderChunk.lights_fragment_maps) {
  console.error('stationProbe: three.js lights_fragment_maps changed; station reflections will also light the walls');
}

/**
 * The probe gives a light-mapped material reflections only, not a second helping of diffuse light. It comes after the
 * material's own shader changes (the station wear, stationGrain.js) and keeps them: it replaced them before.
 */
function specularOnly(material) {
  const before = material.onBeforeCompile;
  const key = material.customProgramCacheKey;
  material.onBeforeCompile = (shader, renderer) => {
    before?.call(material, shader, renderer);
    shader.fragmentShader = shader.fragmentShader.replace('#include <lights_fragment_maps>', SPECULAR_ONLY);
  };
  material.customProgramCacheKey = () => `${key?.call(material) ?? ''}station-probe-specular-only`;
}

/** Whether a station's material mirrors its hall: not where it stands in the street's daylight, which mirrors the sky (models.js). */
export const mirrorsHall = (material) => 'envMap' in material && material.isMeshStandardMaterial && material.defines?.OUTDOORS === undefined;

/**
 * @param {THREE.WebGLRenderer} renderer
 * @param {THREE.Scene} scene
 * @returns {(root: THREE.Object3D) => ((sliceMs?: number) => Promise<void>) | null} call with each loaded model
 *   before its shaders compile; for a station it returns the capture, to run once it is prepared
 */
export function createStationProbes(renderer, scene) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileCubemapShader(); // now, behind the loading screen, not in the first station's frame
  const box = new THREE.Box3();
  const centre = new THREE.Vector3();
  const warmEye = new THREE.PerspectiveCamera();
  warmEye.layers.set(WARM_LAYER);
  const warmed = new WeakSet(); // the shaders warm() has drawn with

  /**
   * With the station alone in view (no trains, people or other models, every piece shown),
   * draw what the eye sees into a target, or see to it that its shaders are built for that.
   * The baked light is all it is seen by. The scene's lights are turned down to nothing, not left out: a shader is
   * built for a number of lights, and without them every station's were all built twice, up to 430 ms in a frame.
   * @returns {Promise<void> | undefined} the compile, when compiling
   */
  function stationAlone(root, eye, target, compile = false) {
    const lights = lightsOf(scene).map((light) => [light, light.intensity]);
    const shown = root.visible;
    const pieces = [];
    const signs = []; // hidden while the picture is taken (wetReflection.js leftOutOfProbe)
    root.traverse((o) => {
      o.layers.enable(HALL_LAYER);
      if (Number.isFinite(o.userData.s0)) pieces.push([o, o.visible]);
      if (o.isMesh) for (const m of [o.material].flat()) if (m.visible && leftOutOfProbe(m.name)) signs.push(m);
    });
    const background = scene.background;
    const previous = renderer.getRenderTarget();
    try {
      for (const [o] of lights) {
        o.layers.enable(HALL_LAYER);
        o.layers.enable(WARM_LAYER);
        o.intensity = 0;
      }
      root.visible = true;
      for (const [o] of pieces) o.visible = true;
      for (const m of signs) m.visible = false;
      scene.background = null;
      renderer.setRenderTarget(target);
      // Only the station's materials: given the whole scene, three.js also compiled every hidden
      // material (cab, trains, tunnels) for a scene with no lights, 30 shaders at the first station.
      if (compile) return renderer.compileAsync(root, eye, scene);
      renderer.clear();
      renderer.render(scene, eye);
    } finally {
      renderer.setRenderTarget(previous);
      for (const [o, intensity] of lights) o.intensity = intensity;
      root.visible = shown;
      for (const [o, v] of pieces) o.visible = v;
      for (const m of signs) m.visible = true;
      scene.background = background;
    }
  }

  /**
   * Draw one mesh of each material into the target, alone, a few milliseconds of it in each frame. The first draw with a
   * shader finishes it on the GPU, compiled or not: all of them in the first face held a frame for 217 ms.
   * It costs that again here, though prepare() has drawn with it: this target is of another kind than the frame's. So while
   * driving each new one has some frames to itself; a few together held one for 133 ms.
   */
  async function warm(root, target, sliceMs) {
    const byMaterial = new Map();
    root.traverse((o) => o.isMesh && byMaterial.set([o.material].flat().map((m) => m.uuid).join(), o));
    const rest = createRest(sliceMs);
    for (const mesh of byMaterial.values()) {
      if (!root.parent) return;
      mesh.layers.enable(WARM_LAYER);
      drawShown(scene, mesh, () => stationAlone(root, warmEye, target));
      mesh.layers.disable(WARM_LAYER);
      const fresh = [mesh.material].flat().map((m) => renderer.properties.get(m).currentProgram).filter((program) => program && !warmed.has(program));
      for (const program of fresh) warmed.add(program);
      if (fresh.length && sliceMs === undefined) spendNewShader(); // a slice is given only behind the loading screen (models.js)
      await rest();
    }
  }

  return function addProbe(root) {
    if (!STATION_PROBE.enabled || !isStation(root)) return null;
    // The probe goes on the materials now, still blank, so their shaders compile once with it
    // (scene.js prepare). The capture comes after, a face a frame, into the same texture: done
    // in one go before the shaders compiled, it held a frame for about 400 ms at every station.
    const target = new THREE.WebGLCubeRenderTarget(DETAIL.reflectionPx, { type: THREE.HalfFloatType, depthBuffer: false });
    const probe = pmrem.fromCubemap(target.texture);
    box.setFromObject(root).getCenter(centre);
    const spot = probeSpot(centre.x, centre.z);
    const below = lowerHallFor(spot); // 12th St and 19th St: a second picture, of the hall downstairs
    const lower = below && { below: below.below, probe: pmrem.fromCubemap(target.texture), probeAt: new THREE.Vector3(...below.spot), hallBox: below.hall, materials: [], taken: false };
    const materials = new Set();
    root.traverse((o) => o.isMesh && [o.material].flat().forEach((m) => materials.add(m)));
    const station = stationKey(root);
    for (const m of materials) {
      if (!mirrorsHall(m)) continue;
      m.envMap = probe.texture;
      lower?.materials.push(m);
      m.envMapIntensity = STATION_PROBE.intensity;
      if (m.lightMap) specularOnly(m);
      lightAs([m], 'PROBE_LIT');
      lightAs([m], 'STATION_HALL'); // a station's own surface, which gets wet in the rain where it is open to the sky (placeLight.js)
      const polish = polishOf(station, m.name);
      if (polish) {
        m.defines = { ...m.defines, POLISH: '' }; // it reads the picture through the hall's box (placeLight.js)
        m.envMapIntensity = STATION_PROBE.intensity * (1 + POLISH_PROBE_GAIN * polish); // the lamps in it, at every level
      }
      m.needsUpdate = true;
    }
    root.userData.probe = probe; // models.js frees them with the model
    if (lower) root.userData.lower = lower;

    return async function capture(sliceMs) {
      // From about the middle of the station, a little above a person's head on the platform, in open air.
      box.setFromObject(root).getCenter(centre);
      if (spot) centre.fromArray(spot);
      else console.warn('stationProbe: no spot for this station, run scripts/stationProbeSpots.mjs');
      root.userData.probeAt = centre.clone(); // the hall the trains' windows mirror is round it (carBatch.js trainLight)
      root.userData.hallBox = hallFor(spot); // and its own box, if it has a polished floor
      const camera = new THREE.CubeCamera(0.1, STATION_PROBE.farM, target);
      camera.layers.set(HALL_LAYER); // its six sides share it
      camera.coordinateSystem = renderer.coordinateSystem;
      camera.updateCoordinateSystem();
      const sides = createCubeSides(2 * DETAIL.reflectionPx); // the lamps' edges show in a polished floor
      try {
        await stationAlone(root, camera.children[0], sides.flat, true);
        await warm(root, sides.flat, sliceMs);
        for (const hall of [root.userData, lower].filter(Boolean)) {
          camera.position.copy(hall.probeAt);
          camera.updateMatrixWorld();
          for (let face = 0; face < 6; face++) {
            await nextFrame();
            if (!root.parent) return; // freed already: the train has left it
            stationAlone(root, camera.children[face], sides.flat);
            sides.copyTo(renderer, target, face);
          }
          pmrem.fromCubemap(target.texture, hall.probe);
        }
        if (lower) lower.taken = true;
      } finally {
        sides.dispose();
        target.dispose();
      }
    };
  };
}
