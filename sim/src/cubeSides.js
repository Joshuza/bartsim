// Draws the sides of a cube picture, for what polished floors and windows mirror (stationProbe.js, saloonGlass.js).
// three.js smooths no edges in a cube, so drawn straight into one a lamp had steps for an edge.
// Here each side is drawn flat with its edges smoothed, and copied in.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

const SAMPLES = 4; // a pixel
// One for every station and window, and kept: made anew, its shader compiled again at each station and held a frame for 57 ms.
const QUAD = new FullScreenQuad(new THREE.ShaderMaterial({
  uniforms: { flat_side: { value: null } },
  vertexShader: 'varying vec2 at;\nvoid main() { at = uv; gl_Position = vec4( position.xy, 1.0, 1.0 ); }',
  fragmentShader: 'uniform sampler2D flat_side;\nvarying vec2 at;\nvoid main() { gl_FragColor = texture2D( flat_side, at ); }',
  depthTest: false,
  depthWrite: false,
}));

/**
 * @param {number} px the size each side is drawn at: the cube's own, or twice it for an edge smoother still
 * @returns {{flat: THREE.WebGLRenderTarget, copyTo(renderer: THREE.WebGLRenderer, cube: THREE.WebGLCubeRenderTarget, side: number): void, dispose(): void}}
 *   flat: draw a side into this, then copy it
 */
export function createCubeSides(px) {
  const flat = new THREE.WebGLRenderTarget(px, px, { type: THREE.HalfFloatType, samples: SAMPLES });
  return {
    flat,
    copyTo(renderer, cube, side) {
      const previous = renderer.getRenderTarget();
      renderer.setRenderTarget(cube, side);
      QUAD.material.uniforms.flat_side.value = flat.texture;
      QUAD.render(renderer);
      renderer.setRenderTarget(previous);
    },
    dispose() {
      flat.dispose();
    },
  };
}
