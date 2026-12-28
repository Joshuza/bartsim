// Shaders that three.js makes only when the open air first shows: the shadow maps' for trees and cars, and the sky's.
// A trip that starts underground met them as the train came out, up to 220 ms in one frame of a first ride.
// Made here from tiny stand-ins behind the loading screen (game.js). Nothing is fetched and nothing stays in the scene.
import { BufferGeometry, Color, DataTexture, DoubleSide, EquirectangularReflectionMapping, Float32BufferAttribute, FrontSide, Group, HalfFloatType, InstancedMesh, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, Scene, Texture, WebGLCubeRenderTarget } from 'three';
import { frameBuffer } from './frameBuffer.js';
import { castsShadow } from './sunShadows.js';

/** One copy of a triangle, in each sort of material that casts a shadow through a depth shader of its own. */
function shadowStandIns() {
  const shape = new BufferGeometry();
  for (const [name, size] of [['position', 3], ['normal', 3], ['uv', 2]]) shape.setAttribute(name, new Float32BufferAttribute(new Float32Array(3 * size), size));
  const car = new InstancedMesh(shape, new MeshStandardMaterial(), 1);
  car.setColorAt(0, new Color());
  const leaves = new InstancedMesh(shape, new MeshStandardMaterial({ map: new Texture(), alphaTest: 0.5, alphaToCoverage: true, side: DoubleSide }), 1);
  const group = new Group().add(car, leaves);
  // And each sort of solid caster (sunShadows.js castsShadow), one-sided and two-sided: met on the way, they held a frame.
  for (const side of [FrontSide, DoubleSide]) {
    const material = new MeshBasicMaterial({ side });
    const coloured = new InstancedMesh(shape, material, 1);
    coloured.setColorAt(0, new Color());
    group.add(new Mesh(shape, material), new InstancedMesh(shape, material, 1), coloured);
  }
  for (const mesh of group.children) castsShadow(mesh);
  return group;
}

/** Turn a tiny photo into a sky and draw it once, as environment.js does with the real one. */
function drawSky(renderer, samples) {
  const photo = new DataTexture(new Uint16Array(8), 2, 1, undefined, HalfFloatType);
  photo.mapping = EquirectangularReflectionMapping;
  photo.needsUpdate = true;
  // three.js throws this shader away with its material after each photo. Drawn with a copy, which nobody throws away, it
  // stays made for the real one.
  const { render } = renderer;
  let kept = null;
  renderer.render = (box, eye) => {
    const own = box.material; // thrown away by three.js after the last side
    box.material = kept ??= own.clone();
    render.call(renderer, box, eye);
    box.material = own;
  };
  let sky;
  try {
    sky = new WebGLCubeRenderTarget(1, { type: HalfFloatType }).fromEquirectangularTexture(renderer, photo);
  } finally {
    renderer.render = render;
  }
  const scene = new Scene();
  scene.background = sky.texture;
  const target = frameBuffer(samples);
  const before = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  renderer.render(scene, new PerspectiveCamera());
  renderer.setRenderTarget(before);
  for (const used of [photo, sky, target]) used.dispose();
}

/**
 * @param {import('three').WebGLRenderer} renderer
 * @param {import('three').Scene} scene
 * @param {(root: import('three').Object3D) => Promise<void>} prepare scene.js
 * @param {number} samples the frame's (grade.js samples)
 */
export async function readyOutdoorShaders(renderer, scene, prepare, samples) {
  drawSky(renderer, samples);
  const group = shadowStandIns();
  scene.add(group); // prepare() passes over what is not in the scene
  try {
    await prepare(group);
  } finally {
    scene.remove(group);
  }
}
