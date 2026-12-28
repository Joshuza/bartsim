// The cab's windows as the operator sees them. The cab view shows only the car's inside, so
// the windshield and the side windows were plain holes. Here the exterior's own panes are shown in
// the cab too, clear but for what a real pane throws back: about 8% of the light head on and more at
// a slant (placeLight.js GLASS). What they mirror is the cab itself, photographed once into a small
// cube from the operator's eye, so in a dark tunnel the console's screens and the pale walls hang
// faintly in the glass, and by day the view outside drowns them.
//
// The panes are the car model's (blender/build_fotf_car.py). No geometry is made here.
import * as THREE from 'three';
import { CAR } from './config.js';
import { KEEPS_ALPHA, lightAs } from './placeLight.js';

const PANES = /^(windshield_glass_|end_door_glass|cab_side_glass_|cab_door_glass)/; // and the door to the saloon
const CLEAR = /^(fotf|legacy)_glass_(clear|side|frit)/; // the panes with the border printed round each (frit): the inside's own border is narrower, and without it the clear part's edge drew a line across the sky
const CUBE_PX = 256;
const OPACITY = 0.015; // a clean pane's own tint
const NEAR_M = 0.05;
const FAR_M = 6; // the cab, and no farther

/** The clear panes of the cab, as meshes in the car's frame. */
function panesOf(exterior, material) {
  const group = new THREE.Group();
  group.name = 'cab_glass';
  exterior.updateWorldMatrix(true, true);
  const toCar = exterior.parent.matrixWorld.clone().invert();
  exterior.traverse((o) => {
    if (!o.isMesh || !CLEAR.test(o.material.name)) return;
    if (!PANES.test(o.name) && !PANES.test(o.parent?.name ?? '')) return;
    const pane = new THREE.Mesh(o.geometry, material);
    pane.name = PANES.test(o.name) ? o.name : o.parent.name; // which pane it is, for the rain on it
    pane.matrixAutoUpdate = false;
    pane.matrix.multiplyMatrices(toCar, o.matrixWorld);
    group.add(pane);
  });
  return group;
}

/**
 * Call before the exterior's meshes are batched (carBatch.js).
 * @param {THREE.Object3D} exterior the lead car's outside
 * @returns {{group: THREE.Group, light(level: number): void, capture(renderer: THREE.WebGLRenderer, scene: THREE.Scene, interior: THREE.Object3D): void}}
 */
export function createCabGlass(exterior) {
  const material = new THREE.MeshStandardMaterial({ name: 'cab_glass', color: 0x000000, roughness: 0.04, metalness: 0, transparent: true, ...KEEPS_ALPHA, opacity: OPACITY, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true });
  lightAs([material], 'GLASS');
  lightAs([material], 'CAB_LIT');
  material.defines.BAKED_SUN = '0.0'; // the sun is on the other side of the pane
  const group = panesOf(exterior, material);
  if (!group.children.length) console.error('The car model has no cab panes; the windshield stays an open hole.');
  let level = 1; // how bright the cab is now, and was when photographed
  let capturedAt = null;
  const fromCapture = new THREE.Matrix4(); // undoes the car's place when photographed
  const turned = new THREE.Matrix4(); // and how it has turned since

  return {
    group,
    material, // the rain on the glass draws on it (cabRain.js)

    /**
     * The cab's light (cabLight.js): the mirror image brightens and dims with it. It also turns with the
     * car: three.js holds a mirrored picture to the compass, and after the change of ends at SFO the
     * windshield showed the red door handle from beside the operator's seat as a stain.
     */
    light(now) {
      level = now;
      if (!capturedAt) return;
      material.envMapIntensity = level / capturedAt;
      material.envMapRotation.setFromRotationMatrix(turned.multiplyMatrices(group.matrixWorld, fromCapture));
    },

    /** Photograph the cab's inside from the operator's eye, behind the loading screen. */
    capture(renderer, scene, interior) {
      const target = new THREE.WebGLCubeRenderTarget(CUBE_PX, { type: THREE.HalfFloatType });
      const camera = new THREE.CubeCamera(NEAR_M, FAR_M, target);
      interior.updateWorldMatrix(true, true);
      group.updateWorldMatrix(true, false);
      camera.position.fromArray(CAR.eye).applyMatrix4(interior.matrixWorld);
      camera.coordinateSystem = renderer.coordinateSystem;
      camera.updateCoordinateSystem();
      camera.updateMatrixWorld();
      // Only the cab, so the mirror holds none of the place the trip began in.
      const keep = new Set([interior]);
      for (let o = interior.parent; o; o = o.parent) keep.add(o);
      const hidden = [];
      const hideBeside = (o) => {
        for (const child of o.children) {
          if (keep.has(child)) child !== interior && hideBeside(child);
          else if (child.visible && !child.isLight) hidden.push(child);
        }
      };
      hideBeside(scene);
      const { background } = scene;
      const interiorShown = interior.visible; // not in the Outside view, where a lost graphics context can come back (car.js setMode)
      interior.visible = true;
      for (const o of hidden) o.visible = false;
      scene.background = null;
      const previous = renderer.getRenderTarget();
      const pmrem = new THREE.PMREMGenerator(renderer);
      try {
        camera.children.forEach((face, i) => {
          renderer.setRenderTarget(target, i);
          renderer.clear();
          renderer.render(scene, face);
        });
        const old = material.envMap;
        material.envMap = pmrem.fromCubemap(target.texture).texture;
        material.needsUpdate = true;
        old?.dispose(); // taken again after a lost graphics context
        capturedAt = Math.max(level, 1e-3);
        fromCapture.copy(group.matrixWorld).invert();
      } finally {
        renderer.setRenderTarget(previous);
        scene.background = background;
        for (const o of hidden) o.visible = true;
        interior.visible = interiorShown;
        target.dispose();
        pmrem.dispose();
      }
    },
  };
}
