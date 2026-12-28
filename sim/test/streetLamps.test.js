// The street lamps: the posts stand by day too, so their places are fetched once the train is out in the open,
// and never while it is in a tunnel. Their light and the far lights wait for the lamps to come on (streetLamps.js).
// game.js calls stale() on them when a lost graphics context comes back, loaded or not. Each post takes the model node's
// own matrix, where an optimized copy of the model keeps its scale.
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import * as THREE from 'three';

// what the browser has and scene.js and compressPictures.js read as they load, as in models.test.js
globalThis.Worker ??= class { postMessage() {} addEventListener() {} terminate() {} };
globalThis.window ??= { location: { search: '' } };

// streetLamps.js loads its model through scene.js, which needs a browser. The stand-in's post has its node scaled 2, as an
// optimized copy (street_lamp.web.glb) keeps its points in a box of their own and the way out of it in the node.
globalThis.testLamps = {
  model() {
    const post = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial());
    post.name = 'street_lamp';
    post.scale.setScalar(2);
    return new THREE.Group().add(post);
  },
};
registerHooks({
  resolve: (name, context, next) => (name === './scene.js' && context.parentURL?.endsWith('/streetLamps.js')
    ? { url: `data:text/javascript,${encodeURIComponent('export const loadGltf = async () => testLamps.model();')}`, shortCircuit: true }
    : next(name, context)),
});

test('the lamp posts are fetched once the train is out in the open, by day as well', async () => {
  const { PLACE } = await import('../src/placeLight.js');
  const { createStreetLamps } = await import('../src/streetLamps.js');
  const asked = [];
  const real = { fetch: globalThis.fetch, error: console.error, lampsOn: PLACE.hour[1] };
  globalThis.fetch = async (url) => {
    asked.push(String(url));
    return new Response(null, { status: 404 });
  };
  console.error = () => {}; // the 404 above ends the load; that is not what is checked
  try {
    const lamps = await createStreetLamps(null, null, async () => {});
    assert.doesNotThrow(() => lamps.stale(), 'stale() before the lamps are fetched');
    PLACE.hour[1] = 0; // by day (dayTime.js LOOKS: lamps 0 while the sun is up)
    for (let frame = 0; frame < 3; frame += 1) lamps.update(null, 0); // in a tunnel
    assert.deepEqual(asked, []);
    lamps.update(null, 1); // out in the open
    await new Promise((resolve) => setTimeout(resolve, 10));
    assert.ok(asked.some((url) => url.includes('/sf/lamps.bin')), asked.join(' '));
    assert.ok(!asked.some((url) => url.includes('/sf/far_lights.bin')), 'the far lights wait for the night');
    assert.doesNotThrow(() => lamps.stale(), 'stale() after a load that failed');
  } finally {
    globalThis.fetch = real.fetch;
    console.error = real.error;
    PLACE.hour[1] = real.lampsOn;
  }
});

test('in a tunnel with open air ahead, the lamps are fetched ahead, so their shader is made before the portal', async () => {
  const { createStreetLamps } = await import('../src/streetLamps.js');
  const asked = [];
  const real = { fetch: globalThis.fetch, error: console.error };
  globalThis.fetch = async (url) => {
    asked.push(String(url));
    return new Response(null, { status: 404 });
  };
  console.error = () => {};
  try {
    const lamps = await createStreetLamps(null, null, async () => {});
    lamps.update(null, 0, false); // deep in a tunnel
    assert.deepEqual(asked, []);
    lamps.update(null, 0, true); // still in it, the open air a few kilometres on (tripStart.js opensSoon)
    await new Promise((resolve) => setTimeout(resolve, 10));
    assert.ok(asked.some((url) => url.includes('/sf/lamps.bin')), asked.join(' '));
  } finally {
    globalThis.fetch = real.fetch;
    console.error = real.error;
  }
});

test("each post takes the model node's own scale, where an optimized copy keeps it", async () => {
  const { PLACE } = await import('../src/placeLight.js');
  const { LAMP_ROW } = await import('../src/lampLight.js');
  const { createStreetLamps } = await import('../src/streetLamps.js');
  const real = { fetch: globalThis.fetch, lampsOn: PLACE.hour[1] };
  globalThis.fetch = async () => new Response(new Float32Array(LAMP_ROW).buffer); // lamps.bin: one street lamp, at the eye
  try {
    PLACE.hour[1] = 0; // by day: the posts alone
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera();
    const lamps = await createStreetLamps(null, scene, async () => {});
    let post = null;
    for (let tries = 0; tries < 100 && !post?.instanceMatrix.version; tries += 1) { // the load takes a few turns
      lamps.update(camera, 1);
      post = scene.getObjectByName('street lamps')?.children[0] ?? null;
      await new Promise((resolve) => setTimeout(resolve, 5));
    }
    assert.ok(post?.instanceMatrix.version, 'the posts near the eye were listed');
    const scale = new THREE.Vector3();
    post.getMatrixAt(0, new THREE.Matrix4()).decompose(new THREE.Vector3(), new THREE.Quaternion(), scale);
    assert.deepEqual(scale.toArray().map((v) => Math.round(v * 1000) / 1000), [2, 2, 2]);
  } finally {
    globalThis.fetch = real.fetch;
    PLACE.hour[1] = real.lampsOn;
  }
});

test('the far lights fade into weather that hides the far hills, and a clear night keeps them', async () => {
  const { pointMaterial } = await import('../src/farLights.js');
  const { PLACE } = await import('../src/placeLight.js');
  const material = pointMaterial();
  assert.equal(material.uniforms.hazeRange?.value, PLACE.hazeRange, "the weather's haze, as the open air has it");
  assert.match(material.vertexShader, /weatherSeen = mix\(1\.0 - smoothstep\(hazeRange\.x, hazeRange\.y, away\), 1\.0, step\(9000\.0, hazeRange\.y\)\)/);
  assert.match(material.vertexShader, /vLight = [^;]*\* weatherSeen;/);
});
