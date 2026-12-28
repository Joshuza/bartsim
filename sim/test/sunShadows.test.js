import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { castsInRangeOnly, castsShadow, createFarShadow, createSunShadow, drawFarShadow, drawSunMaps, drawSunShadow, FAR_SHADOW, setSunShadowLevel, shadowsByKind, trainShadows } from '../src/sunShadows.js';

// A renderer that only counts the shadow map draws, and the frames a run of them read a shadow.
function run(caster, daylight, frames = 4, both = false) {
  let draws = 0;
  const drawn = []; // which cascade each time, or null for both
  const renderer = {
    getRenderTarget: () => null,
    setRenderTarget() {},
    render() {
      draws += 1;
      drawn.push(caster.userData.only);
      caster.shadow.map ??= { dispose() {}, scissor: new THREE.Vector4() };
    },
  };
  const camera = new THREE.PerspectiveCamera();
  const read = Array.from({ length: frames }, () => drawSunShadow(renderer, camera, caster, daylight, both)).filter(Boolean).length;
  return { draws, read, drawn };
}

test('the sun shadow is off until a level turns it on, then drawn a cascade a frame in daylight', () => {
  const caster = createSunShadow(new THREE.Scene());
  const none = { draws: 0, read: 0, drawn: [] };
  assert.deepEqual(run(caster, 1), none);
  setSunShadowLevel(caster, 'high');
  assert.deepEqual(run(caster, 1), { draws: 4, read: 4, drawn: [null, 0, 1, 0] }, 'the first frame draws both, then one each');
  assert.deepEqual(run(caster, 0), none, 'nothing in a tunnel');
  caster.userData.stale = true; // drawn from another camera by scene.js prepare
  assert.deepEqual(run(caster, 1, 1).drawn, [null], 'both again');
  setSunShadowLevel(caster, 'balanced');
  assert.ok(caster.shadow.mapSize.x < 2048 && caster.shadow.camera.far < 200);
  setSunShadowLevel(caster, 'performance');
  assert.deepEqual(run(caster, 1), none);
});

test('a frame after the camera jumps draws both cascades, so no shadow of the old place shows', () => {
  const caster = createSunShadow(new THREE.Scene());
  setSunShadowLevel(caster, 'high');
  const drawn = [];
  const renderer = { getRenderTarget: () => null, setRenderTarget() {}, render: () => (drawn.push(caster.userData.only), (caster.shadow.map ??= { dispose() {}, scissor: new THREE.Vector4() })) };
  const camera = new THREE.PerspectiveCamera();
  const at = (x) => (camera.position.setX(x), camera.updateMatrixWorld(), drawSunShadow(renderer, camera, caster, 1));
  [0, 0.5, 1, 40, 40.5].forEach(at);
  assert.deepEqual(drawn, [null, 0, 1, null, 1], 'in turn while it moves a little, both after a 39 m jump');
});

test('outdoor models cast; stations, tunnels and the ground do not', () => {
  const mesh = () => new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial());
  const cast = (kind) => {
    const m = mesh();
    shadowsByKind(m, kind);
    return m.castShadow;
  };
  assert.deepEqual(['above_ground', 'track', 'station', 'tunnel', 'terrain'].map(cast), [true, true, false, false, false]);
});

test('street paint and rail fasteners are too low to cast one', () => {
  const casts = (name) => {
    const m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ name }));
    shadowsByKind(m, 'above_ground');
    return m.castShadow;
  };
  assert.deepEqual(['street_paint_white', 'lm_street_paint', 'lineside_line', 'fastener_open', 'oa_rail_tie', 'oa_facade_house', ''].map(casts), [false, false, false, false, false, true, true]);
});

test("a train's glass lets the sun through", () => {
  const glass = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ transparent: true }));
  const body = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial());
  trainShadows(glass);
  trainShadows(body);
  assert.deepEqual([glass.castShadow, body.castShadow], [false, true]);
});

test('the far map is drawn once, then again only after the camera has gone far enough', () => {
  const caster = createFarShadow(new THREE.Scene());
  let draws = 0;
  const renderer = { getRenderTarget: () => null, setRenderTarget() {}, render: () => ((draws += 1), (caster.shadow.map ??= { dispose() {} })) };
  const camera = new THREE.PerspectiveCamera();
  const at = (x) => (camera.position.setX(x), camera.updateMatrixWorld(), drawFarShadow(renderer, camera, caster));
  assert.deepEqual([at(0), at(FAR_SHADOW.redrawM - 1), at(FAR_SHADOW.redrawM + 1)], [true, false, true]);
  assert.equal(draws, 2);
  assert.ok(caster.position.y > caster.target.position.y, 'the sun is up');
});

test('solid things cast with one depth material for each sort, whatever their picture', () => {
  const copies = (material = {}) => new THREE.InstancedMesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial(material), 2);
  const [plain, other, coloured, leaves] = [copies(), copies(), copies(), copies({ alphaTest: 0.5 })];
  coloured.setColorAt(0, new THREE.Color());
  const single = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial());
  for (const mesh of [plain, other, coloured, leaves, single]) castsShadow(mesh);
  assert.ok([plain, other, coloured, leaves, single].every((mesh) => mesh.castShadow));
  assert.ok(plain.customDepthMaterial && plain.customDepthMaterial === other.customDepthMaterial);
  assert.notEqual(coloured.customDepthMaterial, plain.customDepthMaterial, 'a colour for each copy is another shader');
  assert.equal(leaves.customDepthMaterial, undefined, 'a cut-out needs its picture, so three.js makes it one');
  assert.ok(single.customDepthMaterial && single.customDepthMaterial !== plain.customDepthMaterial);
  const twoSided = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide }));
  castsShadow(twoSided);
  assert.notEqual(twoSided.customDepthMaterial, single.customDepthMaterial, 'both sides is another shader');
  single.customDepthMaterial.map = new THREE.Texture(); // as three.js does with the caster's own picture
  assert.equal(single.customDepthMaterial.map, null, 'a picture would make another shader, in the frame that first draws it');
});

test('drawing one cascade keeps the other, and what is cleared, to its own half of the map', () => {
  const scene = new THREE.Scene();
  const caster = createSunShadow(scene);
  setSunShadowLevel(caster, 'high');
  const { shadow } = caster;
  shadow.map = { dispose() {}, scissor: new THREE.Vector4(), width: 4096, height: 2048 };
  const camera = new THREE.PerspectiveCamera(60, 1.5, 0.1, 2000);
  camera.updateMatrixWorld();
  const matrices = () => [0, 1].map((i) => shadow.getMatrix(i).toArray());
  const seen = {};
  const renderer = {
    getRenderTarget: () => null,
    setRenderTarget() {},
    render(root, view) {
      seen.listed = root.children.includes(scene);
      shadow.updateMatrices(caster, view); // as three.js does before it draws the casters
      Object.assign(seen, { count: shadow.getViewportCount(), camera: shadow.getCamera(0), casting: root.children.includes(scene) });
    },
  };
  drawSunMaps(renderer, camera, caster, 1);
  assert.equal(seen.count, 2);
  const before = matrices();
  camera.position.x = 50;
  camera.updateMatrixWorld();
  drawSunMaps(renderer, camera, caster, 1, 1);
  const after = matrices();
  assert.deepEqual(after[0], before[0]);
  assert.notDeepEqual(after[1], before[1]);
  assert.equal(seen.camera, shadow._cameras[1]);
  assert.deepEqual([seen.count, seen.listed, seen.casting, shadow.map.scissorTest], [1, false, true, true]);
  assert.deepEqual(shadow.map.scissor.toArray(), [2048, 0, 2048, 2048]);
});

test('while the camera rides the train both cascades are drawn every frame', () => {
  const caster = createSunShadow(new THREE.Scene());
  setSunShadowLevel(caster, 'high');
  assert.deepEqual(run(caster, 1, 3, true).drawn, [null, null, null]);
  assert.deepEqual(run(caster, 1, 2).drawn, [0, 1], 'one a frame again outside');
});

test('the near maps leave out tree specks too far off to shade anything in their range, unless the sun is low', async () => {
  const { PLACE } = await import('../src/placeLight.js');
  const kept = PLACE.sunToward.slice();
  const caster = createSunShadow(new THREE.Scene());
  setSunShadowLevel(caster, 'high'); // the near maps reach 120 m
  caster.shadow.map = { dispose() {}, scissor: new THREE.Vector4(), width: 4096, height: 2048 };
  const specks = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
  castsInRangeOnly(specks);
  specks.userData.tallM = 15;
  const box = new THREE.OrthographicCamera(-10, 10, 10, -10, -10, 10);
  const frustum = new THREE.Frustum().setFromProjectionMatrix(box.projectionMatrix);
  let drawn = null;
  const renderer = { getRenderTarget: () => null, setRenderTarget() {}, render() { drawn = specks.intersectsFrustum(frustum); } };
  const camera = new THREE.PerspectiveCamera();
  const drawnAt = (nearestM, sunUpDegrees) => {
    const up = THREE.MathUtils.degToRad(sunUpDegrees);
    PLACE.sunToward.set([0, Math.sin(up), Math.cos(up)]);
    specks.userData.nearestM = nearestM;
    drawSunMaps(renderer, camera, caster, 1);
    return drawn;
  };
  try {
    assert.equal(drawnAt(undefined, 31), true, 'a mesh not looked at yet casts');
    assert.equal(drawnAt(250, 31), false, 'at noon a speck 250 m off shades 25 m round it, far out of the maps');
    assert.equal(drawnAt(140, 31), true, 'at 140 m its shadow reaches in');
    assert.equal(drawnAt(250, 4), true, 'near sunset its shadow is 210 m long');
    assert.equal(drawnAt(400, 4), false);
    assert.equal(drawnAt(400, 0.5), true, 'with the sun on the horizon every shadow may reach');
    specks.userData.nearestM = 250;
    assert.equal(specks.intersectsFrustum(frustum), true, 'the picture itself and the far map draw it as before');
  } finally {
    PLACE.sunToward.set(kept);
  }
});

test('the printed signs in a saloon cast no shadow of their own, the walls do', () => {
  const cast = (name) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ name }));
    trainShadows(mesh);
    return mesh.castShadow;
  };
  assert.equal(cast('fotf_saloon_signs'), false);
  assert.equal(cast('legacy_saloon_signs'), false);
  assert.equal(cast('legacy_saloon_lit_saloon_body'), true);
});
