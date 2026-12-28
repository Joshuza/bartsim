// saloonGlass.js: from a seat, the car's windows mirror the lit saloon.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { PLACE } from '../src/placeLight.js';
import { createSaloonGlass } from '../src/saloonGlass.js';

const glass = (name) => new THREE.MeshStandardMaterial({ name, transparent: true, roughness: 0.05 });

/** A car 20 m long: its saloon, a side window, a door leaf with its window, and a cab pane, which is left out. */
function model() {
  const car = new THREE.Group();
  const saloon = Object.assign(new THREE.Mesh(new THREE.BoxGeometry(3, 2.4, 18).translate(0, 2.2, -11), new THREE.MeshStandardMaterial()), { name: 'saloon' });
  const side = Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 1), glass('fotf_glass_side')), { name: 'windows_left' });
  side.position.set(1.5, 2.2, -8);
  const leaf = Object.assign(new THREE.Group(), { name: 'door_left_2a' });
  leaf.position.set(1.5, 0, -10);
  const door = Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.8), glass('fotf_glass_door')), { name: 'door_glass_left_2a' });
  door.position.set(0, 2.3, 0.3);
  leaf.add(door);
  const cab = Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 1), glass('fotf_glass_side')), { name: 'cab_side_glass_left' });
  car.add(saloon, side, leaf, cab);
  return { car, leaf, door };
}

/** One frame seen from `at`, as the renderer calls the scene before drawing it. */
function frame(scene, at) {
  const camera = new THREE.PerspectiveCamera();
  camera.position.set(...at);
  camera.updateMatrixWorld();
  scene.updateMatrixWorld();
  scene.onBeforeRender(null, scene, camera);
}

test('from a seat the windows and the door windows mirror the saloon, and the cab panes are left out', () => {
  const scene = new THREE.Scene();
  const { car, leaf, door } = model();
  scene.add(car);
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  const group = scene.getObjectByName('saloon_glass');
  assert.equal(group.children.length, 2, 'the side window and the door window');
  assert.equal(group.children[0].material.side, THREE.BackSide, 'seen from inside');
  const seat = [0, 2.2, -11];

  frame(scene, seat);
  assert.equal(group.visible, false, 'not before the saloon is photographed');
  group.children[0].material.envMap = new THREE.Texture(); // as capture() leaves it

  frame(scene, seat);
  assert.equal(group.visible, true);
  leaf.position.x += 0.6; // the door opens
  frame(scene, seat);
  const onLeaf = group.children.find((pane) => pane.userData.holder === leaf);
  assert.ok(onLeaf.matrixWorld.elements.every((v, i) => Math.abs(v - door.matrixWorld.elements[i]) < 1e-9), 'the door window rides on its leaf');

  frame(scene, [6, 2.2, -11]);
  assert.equal(group.visible, false, 'not from the platform');
  car.visible = false;
  frame(scene, seat);
  assert.equal(group.visible, false, 'nor while the car is hidden, as in the cab view');
});

test('the saloon is photographed as a seat sees it, without the brightening after dark for an eye outside', () => {
  const scene = new THREE.Scene();
  const { car } = model();
  scene.add(car);
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  PLACE.hour[3] = 2.5; // night, seen from the cab or outside (environment.js)
  const seen = [];
  // Enough of a renderer for the photograph: the scene is drawn, then each side is copied into the picture.
  const renderer = { coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, setRenderTarget() {}, clear() {}, render: (drawn) => drawn === scene && seen.push(PLACE.hour[3]) };
  saloonGlass.capture(renderer, car);
  assert.equal(seen.length, 30, 'the six sides from both eyes, once more to make the panes\' shader, and once into the frame\'s kind of buffer and the mirrors\'');
  assert.ok(seen.every((brightening) => brightening === 0));
  assert.equal(PLACE.hour[3], 2.5, 'and given back');
  PLACE.hour[3] = 0;
});

test('every light stays on while a car behind the leading one is drawn alone, so its shaders are not built again', () => {
  const scene = new THREE.Scene();
  const { car } = model();
  // The headlight and the cab lamp hang from the leading car's rig (scene.js), beside the car the seat is in once the train has changed ends.
  const rig = new THREE.Group();
  const lead = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial());
  rig.add(new THREE.SpotLight(), new THREE.PointLight(), lead);
  scene.add(new THREE.HemisphereLight(), rig, car);
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  const lights = new Set();
  let leadShown = false;
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
    render(drawn) {
      if (drawn !== scene) return;
      let on = 0;
      scene.traverseVisible((o) => { if (o.isLight) on++; });
      lights.add(on);
      leadShown ||= rig.visible && lead.visible;
    },
  };
  saloonGlass.capture(renderer, car);
  assert.deepEqual([...lights], [3]);
  assert.equal(leadShown, false, 'the other cars are still left out');
  assert.ok(rig.visible && lead.visible, 'and shown again after');
});

test('the whole car is drawn once into each kind of buffer a seat needs behind the loading screen, or the first seat waits for the graphics card', async () => {
  const { DETAIL, LEVELS } = await import('../src/qualityLevels.js');
  const before = DETAIL.mirrorScale;
  const kindsAt = (scale) => {
    DETAIL.mirrorScale = scale;
    const scene = new THREE.Scene();
    const { car } = model();
    const shell = Object.assign(new THREE.Group(), { name: 'exterior_shell', visible: false }); // car.js hides it in the cab view, which is on while loading
    car.add(shell);
    scene.add(car);
    const saloonGlass = createSaloonGlass(scene, car);
    saloonGlass.addCar(car);
    let target = null;
    const kinds = new Set();
    const reach = [];
    const renderer = { coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, setRenderTarget(t) { target = t; }, clear() {}, render: (drawn, eye) => {
      if (drawn !== scene) return;
      reach.push(eye.far);
      kinds.add(`${target.texture.type} ${target.samples}${target.depthTexture ? ' as the frame' : ''} ${shell.visible ? 'whole car' : 'saloon only'}`);
    } };
    saloonGlass.capture(renderer, car, 2);
    assert.equal(shell.visible, false, 'hidden again');
    assert.ok(reach.at(-1) > reach[0] + 15, 'the lamps on its nose stand past the end of the saloon');
    return [...kinds].sort();
  };
  try {
    const [half, whole] = [THREE.HalfFloatType, 'whole car'];
    assert.deepEqual(kindsAt(LEVELS.high.mirrorScale), [`${half} 0 ${whole}`, `${half} 2 as the frame ${whole}`, `${half} 4 ${whole}`]);
    assert.deepEqual(kindsAt(0), [`${half} 2 as the frame ${whole}`, `${half} 4 ${whole}`], 'no mirrors, none of theirs');
  } finally {
    DETAIL.mirrorScale = before;
  }
});

test('what a window mirrors is looked up where the ray ends in the saloon, not endlessly far away', () => {
  const scene = new THREE.Scene();
  const { car } = model();
  scene.add(car);
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  const { material } = scene.getObjectByName('saloon_glass').children[0];
  const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader };
  material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /- roomEye \) \* mat3\( roomFromView \)/);
  assert.deepEqual(shader.uniforms.roomMin.value.toArray().map((v) => +v.toFixed(3)), [-1.5, 1, -20]);

  material.envMap = new THREE.Texture();
  car.position.set(5000, 12, -9000); // far along the line
  car.rotation.y = 1;
  scene.updateMatrixWorld();
  const seat = new THREE.Vector3(0.9, 2.2, -11);
  frame(scene, car.localToWorld(seat.clone()).toArray());
  const eye = new THREE.Vector3().applyMatrix4(shader.uniforms.roomFromView.value); // the camera, in the car's frame
  assert.ok(eye.distanceTo(seat) < 1e-6, `${eye.toArray()}`);
});

test('the panes mirror the car the seat is in as it is now, photographed again a side at a time, not the picture taken at load', async () => {
  (await import('../src/qualityLevels.js')).DETAIL.mirrorScale = 0; // Performance, where the walls keep the picture
  const scene = new THREE.Scene();
  const lead = model().car;
  const last = model().car;
  last.position.set(0, 0, -40); // the D car at the other end of the train
  last.rotation.y = Math.PI;
  scene.add(lead, last);
  scene.updateMatrixWorld();
  const saloonGlass = createSaloonGlass(scene, lead);
  saloonGlass.addCar(lead);
  saloonGlass.addCar(last);
  const eyes = [];
  const seen = [];
  const at = new THREE.Vector3();
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
    render: (drawn, face) => drawn === scene && eyes.push(face.getWorldPosition(at).clone()) && seen.push(PLACE.hour[3]),
  };
  const due = [];
  globalThis.requestAnimationFrame = (step) => due.push(step);
  try {
    saloonGlass.capture(renderer, lead); // behind the loading screen
    eyes.length = 0;
    const seat = last.localToWorld(new THREE.Vector3(0.9, 2.2, -11)).toArray();
    PLACE.hour[3] = 2.5;
    for (let i = 0; i < 18; i++) {
      const camera = new THREE.PerspectiveCamera();
      camera.position.set(...seat);
      camera.updateMatrixWorld();
      scene.updateMatrixWorld();
      scene.onBeforeRender(renderer, scene, camera);
      assert.ok(due.length <= 1);
      due.shift()?.();
    }
    assert.equal(eyes.length, 6, 'all six sides of the picture in use, one every third frame');
    const toLast = last.matrixWorld.clone().invert();
    assert.ok(eyes.every((eye) => Math.abs(eye.applyMatrix4(toLast).x) < 1.5), 'from inside the car the seat is in');
    assert.ok(seen.every((brightening) => brightening === 0), 'as a seat sees it');
    assert.equal(PLACE.hour[3], 2.5);
  } finally {
    delete globalThis.requestAnimationFrame;
    PLACE.hour[3] = 0;
  }
});

test('on a curve every side is taken turned with the car, so the six sides agree and the picture does not jump as each is retaken', async () => {
  (await import('../src/qualityLevels.js')).DETAIL.mirrorScale = 0; // Performance, where the walls keep the picture
  const scene = new THREE.Scene();
  const { car } = model();
  car.rotation.y = 0.3;
  scene.add(car);
  scene.updateMatrixWorld();
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  const inCar = []; // [side, the way the side looks, in the car as it stood at that moment]
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
    render: (drawn, face) => drawn === scene && face.parent?.type === 'CubeCamera' && inCar.push([face.parent.children.indexOf(face), face.getWorldDirection(new THREE.Vector3()).applyQuaternion(car.quaternion.clone().invert())]),
  };
  const due = [];
  globalThis.requestAnimationFrame = (step) => due.push(step);
  try {
    saloonGlass.capture(renderer, car);
    const atLoad = new Map(inCar.slice(0, 6));
    inCar.length = 0;
    for (let i = 0; i < 36; i++) {
      car.rotation.y += 0.01; // round a curve
      const camera = new THREE.PerspectiveCamera();
      scene.updateMatrixWorld();
      camera.position.copy(car.localToWorld(new THREE.Vector3(0.9, 2.2, -11)));
      camera.updateMatrixWorld();
      scene.onBeforeRender(renderer, scene, camera);
      due.shift()?.();
    }
    assert.equal(inCar.length, 12);
    for (const [side, way] of inCar) assert.ok(way.distanceTo(atLoad.get(side)) < 1e-6, `side ${side}: ${way.toArray()} against ${atLoad.get(side).toArray()}`);
  } finally {
    delete globalThis.requestAnimationFrame;
  }
});

/** A car whose side windows stand in its walls, x = -1.5 and 1.5, facing out, with an end door at its rear. */
function walledModel() {
  const { car } = model();
  for (const pane of [...car.children]) if (/^windows_|^door_|^cab_/.test(pane.name)) car.remove(pane);
  const pane = (name, x, z, turn, material = 'fotf_glass_side') => {
    const mesh = Object.assign(new THREE.Mesh(new THREE.PlaneGeometry(1, 0.8), glass(material)), { name });
    mesh.position.set(x, 2.3, z);
    mesh.rotation.y = turn;
    car.add(mesh);
    return mesh;
  };
  pane('windows_left', -1.5, -8, -Math.PI / 2);
  pane('windows_right', 1.5, -12, Math.PI / 2);
  pane('end_door_rear', 0, -20, Math.PI, 'fotf_glass_door');
  return car;
}

test('each side\'s windows mirror the saloon drawn again every frame from the seat\'s own place, its riders as they are now', async () => {
  const { DETAIL, LEVELS } = await import('../src/qualityLevels.js');
  DETAIL.mirrorScale = LEVELS.high.mirrorScale;
  const scene = new THREE.Scene();
  const car = walledModel();
  scene.add(car);
  scene.updateMatrixWorld();
  const saloonGlass = createSaloonGlass(scene, car); // the model at its own origin
  saloonGlass.addCar(car);
  car.position.set(4000, 10, -7000); // then out on the line
  car.rotation.y = 0.4;
  scene.updateMatrixWorld();
  const views = [];
  const drawnInto = new Set();
  const givenBack = new Set();
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, shadowMap: { autoUpdate: true }, getRenderTarget: () => null, setRenderTarget(target) { if (target && !drawnInto.has(target)) { drawnInto.add(target); target.addEventListener('dispose', () => givenBack.add(target)); } }, clear() {},
    getDrawingBufferSize: (size) => size.set(2000, 1000),
    render(drawn, view) {
      if (drawn !== scene || view.parent?.type === 'CubeCamera') return;
      views.push({ at: view.getWorldPosition(new THREE.Vector3()), shadows: this.shadowMap.autoUpdate, panes: scene.getObjectByName('saloon_glass').visible, mirror: view.userData.mirror?.clone?.() });
    },
  };
  saloonGlass.capture(renderer, car);
  const panes = scene.getObjectByName('saloon_glass').children;
  const sides = panes.filter((p) => p.material.defines?.SALOON_MIRROR !== undefined);
  assert.equal(sides.length, 2, 'the side windows; the end door keeps the picture');

  const seat = new THREE.Vector3(0.6, 2.2, -11);
  const camera = new THREE.PerspectiveCamera(70, 2, 0.05, 1000);
  camera.position.copy(car.localToWorld(seat.clone()));
  camera.lookAt(car.localToWorld(new THREE.Vector3(-1.5, 2.2, -9)));
  camera.updateMatrixWorld();
  saloonGlass.mirror(renderer, camera);
  scene.onBeforeRender(renderer, scene, camera); // the frame itself
  assert.equal(views.length, 1, 'only the side in view is drawn');
  const inCar = car.worldToLocal(views[0].at.clone());
  assert.ok(inCar.distanceTo(new THREE.Vector3(-3.6, 2.2, -11)) < 1e-6, `the seat mirrored in the left wall: ${inCar.toArray()}`);
  assert.equal(views[0].shadows, false, 'without drawing the sun\'s shadows again');
  assert.equal(views[0].panes, false, 'nor the panes themselves');
  assert.ok(views[0].mirror?.distanceTo(camera.position) < 1e-6, 'the riders are measured from the seat as it is this frame (carBatch.js seenFrom)');
  assert.equal(renderer.shadowMap.autoUpdate, true, 'given back');

  // A point on the left pane is looked up where the mirror's camera saw it.
  const left = sides.find((p) => p.name === 'windows_left' || p.userData.holder.getObjectByName?.('windows_left'));
  const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader };
  left.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /texture2D\( mirrorMap/);
  assert.equal(shader.uniforms.mirrorOn.value, 1);
  const leftMirror = shader.uniforms.mirrorMap.value;
  const onPane = car.localToWorld(new THREE.Vector3(-1.5, 2.4, -8.2));
  const uv = onPane.clone().applyMatrix4(camera.matrixWorldInverse).applyMatrix4(shader.uniforms.mirrorFromView.value);
  assert.ok(uv.x > 0 && uv.x < 1 && uv.y > 0 && uv.y < 1, `${uv.toArray()}`);

  const right = sides.find((p) => p !== left);
  const rightShader = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader };
  right.material.onBeforeCompile(rightShader);
  assert.equal(rightShader.uniforms.mirrorOn.value, 0, 'the right side is behind the camera');

  views.length = 0;
  camera.position.copy(car.localToWorld(new THREE.Vector3(6, 2.2, -11))); // from the platform
  camera.updateMatrixWorld();
  saloonGlass.mirror(renderer, camera);
  assert.equal(views.length, 0, 'nothing from outside the car');

  DETAIL.mirrorScale = 0; // Performance: the picture taken a side at a time instead
  camera.position.copy(car.localToWorld(seat.clone()));
  camera.updateMatrixWorld();
  saloonGlass.mirror(renderer, camera);
  assert.equal(views.length, 0);
  assert.equal(shader.uniforms.mirrorOn.value, 0);
  const mirrorTargets = [...drawnInto].filter((t) => t.texture === leftMirror);
  assert.ok(mirrorTargets.length > 0, 'the mirror was drawn into a target of its own');
  assert.ok(mirrorTargets.every((t) => givenBack.has(t)), 'and that memory is given back while the mirrors are off');
  DETAIL.mirrorScale = LEVELS.high.mirrorScale;
});

test('a wall\'s mirror draws what is inside the car and cuts away what is outside it, with the game\'s reversed depth too', async () => {
  const { DETAIL, LEVELS } = await import('../src/qualityLevels.js');
  DETAIL.mirrorScale = LEVELS.high.mirrorScale;
  for (const reversed of [false, true]) {
    const scene = new THREE.Scene();
    const car = walledModel();
    scene.add(car);
    scene.updateMatrixWorld();
    const saloonGlass = createSaloonGlass(scene, car);
    saloonGlass.addCar(car);
    let drawnBy = null;
    const renderer = {
      coordinateSystem: THREE.WebGLCoordinateSystem, shadowMap: { autoUpdate: true }, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
      getDrawingBufferSize: (size) => size.set(2000, 1000),
      render(drawn, view) {
        if (view.userData.mirror) drawnBy = { reversed: view.reversedDepth, projection: view.projectionMatrix.clone(), fromWorld: view.matrixWorldInverse.clone() };
      },
    };
    saloonGlass.capture(renderer, car);
    const camera = new THREE.PerspectiveCamera(70, 2, 0.05, 1000);
    camera._reversedDepth = reversed; // as the renderer sets it (scene.js reversedDepthBuffer)
    camera.updateProjectionMatrix();
    camera.position.set(0.6, 2.2, -11);
    camera.lookAt(-1.5, 2.2, -9);
    camera.updateMatrixWorld();
    saloonGlass.mirror(renderer, camera);
    assert.equal(drawnBy.reversed, reversed, 'drawn as the frame is, so three.js leaves its projection be');
    const depth = (x, y, z) => {
      const clip = new THREE.Vector4(x, y, z, 1).applyMatrix4(drawnBy.fromWorld).applyMatrix4(drawnBy.projection);
      const d = clip.z / clip.w;
      return reversed ? d : (d + 1) / 2; // 0 to 1 from near to far, or from far to near when reversed
    };
    const inside = (d) => d >= 0 && d <= 1;
    assert.ok(inside(depth(-0.5, 2.0, -9)), `a rider by the aisle is drawn (${reversed})`);
    assert.ok(inside(depth(1.2, 2.0, -7)), `and the far wall (${reversed})`);
    assert.ok(!inside(depth(-1.52, 2.3, -8.6)), `the near wall's own pane and skin are cut away (${reversed})`);
    // The frit round the panes stands 4 to 5 cm in, the tops of the seat backs by the window 6.5 cm (assets/train/
    // fotf_d_car.glb): the seat backs show in the glass, the frit does not.
    assert.ok(!inside(depth(-1.45, 2.3, -8.6)), `the frit 5 cm in is cut away (${reversed})`);
    assert.ok(inside(depth(-1.435, 2.1, -9)), `a seat back's top 6.5 cm in is drawn (${reversed})`);
  }
});

test('with the car moved on since the last frame, the mirror, its wall and the seats are in the car as it is now, to the millimetre', async () => {
  const { DETAIL, LEVELS } = await import('../src/qualityLevels.js');
  DETAIL.mirrorScale = LEVELS.high.mirrorScale;
  const scene = new THREE.Scene();
  const car = walledModel();
  const seatBack = Object.assign(new THREE.Object3D(), { name: 'seat_back' }); // stands for the seats and riders drawn with the car
  seatBack.position.set(-0.8, 1.6, -9.5);
  car.add(seatBack);
  scene.add(car);
  scene.updateMatrixWorld();
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  car.position.set(4000, 10, -7000);
  car.rotation.y = 0.4;
  scene.updateMatrixWorld();
  let drawn = null;
  const renderer = {
    coordinateSystem: THREE.WebGLCoordinateSystem, shadowMap: { autoUpdate: true }, getRenderTarget: () => null, setRenderTarget() {}, clear() {},
    getDrawingBufferSize: (size) => size.set(2000, 1000),
    render(what, view) {
      if (!view.userData.mirror) return;
      drawn = { mirror: new THREE.Vector3().setFromMatrixPosition(view.matrixWorld) };
      what.updateMatrixWorld(); // as three.js does before it draws
      drawn.seatBack = new THREE.Vector3().setFromMatrixPosition(seatBack.matrixWorld);
    },
  };
  saloonGlass.capture(renderer, car);
  // The next frame: the car has run on 0.6 m round a curve, 80 mph for a sixtieth of a second, and nothing has drawn
  // it there yet. Along a straight the wall's plane would stay where it was, so the curve's turn is what shows a stale car.
  car.position.add(new THREE.Vector3(0, 0, -0.6).applyEuler(car.rotation));
  car.rotation.y += 0.02;
  const now = new THREE.Matrix4().compose(car.position, car.quaternion, car.scale);
  const camera = new THREE.PerspectiveCamera(70, 2, 0.05, 1000);
  camera.position.set(0.6, 2.2, -11).applyMatrix4(now); // the seat, as the passenger view puts the eye in it
  camera.lookAt(new THREE.Vector3(-1.5, 2.2, -9).applyMatrix4(now));
  camera.updateMatrixWorld();
  saloonGlass.mirror(renderer, camera);
  const toCar = now.clone().invert();
  const mirrorInCar = drawn.mirror.clone().applyMatrix4(toCar);
  assert.ok(mirrorInCar.distanceTo(new THREE.Vector3(-3.6, 2.2, -11)) < 1e-3, `the seat mirrored in the left wall as it is now: ${mirrorInCar.toArray()}`);
  assert.ok(drawn.seatBack.clone().applyMatrix4(toCar).distanceTo(seatBack.position) < 1e-3, 'what is drawn with the car stands where the car is now');
});

test('the panes seen from a seat leave the mark of the floor behind them (placeLight.js KEEPS_ALPHA)', () => {
  const scene = new THREE.Scene();
  const { car } = model();
  scene.add(car);
  createSaloonGlass(scene, car).addCar(car);
  for (const { material } of scene.getObjectByName('saloon_glass').children) {
    assert.deepEqual([material.blending, material.blendSrc, material.blendDst, material.blendSrcAlpha, material.blendDstAlpha], [THREE.CustomBlending, THREE.SrcAlphaFactor, THREE.OneMinusSrcAlphaFactor, THREE.ZeroFactor, THREE.OneFactor]);
  }
});

test('taken again with the camera far outside, where the saloon is not drawn (doors.js), the pictures still show it', () => {
  const scene = new THREE.Scene();
  const { car } = model();
  scene.add(car);
  const saloonGlass = createSaloonGlass(scene, car);
  saloonGlass.addCar(car);
  const saloon = car.getObjectByName('saloon');
  saloon.visible = false;
  const seen = [];
  const renderer = new Proxy({ coordinateSystem: THREE.WebGLCoordinateSystem, xr: { enabled: false }, getRenderTarget: () => null, getActiveCubeFace: () => 0, getActiveMipmapLevel: () => 0, getClearColor: (c) => c, getClearAlpha: () => 1 }, {
    get: (o, name) => (name === 'render' ? (drawn) => drawn === scene && seen.push(saloon.visible) : name in o ? o[name] : () => undefined),
    set: () => true,
  });
  saloonGlass.capture(renderer, car);
  const windows = seen.length;
  saloonGlass.steelLight(renderer, car);
  assert.equal(seen.length, windows + 6);
  assert.ok(seen.every(Boolean), 'the saloon is in every side of the windows\' and the poles\' pictures');
  assert.equal(saloon.visible, false, 'and it is hidden again after');
});
