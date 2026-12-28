// The traffic lights and stop signs on the streets beside the line. The poles are modelled in
// blender/street_signals.py and where they stand comes from pipeline/signal_places.py; this file draws
// them there and lights their lamps.
//
// A lamp needs no telling when to change: every pole carries the moments its crossing's green, yellow and red
// begin (trafficSignals.js, which the cars go by too), and the shader compares them with the clock. So a
// frame only sends one number to the graphics card, however many poles there are. The list of poles near the
// camera is made again when the camera has gone LIST_AGAIN_M.
import * as THREE from 'three';
import { lightAs } from './placeLight.js';
import { castsShadow } from './sunShadows.js';
import { sendFirst, stand } from './trafficPlacement.js';
import { ROUND_S, timesOf } from './trafficSignals.js';

const KINDS = ['corner', 'mast_5', 'mast_8', 'mast_11', 'stop', 'yield']; // in the order of signal_places.py
const GRADES = [{ name: 'near', toM: 60 }, { name: 'far', toM: 420 }]; // a head is under two pixels past the last
const LIST_AGAIN_M = 12;

const LIT = 6; // how bright a lit lamp is, enough for the picture's glow (grade.js) to show; set by eye
// The lamps' light, linear: red, yellow and the bluish green of a signal.
const LAMPS = 'mat3( 1.0, 0.04, 0.015,  1.0, 0.42, 0.02,  0.03, 0.9, 0.42 )';

function swap(source, find, replacement) {
  if (!source.includes(find)) throw new Error(`three.js changed its shaders: the street signals' lamps need a new place for ${find}`);
  return source.replace(find, replacement);
}

/** One material for the poles, the signs and the lamps. The vertex colours say which is which (blender/street_signals.py). */
function signalMaterial(clock) {
  const material = new THREE.MeshStandardMaterial({ vertexColors: true });
  material.name = 'street_signal';
  material.onBeforeCompile = (shader) => {
    shader.uniforms.clock = clock;
    const vertex = swap(shader.vertexShader, '#include <color_vertex>', `
      vColor = color;
      vLamp = step( 0.95, color.a ) * color.rgb;
      float into = mod( clock - changes.x, ${ROUND_S.toFixed(1)} );
      vec3 lit = into < changes.y ? vec3( 0.0, 0.0, 1.0 ) : into < changes.z ? vec3( 0.0, 1.0, 0.0 ) : vec3( 1.0, 0.0, 0.0 );
      vLit = dot( vLamp, lit );`);
    shader.vertexShader = `uniform float clock;\nattribute vec3 changes;\nvarying vec3 vLamp;\nvarying float vLit;\n${vertex}`;
    let fragment = swap(shader.fragmentShader, '#include <color_fragment>', `
      float lamp = step( 0.5, vLamp.r + vLamp.g + vLamp.b );
      vec3 glow = ${LAMPS} * vLamp;
      diffuseColor.rgb = mix( vColor.rgb, glow * 0.05, lamp );`);
    fragment = swap(fragment, '#include <roughnessmap_fragment>', 'float roughnessFactor = mix( vColor.a / 0.9, 0.3, lamp );');
    fragment = swap(fragment, '#include <emissivemap_fragment>', `totalEmissiveRadiance = glow * lamp * vLit * ${LIT.toFixed(1)};`);
    shader.fragmentShader = `varying vec3 vLamp;\nvarying float vLit;\n${fragment}`;
  };
  return material;
}

const UNTIMED = { offsetS: 0 }; // a sign's pole: its lamps' moments are never read

/**
 * The poles of road_traffic.json as the sim needs them: how each stands, its kind, and the moments of its
 * lamps: when its green begins, and how long after that the yellow and the red do.
 * Each is x and y (decimetres), z (centimetres), heading (degrees), kind, crossing and turn. A stop sign that
 * OpenStreetMap maps away from the crossings the cars use has crossing -1, and no lamps (signal_places.mapped).
 */
export function polesOf({ signals = [], crossings = [] }) {
  return signals.map(([x, y, z, degrees, kind, crossing, turn]) => {
    const heading = (degrees * Math.PI) / 180;
    const position = new THREE.Vector3(x / 10, z / 100, -y / 10);
    const { green, yellow, red } = timesOf(crossings[crossing] ?? UNTIMED, turn);
    const after = (moment) => (moment - green + ROUND_S) % ROUND_S;
    return { kind, position, matrix: stand(new THREE.Matrix4(), position, new THREE.Vector3(Math.cos(heading), 0, -Math.sin(heading))), changes: [green, after(yellow), after(red)] };
  });
}

/** Room for every pole of one kind, in one grade. */
function copiesOf(root, name, material, capacity) {
  const model = root.getObjectByName(name);
  if (!model?.isMesh) throw new Error(`road_vehicles.glb has no ${name}`);
  model.updateMatrix();
  const mesh = new THREE.InstancedMesh(model.geometry, material, Math.max(capacity, 1));
  const changes = new THREE.InstancedBufferAttribute(new Float32Array(Math.max(capacity, 1) * 3), 3);
  model.geometry.setAttribute('changes', changes);
  Object.assign(mesh, { name, frustumCulled: false, visible: false, count: 0 });
  castsShadow(mesh);
  return { mesh, changes, ownSize: model.matrix };
}

/**
 * @param {THREE.Object3D} root the models, road_vehicles.glb
 * @param {{ signals?: number[][], crossings?: object[] }} places road_traffic.json
 */
export function createSignals(root, places) {
  const clock = { value: 0 };
  const material = signalMaterial(clock);
  lightAs([material], 'OUTDOORS');
  const poles = polesOf(places);
  const group = new THREE.Group();
  group.name = 'street signals';
  const kinds = KINDS.map((kind, k) => GRADES.map(({ name }) => copiesOf(root, `${kind}_${name}`, material, poles.filter((pole) => pole.kind === k).length)));
  group.add(...kinds.flat().map(({ mesh }) => mesh));
  const listedAt = new THREE.Vector3(Infinity, 0, 0);
  const placed = new THREE.Matrix4();

  /** Sort the poles near the camera into their kinds and grades. */
  function list(eye) {
    listedAt.copy(eye);
    for (const { mesh } of kinds.flat()) mesh.count = 0;
    for (const { kind, position, matrix, changes } of poles) {
      const grade = GRADES.findIndex(({ toM }) => position.distanceTo(eye) <= toM);
      if (grade < 0) continue;
      const copies = kinds[kind][grade];
      copies.mesh.setMatrixAt(copies.mesh.count, placed.multiplyMatrices(matrix, copies.ownSize)); // a compressed model has a size of its own
      copies.changes.setXYZ(copies.mesh.count, ...changes);
      copies.mesh.count += 1;
    }
    for (const { mesh, changes } of kinds.flat()) {
      mesh.visible = mesh.count > 0;
      if (!mesh.visible) continue;
      sendFirst(mesh.instanceMatrix, mesh.count);
      sendFirst(changes, mesh.count);
    }
  }

  return {
    group,
    /** @param {number} timeS the run's time of day @param {THREE.Vector3} eye where the camera is */
    update(timeS, eye) {
      clock.value = timeS % ROUND_S; // a small number, which the shader can count finely
      if (!(listedAt.distanceTo(eye) < LIST_AGAIN_M)) list(eye);
    },
  };
}
