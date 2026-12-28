// The station pigeons: feral rock pigeons that stand, look round, peck, walk a little way along their wall with the
// pigeon's head bob, and flutter off along it when a train runs past or a person comes near.
// The bird is blender/build_pigeon.py (assets/sf/pigeon.glb); where each stands is in dressing.json (pipeline/place_dressing.py)
// and how far it may walk along its wall in pigeons.json (pipeline/pigeon_walks.py).
// All the birds of the dressed station are one InstancedMesh: one draw call. Each bird's place and turn is its instance matrix;
// the bend of its head, wings and legs are a few numbers per bird read by the vertex shader, with the weights the model carries.
// Birds out of view, or farther than ANIMATE_M, are not moved. Nothing is allocated per frame.
//
// How pigeons move: walking, the head is held still in space and then thrust
// forward, once a step, about 5 cm (Dunlap & Mowrer 1930; Troje & Frost 2000); a peck is a quick dip of the head to the ground
// with the body tipped forward; taking off, the wings beat about 9 times a second.
import * as THREE from 'three';
import { KEEPS_ALPHA } from './placeLight.js';

export const PIGEON = /^pigeon/;
const NECK = [0, 0.125, 0.06]; // the pivots of blender/build_pigeon.py PIVOTS
const SHOULDER = [0.04, 0.127, 0.04];
const ANIMATE_M = 45; // a 32 cm bird is about 8 px long from here on a 1440 px wide screen: its head bob no longer shows
const SEEN_RADIUS_M = 0.5; // round a bird's feet, for the check that it is in view
const WALK_MPS = 0.22; // an unhurried walk [ASSUMED], read off videos of pigeons on platforms
const STEP_M = 0.055; // one step, and one head bob
const THRUST_SHARE = 0.3; // of a step, the time the head moves forward; the rest it is held still in space
const PECK_S = 0.42; // one peck, down and up again
const STARTLE_TRAIN_M = 7; // a moving train passing this near, side to side, puts a bird up
const STARTLE_TRAIN_MPS = 1;
const STARTLE_PERSON_M = 0.9;
const LOOK_EVERY_S = 0.2; // how often a bird checks for trains and people
const CALM_S = 6; // after a fright, before the next
const FLAP_HZ = 9;
const SHADOW_M = 0.085; // the shadow's half width, and how dark its middle is
const SHADOW_DARK = 0.45;

const vertexHead = /* glsl */ `
attribute vec3 pose;  // head: pitch (down), turn, thrust (forward, m)
attribute vec4 limbs; // wings: spread, flap; legs: step phase (radians), step length (m)
attribute vec2 parts; // weights: head, 1 - wing
attribute vec2 more;  // weights: sheen of the neck, 1 - leg
varying float vSheen;
const vec3 NECK = vec3(${NECK.join(', ')});
const vec3 SHOULDER = vec3(${SHOULDER.join(', ')});
mat3 turnX(float a) { float c = cos(a), s = sin(a); return mat3(1.0, 0.0, 0.0, 0.0, c, s, 0.0, -s, c); }
mat3 turnY(float a) { float c = cos(a), s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }
mat3 turnZ(float a) { float c = cos(a), s = sin(a); return mat3(c, s, 0.0, -s, c, 0.0, 0.0, 0.0, 1.0); }
`;

// The head turns about the neck, the more the nearer the head; the wings open out and beat about the shoulders; the feet swing.
const vertexMove = /* glsl */ `
  vSheen = more.x;
  float side = position.x < 0.0 ? -1.0 : 1.0;
  float head = parts.x, wing = 1.0 - parts.y, leg = 1.0 - more.y;
  mat3 headTurn = turnY(pose.y * head) * turnX(pose.x * head);
  vec3 shoulder = SHOULDER * vec3(side, 1.0, 1.0);
  mat3 wingTurn = turnZ(side * limbs.y) * turnY(-side * limbs.x * 1.35);
  mat3 turn = head > 0.0 ? headTurn : wing > 0.5 ? wingTurn : mat3(1.0);
  vec3 moved = position;
  if (head > 0.0) moved = NECK + headTurn * (position - NECK) + vec3(0.0, 0.0, pose.z * head);
  else if (wing > 0.5) moved = shoulder + wingTurn * (position - shoulder);
  else if (leg > 0.0) {
    float swing = limbs.z + (side > 0.0 ? 0.0 : 3.14159);
    moved += leg * limbs.w * vec3(0.0, 0.35 * max(cos(swing), 0.0), 0.5 * sin(swing));
  }
`;

/** The bird's own light, as the station's other small things take it (stationDressing.js), and the sheen of its neck. */
function birdMaterial(upInView, light) {
  const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85 });
  material.name = 'pigeon';
  material.onBeforeCompile = (shader) => {
    shader.uniforms.upInView = upInView;
    shader.vertexShader = (vertexHead + shader.vertexShader)
      .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>\n${vertexMove}\nobjectNormal = turn * objectNormal;`)
      .replace('#include <begin_vertex>', 'vec3 transformed = moved;');
    shader.fragmentShader = `uniform vec3 upInView;\nvarying float vSheen;\n${shader.fragmentShader}`.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
      // the neck shows green where it faces the eye and purple where it turns away: a colour of the feathers' structure
      float facing = abs(dot(normal, normalize(vViewPosition)));
      // a sheen over the grey, about as bright as the grey itself, so it reads as a gloss and not as paint
      diffuseColor.rgb = mix(diffuseColor.rgb, mix(vec3(0.075, 0.045, 0.085), vec3(0.04, 0.08, 0.05), smoothstep(0.3, 0.85, facing)), 0.5 * vSheen);
      totalEmissiveRadiance += diffuseColor.rgb * (${light.fill.toFixed(3)} + ${light.overhead.toFixed(3)} * (0.5 + 0.5 * dot(normal, upInView)));`,
    );
  };
  return material;
}

/** A soft dark oval under each bird, on the floor beneath it, darkest in the middle. */
function shadowMesh(room) {
  const geometry = new THREE.CircleGeometry(SHADOW_M, 16).rotateX(-Math.PI / 2).scale(1, 1, 1.6).translate(0, 0.003, -0.02);
  const shade = new Float32Array(4 * geometry.getAttribute('position').count); // black, and see-through but for the middle
  shade[3] = SHADOW_DARK;
  geometry.setAttribute('color', new THREE.BufferAttribute(shade, 4));
  const material = new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, ...KEEPS_ALPHA, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const shadows = new THREE.InstancedMesh(geometry, material, room);
  shadows.name = 'pigeon shadows';
  shadows.frustumCulled = false;
  shadows.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  return shadows;
}

/** The model's weights under the names the shader reads (glTF's two UV sets, which three.js names uv and uv1). */
function birdGeometry(root) {
  let found = null;
  root.traverse((child) => {
    if (child.isMesh && !found) found = child;
  });
  if (!found) throw new Error('pigeon.glb has no mesh');
  const geometry = found.geometry;
  geometry.setAttribute('parts', geometry.getAttribute('uv'));
  geometry.setAttribute('more', geometry.getAttribute('uv1'));
  geometry.deleteAttribute('uv');
  geometry.deleteAttribute('uv1');
  return geometry;
}

const smooth = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : t * t * (3 - 2 * t));
const toward = (value, target, rate, dt) => value + (target - value) * Math.min(1, rate * dt);
const HOLD = 1 - THRUST_SHARE;

/** The head's place ahead of the body, through one step (0 to 1): held in space while the body walks on, then thrust ahead. */
export function headBob(f) {
  return f < HOLD ? STEP_M * (HOLD / 2 - f) : STEP_M * (-HOLD / 2 + HOLD * smooth((f - HOLD) / THRUST_SHARE));
}

/** One bird: where along its strip it is, which way it faces, what it is doing and how far into it. */
function newBird(seed) {
  let n = seed;
  const random = () => (n = (n * 9301 + 49297) % 233280) / 233280;
  return {
    random, home: new THREE.Vector3(), alongX: 1, alongZ: 0, back: 0, ahead: 0, size: 1,
    at: 0, from: 0, goal: 0, yaw: 0, faceYaw: 0, hop: 0, state: 'stand', timeS: 0, lastS: 1, count: 0,
    lookS: 0, lookYaw: 0, scaredS: -CALM_S, checkS: 0,
    pitch: 0, headYaw: 0, thrust: 0, dip: 0, spread: 0, flap: 0, phase: 0, stride: 0,
  };
}

/**
 * @param {THREE.Object3D} root pigeon.glb
 * @param {{value: THREE.Vector3}} upInView shared with the station's other small things
 * @param {{fill: number, overhead: number}} light the station light they take too (people.js STATION_LIGHT)
 * @param {number} most room for the station that has the most pigeons
 */
export function createPigeons(root, upInView, light, most) {
  const geometry = birdGeometry(root);
  const mesh = new THREE.InstancedMesh(geometry, birdMaterial(upInView, light), Math.max(1, most));
  mesh.name = 'pigeons';
  mesh.frustumCulled = false; // the birds are checked one by one below
  const room = mesh.count;
  const shadows = shadowMesh(room);
  mesh.add(shadows); // stands where the birds' mesh stands
  const pose = new THREE.InstancedBufferAttribute(new Float32Array(3 * room), 3).setUsage(THREE.DynamicDrawUsage);
  const limbs = new THREE.InstancedBufferAttribute(new Float32Array(4 * room), 4).setUsage(THREE.DynamicDrawUsage);
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  geometry.setAttribute('pose', pose);
  geometry.setAttribute('limbs', limbs);
  const birds = Array.from({ length: room }, (_, i) => newBird(1234 * (i + 1)));
  let shown = 0;
  let clockS = 0;
  // kept between frames
  const matrix = new THREE.Matrix4(), turn = new THREE.Quaternion(), dipTurn = new THREE.Quaternion(), scale = new THREE.Vector3();
  const along = new THREE.Vector3(), world = new THREE.Vector3(), eye = new THREE.Vector3(), feet = new THREE.Vector3();
  const axisY = new THREE.Vector3(0, 1, 0), axisX = new THREE.Vector3(1, 0, 0), angles = new THREE.Euler();
  const frustum = new THREE.Frustum(), viewProjection = new THREE.Matrix4(), sphere = new THREE.Sphere(new THREE.Vector3(), SEEN_RADIUS_M);

  /** The spot along its strip where a bird stands, from the station's `at`. */
  const spotOf = (bird, target) => target.copy(bird.home).addScaledVector(along.set(bird.alongX, 0, bird.alongZ), bird.at);
  const facingTo = (bird, goal) => Math.atan2(bird.alongX, bird.alongZ) + (goal < bird.at ? Math.PI : 0);

  function start(bird, state, lastS) {
    bird.state = state;
    bird.timeS = 0;
    bird.lastS = lastS;
  }

  /** What a bird does next, once it has finished what it was doing. */
  function choose(bird) {
    const r = bird.random();
    const strip = bird.back + bird.ahead;
    if (strip > 0.15 && r < 0.4) {
      let goal = -bird.back + bird.random() * strip;
      if (Math.abs(goal - bird.at) < 0.12) goal = bird.at + (goal < bird.at ? -0.12 : 0.12);
      bird.goal = Math.min(bird.ahead, Math.max(-bird.back, goal));
      bird.faceYaw = facingTo(bird, bird.goal);
      start(bird, 'walk', 1 + Math.abs(bird.goal - bird.at) / WALK_MPS);
    } else if (r < 0.75) {
      bird.count = 2 + Math.floor(bird.random() * 4);
      start(bird, 'peck', bird.count * PECK_S + 0.3);
    } else {
      start(bird, 'stand', 1.5 + bird.random() * 4);
    }
  }

  /** Something came near: flutter to the far end of the strip, or up and down where it stands if it has no room. */
  function startle(bird, fromX, fromZ) {
    if (clockS - bird.scaredS < CALM_S || bird.state === 'flutter') return;
    bird.scaredS = clockS;
    spotOf(bird, feet);
    const away = (feet.x - fromX) * bird.alongX + (feet.z - fromZ) * bird.alongZ;
    bird.from = bird.at;
    bird.goal = bird.back + bird.ahead < 0.25 ? bird.at : away >= 0 ? bird.ahead : -bird.back;
    if (bird.goal !== bird.at) bird.faceYaw = facingTo(bird, bird.goal);
    start(bird, 'flutter', Math.max(0.7, Math.abs(bird.goal - bird.at) / 1.2));
  }

  function look(bird, dt, alert) {
    bird.lookS -= dt;
    if (bird.lookS <= 0) {
      bird.lookS = (alert ? 0.4 : 0.7) + bird.random() * (alert ? 0.9 : 2.2);
      bird.lookYaw = (bird.random() * 2 - 1) * (alert ? 1.1 : 0.7);
    }
    bird.headYaw = toward(bird.headYaw, bird.lookYaw, 14, dt);
  }

  /** A few pecks at the floor, the body tipped forward; gives the head's pitch. */
  function peck(bird, dt) {
    const into = bird.timeS - 0.15; // the body tips forward first
    const k = into / PECK_S;
    bird.dip = 0.42 * smooth(bird.timeS / 0.15) * smooth((bird.lastS - bird.timeS) / 0.15);
    const f = k - Math.floor(k);
    const down = into <= 0 || k >= bird.count ? 0 : f < 0.3 ? smooth(f / 0.3) : f < 0.42 ? 1 : 1 - smooth((f - 0.42) / 0.38);
    bird.thrust = toward(bird.thrust, 0.015 * down, 30, dt);
    return into <= 0 || k >= bird.count ? 0.6 * bird.dip : 0.25 + 1.15 * down;
  }

  function walk(bird, dt) {
    const off = Math.abs(Math.atan2(Math.sin(bird.faceYaw - bird.yaw), Math.cos(bird.faceYaw - bird.yaw)));
    if (off > 0.35) return; // it turns first
    const before = bird.at;
    bird.at += Math.sign(bird.goal - bird.at) * Math.min(Math.abs(bird.goal - bird.at), WALK_MPS * dt);
    bird.phase += (Math.abs(bird.at - before) / STEP_M) * Math.PI; // the legs take turns, a step each
    bird.stride = toward(bird.stride, STEP_M, 10, dt);
    bird.thrust = headBob((((bird.phase / Math.PI) % 1) + 1) % 1);
    if (bird.at === bird.goal) bird.timeS = bird.lastS;
  }

  function flutter(bird, u) {
    const way = bird.goal - bird.from;
    bird.at = bird.from + way * smooth(u);
    bird.hop = (0.18 + 0.5 * Math.min(Math.abs(way), 0.6)) * Math.sin(Math.PI * u);
    bird.spread = smooth(u / 0.12) * smooth((1 - u) / 0.15);
    bird.flap = bird.spread * (0.45 + 0.75 * Math.sin(Math.PI * 2 * FLAP_HZ * bird.timeS));
    bird.dip = -0.25 * bird.spread; // the body rises nose up
    return -0.3 * bird.spread;
  }

  /** Moves one bird on by dt seconds. */
  function step(bird, dt) {
    bird.timeS += dt;
    bird.yaw = toward(bird.yaw, bird.faceYaw, 10, dt);
    const alert = clockS - bird.scaredS < CALM_S;
    let pitch = 0;
    if (bird.state !== 'walk') bird.stride = toward(bird.stride, 0, 10, dt);
    if (bird.state !== 'flutter') bird.hop = bird.spread = bird.flap = 0;
    if (bird.state === 'stand') {
      look(bird, dt, alert);
      pitch = alert ? -0.15 : 0;
      bird.dip = toward(bird.dip, 0, 8, dt);
      bird.thrust = toward(bird.thrust, 0, 20, dt);
    } else if (bird.state === 'peck') {
      pitch = peck(bird, dt);
      bird.headYaw = toward(bird.headYaw, 0, 8, dt);
    } else if (bird.state === 'walk') {
      walk(bird, dt);
      bird.dip = toward(bird.dip, 0, 8, dt);
      bird.headYaw = toward(bird.headYaw, 0, 8, dt);
    } else {
      pitch = flutter(bird, Math.min(1, bird.timeS / bird.lastS));
      bird.headYaw = toward(bird.headYaw, 0, 10, dt);
    }
    bird.pitch = toward(bird.pitch, pitch, bird.state === 'peck' ? 30 : 10, dt);
    if (bird.timeS < bird.lastS) return;
    if (bird.state === 'flutter') {
      bird.at = bird.goal;
      bird.hop = bird.spread = bird.flap = 0;
      start(bird, 'stand', 2.5 + bird.random() * 3);
    } else choose(bird);
  }

  function write(bird, i) {
    spotOf(bird, feet);
    feet.y += bird.hop;
    turn.setFromAxisAngle(axisY, bird.yaw).multiply(dipTurn.setFromAxisAngle(axisX, bird.dip)); // tipped about its feet
    mesh.setMatrixAt(i, matrix.compose(feet, turn, scale.setScalar(bird.size)));
    feet.y -= bird.hop;
    shadows.setMatrixAt(i, matrix.compose(feet, turn.setFromAxisAngle(axisY, bird.yaw), scale.setScalar(bird.size * Math.max(0.3, 1 - 2.5 * bird.hop))));
    pose.setXYZ(i, bird.pitch, bird.headYaw, bird.thrust);
    limbs.setXYZW(i, bird.spread, bird.flap, bird.phase, bird.stride);
  }

  /** How near a train passes a point, side to side; Infinity when it stands or creeps. */
  function trainGap(train, x, z) {
    if (!train || Math.abs(train.speedMps) < STARTLE_TRAIN_MPS) return Infinity;
    const [ax, , az] = train.frontPosition, [bx, , bz] = train.rearPosition;
    const dx = bx - ax, dz = bz - az;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1)));
    return Math.hypot(x - ax - dx * t, z - az - dz * t);
  }

  function threats(bird, origin, ownTrain, nearby, people) {
    spotOf(bird, world).add(origin);
    if (trainGap(ownTrain, world.x, world.z) < STARTLE_TRAIN_M) return startle(bird, ownTrain.frontPosition[0], ownTrain.frontPosition[2]);
    for (const train of nearby ?? []) {
      if (trainGap(train, world.x, world.z) < STARTLE_TRAIN_M) return startle(bird, train.frontPosition[0], train.frontPosition[2]);
    }
    const person = people?.nearestTo(world, STARTLE_PERSON_M);
    if (person) startle(bird, person.x, person.z);
  }

  return {
    mesh,
    /** Puts the birds of a station on their places. @param {{kind: string, matrix: THREE.Matrix4, walk?: number[]}[]} things */
    fill(things) {
      shown = 0;
      for (const { kind, matrix: placed, walk: strip } of things) {
        if (!PIGEON.test(kind) || shown >= room) continue;
        const bird = birds[shown];
        placed.decompose(bird.home, turn, scale);
        bird.size = scale.x;
        bird.yaw = bird.faceYaw = angles.setFromQuaternion(turn, 'YXZ').y;
        [bird.alongX, bird.alongZ, bird.back, bird.ahead] = strip ?? [Math.sin(bird.yaw), Math.cos(bird.yaw), 0, 0];
        const pecking = kind === 'pigeon_pecking';
        Object.assign(bird, { at: 0, hop: 0, pitch: pecking ? 1.2 : 0, headYaw: 0, thrust: 0, dip: pecking ? 0.42 : 0, spread: 0, flap: 0, stride: 0, count: 3, scaredS: -CALM_S });
        start(bird, pecking ? 'peck' : 'stand', 1 + bird.random() * 3);
        write(bird, shown);
        shown += 1;
      }
      mesh.count = shadows.count = shown;
      mesh.instanceMatrix.needsUpdate = shadows.instanceMatrix.needsUpdate = pose.needsUpdate = limbs.needsUpdate = true;
    },

    /**
     * @param {THREE.Camera} camera
     * @param {THREE.Vector3} origin the dressed station's `at`, where the mesh stands
     * @param {number} dt seconds since the last frame
     * @param {{frontPosition: number[], rearPosition: number[], speedMps: number}} [ownTrain] the player's train
     * @param {object[]} [nearby] the other trains near it (otherTrains.js `nearby`)
     * @param {{nearestTo: (point: THREE.Vector3, reach: number) => THREE.Vector3 | null}} [people]
     */
    update(camera, origin, dt, ownTrain, nearby, people) {
      clockS += dt;
      eye.setFromMatrixPosition(camera.matrixWorld);
      frustum.setFromProjectionMatrix(viewProjection.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
      let moved = false;
      for (let i = 0; i < shown; i++) {
        const bird = birds[i];
        sphere.center.copy(spotOf(bird, world).add(origin));
        if (sphere.center.distanceTo(eye) > ANIMATE_M || !frustum.intersectsSphere(sphere)) continue;
        bird.checkS -= dt;
        if (bird.checkS <= 0) {
          bird.checkS = LOOK_EVERY_S;
          threats(bird, origin, ownTrain, nearby, people);
        }
        step(bird, Math.min(dt, 0.1));
        write(bird, i);
        moved = true;
      }
      if (moved) mesh.instanceMatrix.needsUpdate = shadows.instanceMatrix.needsUpdate = pose.needsUpdate = limbs.needsUpdate = true;
    },

    /** For the checks: what each bird is doing. */
    where: () => birds.slice(0, shown).map(({ state, at, hop, yaw, back, ahead }) => ({ state, at, hop, yaw, back, ahead })),
  };
}
