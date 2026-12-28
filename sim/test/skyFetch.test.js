// A sky is fetched by the page, whose fetch gives up a silent line and asks again (src/steadyFetch.js), and not by the
// worker that paints it, which has a plain one. One that still does not come is asked for again on the way.
import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import * as THREE from 'three';
import { createEnvironment } from '../src/environment.js';
import { loadSkyPhoto } from '../src/skyPhoto.js';

const real = { fetch: globalThis.fetch, Worker: globalThis.Worker, location: globalThis.location, error: console.error };
afterEach(() => {
  console.error = real.error;
  for (const name of ['fetch', 'Worker', 'location']) globalThis[name] = real[name];
});
const flush = async () => { for (let i = 0; i < 20; i++) await new Promise(setImmediate); };

test("the page's own fetch gets a sky, and the worker is handed its bytes", async () => {
  const asked = [];
  let given = null;
  globalThis.location = { href: 'http://localhost/' };
  globalThis.fetch = async (url) => {
    asked.push(url);
    return new Response(new Uint8Array([1, 2, 3]));
  };
  globalThis.Worker = class {
    postMessage(message) {
      given = message;
      this.onmessage({ data: { images: { photo: { data: new Uint16Array(4), width: 1, height: 1 } } } });
    }
    terminate() {}
  };
  const { photo } = await loadSkyPhoto('/sky/a.hdr');
  assert.deepEqual(asked, ['http://localhost/sky/a.hdr']);
  assert.deepEqual([...new Uint8Array(given.file)], [1, 2, 3]);
  assert.equal(photo.image.width, 1);
});

test('a sky that did not load is asked for again the next minute, and the haze stands in for it', async () => {
  let asked = 0;
  console.error = () => {};
  globalThis.location = { href: 'http://localhost/' };
  globalThis.fetch = async () => {
    asked += 1;
    return new Response('', { status: 503 });
  };
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  scene.background = new THREE.Color(0x000000);
  const noon = 15 * 3600;
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, { segments: [{ kind: 'at_grade', s0: 0, s1: 5000 }] }, 'north', null, false, { renderer: {}, startS: noon });
  await environment.ready;
  assert.equal(asked, 1);
  assert.ok(scene.environment, 'a black sky keeps the shaders those of a day with a sky');
  environment.update(1000, 'cab', 1, false, noon);
  assert.ok(scene.background.b > 0.1, 'open air is not black');
  await flush();
  const before = asked;
  environment.update(1000, 'cab', 2, false, noon + 1);
  await flush();
  assert.equal(asked, before, 'not every frame');
  environment.update(1000, 'cab', 61, false, noon + 60);
  await flush();
  assert.equal(asked, before + 1);
});

test('the haze stands in while a sky is still on its way, on a line that has gone silent', () => {
  globalThis.location = { href: 'http://localhost/' };
  globalThis.fetch = () => new Promise(() => {});
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  scene.background = new THREE.Color(0x000000);
  const noon = 15 * 3600;
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, { segments: [{ kind: 'at_grade', s0: 0, s1: 5000 }] }, 'north', null, false, { renderer: {}, startS: noon });
  assert.ok(scene.environment, 'a black sky keeps the shaders those of a day with a sky');
  environment.update(1000, 'cab', 1, false, noon);
  assert.ok(scene.background.b > 0.1, 'open air is not black');
});

test('a photo that comes late takes over from the haze, with its own light', async () => {
  let answer = null;
  const wrong = [];
  console.error = (...said) => wrong.push(said.join(' '));
  globalThis.location = { href: 'http://localhost/' };
  globalThis.fetch = () => new Promise((done) => { answer = () => done(new Response(new Uint8Array([1]))); });
  globalThis.Worker = class {
    postMessage() {
      const image = () => ({ data: new Uint16Array(2048 * 8 * 4), width: 2048, height: 8 });
      this.onmessage({ data: { images: { background: image(), light: image(), grey: image() } } });
    }
    terminate() {}
  };
  const nothing = () => {};
  const renderer = { coordinateSystem: THREE.WebGLCoordinateSystem, xr: {}, properties: { get: () => ({}) }, getRenderTarget: () => null, getActiveCubeFace: () => 0, getActiveMipmapLevel: () => 0, setRenderTarget: nothing, clear: nothing, render: nothing, initTexture: nothing };
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  scene.background = new THREE.Color(0x000000);
  const day = 12 * 3600;
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, { segments: [{ kind: 'at_grade', s0: 0, s1: 5000 }] }, 'north', null, false, { renderer, startS: day });
  const standIn = scene.environment;
  for (let clock = 1; clock < 60; clock++) environment.update(1000, 'cab', clock, false, day + clock);
  assert.ok(scene.background.isColor && scene.background.b > 0.1, 'the haze for a minute');
  answer();
  await environment.ready;
  environment.update(1000, 'cab', 60, false, day + 60);
  assert.deepEqual(wrong, []);
  assert.ok(scene.background.isCubeTexture, 'the photo is the sky');
  assert.ok(scene.backgroundIntensity > 0.1, 'and not dimmed');
  assert.ok(scene.environment !== standIn && scene.environment.image.width === 2048, 'and lights the models');
});
