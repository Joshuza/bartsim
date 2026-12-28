// Rain on the cars' windows (src/carRain.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { createCarRain, isWetPane, placePanes, rainOnPane, roofOver } from '../src/carRain.js';
import { COVER, coverPicture } from '../src/coverMap.js';
import { createDrops } from '../src/glassDrops.js';
import { PLACE } from '../src/placeLight.js';
import { DETAIL } from '../src/qualityLevels.js';

// The drops fall by chance. The same chances on every run keep a count near its limit from failing now and then.
const SEED = 1;
let state = SEED;
Math.random = () => {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32;
};

const OPEN = { x: -50, y: 2, z: 0 };

/** The windows' rain with what it draws with, stood in for by a renderer that only keeps what it is given. */
function windows() {
  const rain = createCarRain(new THREE.Group());
  const drawn = [];
  const renderer = { getRenderTarget: () => null, getClearAlpha: () => 1, getClearColor: (c) => c, setRenderTarget() {}, setClearColor() {}, clear() {}, render: (mesh) => drawn.push(mesh.geometry.instanceCount) };
  return { rain, drawn, frame: (mps, clock, at = OPEN) => { rain.update(mps, clock, at); rain.draw(renderer); return drawn.at(-1); } };
}
function weather(wet, rain) {
  PLACE.weather[1] = wet;
  PLACE.wiper[2] = rain;
}
/** A roof 5 m over a floor at height 0, on the ground from (0, 0) to (10, 10), all of it covered or none. */
function roof(covered) {
  COVER.coverMap.value = coverPicture({ ns: 1, nl: 1, cover: btoa(String.fromCharCode(covered ? 255 : 0)), under: btoa(String.fromCharCode(50)) });
  COVER.coverOrigin.value.set(0, 0);
  COVER.coverAlong.value.set(0.1, 0);
  COVER.coverAcross.value.set(0, 0.1);
  COVER.coverLevel.value.set(0, 0, 0.1, 1);
}

test('the side and door glass of both trains gets rain, and no other glass', () => {
  for (const name of ['fotf_glass_side', 'fotf_glass_door', 'legacy_glass_side', 'legacy_glass_door']) assert.ok(isWetPane({ name }), name);
  for (const name of ['fotf_glass_clear', 'fotf_glass_frit', 'cab_glass', 'fotf_livery', undefined]) assert.ok(!isWetPane({ name }), String(name));
});

test('a pane keeps what already changes its shader, and both of its shaders are given the drops', () => {
  const pane = new THREE.MeshStandardMaterial();
  pane.onBeforeCompile = (shader) => { shader.fragmentShader += '// the mirror'; };
  rainOnPane(pane);
  const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader };
  pane.onBeforeCompile(shader);
  assert.ok(shader.fragmentShader.endsWith('// the mirror'));
  assert.ok(shader.vertexShader.includes('vWetPane = vec4('));
  assert.ok(shader.fragmentShader.includes('texture2D( carDrops') && shader.fragmentShader.includes('varying vec4 vWetPane;'));
  assert.ok(shader.uniforms.carDrops);
});

test('a pane knows its place on the car in metres, whatever units the model stores it in', () => {
  // As the delivered models are: the corners within 1 of the middle, and the size and place on the node. Two panes share one shape.
  const shape = new THREE.PlaneGeometry(2, 2).rotateY(Math.PI / 2);
  const glass = new THREE.MeshStandardMaterial({ name: 'legacy_glass_side' });
  const car = new THREE.Group();
  car.position.set(100, 5, 0); // the car may stand anywhere
  for (const x of [1.5, -1.5]) {
    const pane = new THREE.Mesh(shape, glass);
    pane.position.set(x, 2.4, -8);
    pane.scale.set(0.1, 0.5, 0.7);
    car.add(pane);
  }
  placePanes(car);
  car.children.forEach((pane, side) => {
    const { onCar } = pane.geometry.attributes;
    const along = [0, 1, 2, 3].map((i) => onCar.getX(i) - (side ? -0.31 : 0.31)), up = [0, 1, 2, 3].map((i) => onCar.getY(i));
    const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-4, `${a} should be ${b}`);
    near(Math.min(...along), -8.7);
    near(Math.max(...along), -7.3);
    near(Math.min(...up), 1.9);
    near(Math.max(...up), 2.9);
    near(onCar.getZ(0), 1);
  });
  assert.equal(shape.attributes.onCar, undefined);
});

test('in rain the glass is wet at once, the drops are drawn 23 times a second at most, and a tunnel dries it', () => {
  weather(1, 1);
  const { frame, drawn } = windows();
  assert.ok(frame(15, 0) > 200, 'wet when first seen');
  for (let i = 1; i <= 120; i++) frame(15, i / 120);
  assert.ok(drawn.length <= 23, `${drawn.length} pictures in a second`);
  const wet = drawn.at(-1);
  weather(0, 1);
  let clock = 1;
  for (; clock < 41; clock += 1 / 30) frame(15, clock);
  assert.ok(drawn.at(-1) < wet * 0.2, `${drawn.at(-1)} of ${wet} are left after 40 s`);
});

test("under a station's roof no rain lands: a car standing there dries, one beside it does not", () => {
  weather(1, 1);
  const under = { x: 5, y: 2, z: 5 };
  roof(true);
  try {
    assert.ok(roofOver(under));
    assert.ok(!roofOver({ x: 15, y: 2, z: 5 }) && !roofOver({ x: 5, y: 6, z: 5 }), 'nor beside the roof or over it');
    const [covered, open] = [windows(), windows()];
    let [a, b] = [0, 0];
    for (let clock = 0; clock < 5; clock += 1 / 30) { a = covered.frame(0, clock, under); b = open.frame(0, clock); }
    assert.equal(a, undefined, 'never drawn');
    assert.ok(b > 100);
    roof(false);
    assert.ok(!roofOver(under));
  } finally {
    COVER.coverLevel.value.w = 0;
  }
});

test('on a patch whose ends meet no drop is lost at an end, and it does not fill up with specks', () => {
  const box = { u0: 0, v0: 0, u1: 2.2, v1: 1.15 };
  const back = (u, v, out) => { out[0] = -1; out[1] = 0; };
  const drops = createDrops({ box, has: (u, v) => v > 0 && v < 1.15, airAlong: back, wraps: true, wastesM_S: 0.00004 }, 6000);
  for (let t = 0; t < 60; t += 1 / 30) drops.step(1 / 30, 0.05, 15);
  assert.ok(drops.count > 200 && drops.count < 4000, `${drops.count} drops`);
  let front = 0, runs = 0, goBack = 0;
  for (let i = 0; i < drops.count; i++) {
    assert.ok(drops.u[i] >= 0 && drops.u[i] <= 2.2);
    if (drops.u[i] > 1.1) front++;
    if (drops.speed[i] > 0.01) { runs++; goBack += drops.du[i] < 0 ? 1 : 0; }
  }
  assert.ok(Math.abs(front / drops.count - 0.5) < 0.12, 'as thick at one end as at the other');
  assert.ok(runs > 0 && goBack > runs * 0.8, 'and the air drives them back');
});

test('in dry weather and on Light nothing is drawn at all', () => {
  weather(0, 0);
  const dry = windows();
  for (let clock = 0; clock < 1; clock += 1 / 60) dry.frame(20, clock);
  assert.equal(dry.drawn.length, 0);
  weather(1, 1);
  const light = windows();
  DETAIL.windowRain = false;
  try {
    for (let clock = 0; clock < 1; clock += 1 / 60) light.frame(20, clock);
    assert.equal(light.drawn.length, 0);
  } finally {
    DETAIL.windowRain = true;
  }
  assert.ok(light.frame(20, 1.1) > 100, 'back on, the glass is wet');
});
