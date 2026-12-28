// Renderer, lights, fog and glTF loading. This file loads and places assets.
// With ?pack=1, on a GPU that reads ASTC or BC7, the big pictures of each station and tunnel model are packed after loading (compressPictures.js).
// It never builds geometry (see "How the 3D is made" in the repo README).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { LOOK } from './config.js';
import { assetUrl } from './assetUrl.js';
import { closePictures, decodeColourInShader, halvePictures, pictureUri, picturesFromBytes, shareTextures, UPLOAD_BYTES, uploadSteps } from './textures.js';
import { DETAIL } from './qualityLevels.js';
import { compressPictures, packPicturesFor } from './compressPictures.js';
import { frameBuffer } from './frameBuffer.js';
import { warmShadowMaps } from './sunShadows.js';
import { isPane, lightAs } from './placeLight.js';
import { frameRoom, spend, spendNewShader } from './nextFrame.js';
import { unlessStalled } from './steadyFetch.js';

// Every three.js loader (glTF, the grade's table, the sky) finds its files
// through assetUrl, so they load from the folder the site is built for (assetUrl.js).
THREE.DefaultLoadingManager.setURLModifier(assetUrl);
// The optimized copies' geometry is decoded in two workers: on the page's own thread a
// tunnel file's decode was one frame of 95 to 175 ms (Chrome's long animation frame
// timings). Where the browser refuses workers made in the page, it goes on there: the decoder does not hear of
// a refusal, and the whole game stopped. So one answers first, long before the first model is in.
export function startDecoderWorkers() {
  try {
    const url = URL.createObjectURL(new Blob(['postMessage(0)'], { type: 'text/javascript' }));
    const probe = new Worker(url);
    const over = () => {
      probe.terminate();
      URL.revokeObjectURL(url);
    };
    probe.onmessage = () => {
      over();
      MeshoptDecoder.useWorkers(2);
    };
    probe.onerror = over;
  } catch (error) {
    console.warn('No workers here, so models are decoded on the page itself', error);
  }
}
startDecoderWorkers();
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).register(picturesFromBytes);

// The optimized copies of the models (name.web.glb), listed in assets/optimized.json
// by sim/scripts/optimize-models.mjs. ?web=0 loads the plain files, for comparing.
const OPTIMIZED_INDEX_URL = '/optimized.json';
const useOptimized = new URLSearchParams(window.location.search).get('web') !== '0';
let optimizedIndex = null; // fetched once, on the first model load
let sharedImageListener = null;

/**
 * Hear about each shared image a model will fetch, with its size from the index, as soon as
 * the model is asked for (the loading bar, ui/loading.js followImages).
 * @param {(name: string, bytes: number) => void} listener
 */
export function onSharedImages(listener) {
  sharedImageListener = listener;
}

/** What makes a mesh need readying of its own, or null for one that always does: skinned and batched meshes each have data of their own. */
export const readyKey = (mesh) =>
  mesh.isSkinnedMesh || mesh.isBatchedMesh ? null : [mesh.geometry.uuid, ...[mesh.material].flat().map((m) => m.uuid), mesh.castShadow, mesh.receiveShadow, mesh.isInstancedMesh, Boolean(mesh.instanceColor)].join();

/**
 * The meshes without those that share geometry, material and shadows with one before them: a copy of a car has
 * nothing left to ready once the first is drawn (seats drawn as instances, only the few kilobytes of their
 * places). Skinned and batched meshes each have data of their own.
 * @param {THREE.Mesh[]} meshes
 * @param {Set<string>} [readied] the readyKey of each mesh drawn before; read only: a mesh counts once it is drawn
 */
export function oneOfEach(meshes, readied = new Set()) {
  const listed = new Set();
  return meshes.filter((mesh) => {
    const key = readyKey(mesh);
    if (key === null) return true;
    return !readied.has(key) && !listed.has(key) && listed.add(key);
  });
}

/**
 * One mesh for each shader nothing was drawn with yet. A shader made again after its mesh was readied, as when a light joins
 * the scene, was drawn with first where the mesh came into view: street lamps and far cars, out of a tunnel.
 * @param {THREE.Mesh[]} meshes
 * @param {(mesh: THREE.Mesh) => object[]} shadersOf the shaders a mesh is drawn with now
 * @param {{has: (shader: object) => boolean}} drawn
 */
export function withNewShaders(meshes, shadersOf, drawn) {
  const listed = new Set();
  return meshes.filter((mesh) => {
    const fresh = shadersOf(mesh).filter((shader) => !drawn.has(shader) && !listed.has(shader));
    for (const shader of fresh) listed.add(shader);
    return fresh.length > 0;
  });
}

/**
 * What prepare() has to do for a model or the whole scene: its pictures, by Source, and its meshes. Left out is what was
 * prepared before, and any model whose own prepare() is under way: that one closes the model's pictures when it is done
 * (models.js), so whoever else held them on a list would send them closed.
 * @param {THREE.Object3D} root
 * @returns {{images: Map<THREE.Source, THREE.Texture>, meshes: THREE.Mesh[]}}
 */
export function toPrepare(root) {
  const images = new Map(); // GLTFLoader clones a texture per material that reads it through a second UV set
  const meshes = [];
  const collect = (o) => {
    if (o.userData.prepared || (o !== root && o.userData.preparing)) return;
    if (o.isMesh) {
      meshes.push(o);
      for (const material of [o.material].flat())
        for (const value of Object.values(material)) if (value?.isTexture && !images.has(value.source)) images.set(value.source, value);
    }
    for (const child of o.children) collect(child);
  };
  collect(root);
  return { images, meshes };
}

/**
 * The scene's lights. A model made ready by its own prepare() holds none, nor does a mesh or a person's bones: walking all of
 * the 20,000 objects took 1 to 3 ms, once for each shader a station readies.
 * @param {THREE.Object3D} scene
 * @returns {THREE.Light[]}
 */
export function lightsOf(scene) {
  const lights = [];
  const look = (o) => {
    if (o.isLight) lights.push(o);
    for (const child of o.children) if (!child.isMesh && !child.isBone && !child.userData.prepared && !child.userData.preparing) look(child);
  };
  look(scene);
  return lights;
}

/**
 * Take meshes off every layer a camera or a shadow map sees. Hiding them would not do: models.js and carBatch.js say
 * in each frame what shows. A station's platform and the cab of a passing train, drawn while their shaders were still
 * being built, held a new player's frame for half a second.
 * @param {THREE.Mesh[]} meshes
 * @returns {() => void} puts them back
 */
export function outOfSight(meshes) {
  const masks = meshes.map(({ layers }) => layers.mask);
  for (const { layers } of meshes) layers.mask = 0;
  return () => meshes.forEach(({ layers }, i) => (layers.mask = masks[i]));
}

/**
 * Call draw() with a mesh in sight wherever it is, then put it back as it was. The mesh and its parents may be
 * hidden while far from the train (models.js), and a batch of cars with none in view hides itself and draws no
 * copies as each frame starts (carBatch.js, riders.js), so the scene's own start of a frame waits too.
 */
export function drawShown(scene, mesh, draw) {
  const hidden = [];
  for (let o = mesh; o; o = o.parent) if (!o.visible) hidden.push(o);
  const { frustumCulled, count } = mesh;
  const { onBeforeRender } = scene;
  const noCopies = mesh.isInstancedMesh && count === 0 && mesh.instanceMatrix.count > 0;
  for (const o of hidden) o.visible = true;
  mesh.frustumCulled = false;
  if (noCopies) mesh.count = 1;
  scene.onBeforeRender = () => {};
  try {
    draw();
  } finally {
    scene.onBeforeRender = onBeforeRender;
    if (noCopies) mesh.count = 0;
    mesh.frustumCulled = frustumCulled;
    for (const o of hidden) o.visible = false;
  }
}

/**
 * The steps that put the points of big meshes on the GPU, one of a mesh's lists (places, normals, colours) at a time.
 * three.js sends all of a mesh's lists as it first draws it. The 16 MB of the houses past Glen Park, which are one
 * mesh, held a frame for 150 to 310 ms at Daly City.
 * @param {THREE.WebGLRenderer} renderer drawing into a target that may be cleared
 * @param {THREE.Mesh[]} meshes
 * @param {THREE.Camera} camera
 * @returns {(() => void)[]}
 */
export function bufferSteps(renderer, meshes, camera) {
  const bytesOf = (attribute) => (attribute.data ?? attribute).array.byteLength; // several lists may lie in one buffer
  // Its material is never drawn, but three.js sends a mesh's lists before it looks at that.
  const sender = new THREE.Mesh(undefined, new THREE.MeshBasicMaterial({ visible: false }));
  sender.frustumCulled = false;
  sender.boundingSphere = new THREE.Sphere(); // else three.js works one out from places that may not be there
  sender.layers.mask = camera.layers.mask;
  const stage = new THREE.Scene().add(sender);
  return [...new Set(meshes.map(({ geometry }) => geometry))].flatMap((geometry) => {
    const { attributes } = geometry;
    const lists = Object.entries(attributes);
    if (lists.reduce((sum, [, attribute]) => sum + bytesOf(attribute), 0) <= UPLOAD_BYTES) return [];
    return lists.map(([name, attribute]) => () => {
      sender.geometry = geometry; // the mesh's own, so that letting it go frees what was sent
      geometry.attributes = { [name]: attribute };
      try {
        renderer.render(stage, camera);
      } finally {
        geometry.attributes = attributes;
      }
    });
  });
}

// prepare() works on a model for at most this long in a frame while driving (a frame at
// 60 Hz is 16.7 ms, of which the sim's own drawing takes 3 to 7 ms), and for this long
// behind the loading screen, whose bar must move every frame: at 40 ms it stood still for 50 to 130 ms at a time.
const PREPARE_MS_DRIVING = 6;
const PREPARE_MS_LOADING = 10;

/**
 * Whether a material is cut out (leaves, ivy), kept on it until its version changes, as it does when alphaTest is turned on or
 * off. Reading alphaTest itself makes a new number each time, and the sort below asks for thousands: 60 KB of garbage a frame.
 */
function isCutOut(material) {
  if (material.cutOut === undefined || material.cutOutAt !== material.version) {
    material.cutOut = material.alphaTest > 0;
    material.cutOutAt = material.version;
  }
  return material.cutOut;
}

/**
 * The order solid things are drawn in: three.js's own, except that cut-out ones (leaves, ivy) come after the rest,
 * nearest first. The graphics card skips the colouring of what something solid already covers, but a leaf card
 * covers nothing until its picture has been read, so leaves drawn first were coloured in full, layer on layer, and
 * then hidden by the houses and the cab in front of them.
 */
export function leavesLast(a, b) {
  const cut = isCutOut(a.material);
  return (
    a.groupOrder - b.groupOrder ||
    a.renderOrder - b.renderOrder ||
    cut - isCutOut(b.material) ||
    (cut ? a.z - b.z : a.material.id - b.material.id || a.materialVariant - b.materialVariant || a.z - b.z) ||
    a.id - b.id
  );
}

/**
 * @param {HTMLCanvasElement} canvas
 * @param {THREE.PerspectiveCamera} camera
 * @param {THREE.Object3D} rig follows the front of the train (see cameras.js)
 */
export function createScene(canvas, camera, rig) {
  // Only the last pass (grade.js) ever draws on the canvas, one flat picture over the whole of it, so it has no
  // edges to smooth and nothing to sort by depth. With antialiasing on, the canvas held four samples for
  // each of a retina screen's six million pixels, about 190 MB, and averaged them every frame.
  // Reversed depth, with the frame's depth as floats (grade.js): counted the usual way in 24 bits, depth came in
  // steps of 15 cm at 500 m and 60 cm at 1 km, so kerbs, markings and walls flickered in each other.
  // A browser without EXT_clip_control carries on the usual way.
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, depth: false, reversedDepthBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  // three.js reads each shader's log the first time it draws, which waits on the GPU: up to 90 ms
  // in one frame. Only worth it where someone reads the console: the browser checks, not a person playing
  // on the development server, who had a quarter of their late frames from it.
  renderer.debug.checkShaderErrors = Boolean(import.meta.env?.DEV && navigator.webdriver);
  // Neutral keeps the hue of the baked light (warm station lamps stay warm), where
  // ACES and AgX wash bright warm surfaces toward white.
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = LOOK.exposure;
  // For the sun's shadow maps (sunShadows.js). No light the view sees casts a shadow, so no
  // material's shader reads them.
  renderer.shadowMap.enabled = true;
  packPicturesFor(renderer); // with ?pack=1 the stations' baked light goes to the GPU packed, where it can (compressPictures.js)

  renderer.setOpaqueSort(leavesLast);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(LOOK.background);
  scene.fog = new THREE.Fog(LOOK.background, LOOK.fogNearM, LOOK.fogFarM);

  // The tunnel and station models carry their lighting baked in, so the only
  // real-time lights are a faint fill, the train's headlight and a dim cab lamp.
  const ambient = new THREE.HemisphereLight(0xdfe4f0, 0x2a2a2a, LOOK.ambient);
  scene.add(ambient);

  // Headlight: on the nose of the lead car, aimed at the rails ahead.
  // Named so environment.js can dim it in daylight (trainLights.js headlightCd).
  const headlight = new THREE.SpotLight(LOOK.headlightColour, LOOK.headlightCd, 0, LOOK.headlightAngleRad, LOOK.headlightPenumbra, 2);
  headlight.name = 'headlight';
  headlight.position.set(0, LOOK.headlightHeightM, 0);
  headlight.target.position.set(0, 0, LOOK.headlightAimAheadM);
  const cabLight = new THREE.PointLight(LOOK.cabLightColour, LOOK.cabLightCd, LOOK.cabLightRangeM, 2);
  cabLight.name = 'cab lamp'; // cabLight.js puts it out after dark
  cabLight.position.fromArray(LOOK.cabLightAt);
  rig.add(headlight, headlight.target, cabLight);
  scene.add(rig, camera);

  const size = new THREE.Vector2();
  function resize() {
    // Setting a canvas to the size it has still makes it anew, about 25 ms of a frame; a new
    // graphics quality sends a resize after setting the pixel ratio, which has sized the canvas already.
    renderer.getSize(size);
    if (size.x !== window.innerWidth || size.y !== window.innerHeight) renderer.setSize(window.innerWidth, window.innerHeight, false);
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);
  resize();

  // Takes prepare()'s one-mesh draws, out of sight. It must be like the frame's own buffer: the graphics card finishes a
  // shader once for each kind of buffer it draws into, so one readied in another kind was finished again in the frame
  // that first showed the model, up to a second of it on a first ride.
  const compileTarget = frameBuffer(0);
  let frameSamples = () => 0; // see likeFrame()
  let loadingScreen = true; // see setLoadingScreen()
  // prepare() draws one mesh at a time by putting it, and every light, on this
  // layer, and drawing with a camera that sees only this layer.
  const PREPARE_LAYER = 31;
  const shadowCasters = []; // lights out of the scene that draw shadow maps (sunShadows.js)
  // The shadow maps' depth shaders differ only by these (three.js WebGLShadowMap getDepthMaterial),
  // so drawAlone() draws one mesh of each into the maps, not every caster.
  const warmedDepthShaders = new Set();
  const drawnShaders = new WeakSet(); // the programs drawAlone() has drawn with
  const readied = new Set(); // the readyKey of each mesh drawAlone() has drawn (oneOfEach)
  const shadersOf = (mesh) => [mesh.material].flat().map((m) => renderer.properties.get(m).currentProgram).filter(Boolean);
  const cutOut = (m) => (m.alphaTest > 0 || m.alphaToCoverage) && [m.map?.channel, m.alphaMap?.channel];
  const shadowDepthShader = (mesh) =>
    [mesh.isInstancedMesh, Boolean(mesh.instanceColor), mesh.isSkinnedMesh, Boolean(mesh.morphTargetInfluences), ...[mesh.material].flat().flatMap((m) => [m.shadowSide ?? m.side, cutOut(m)])].join();
  const prepareCamera = new THREE.PerspectiveCamera();
  prepareCamera.layers.set(PREPARE_LAYER);

  /**
   * Draw one mesh, and nothing else, into the 1 x 1 target, with the scene's lights and fog. The
   * first caster of each depth shader is drawn into the shadow maps too (the sun's cascades and the far map), which
   * compiles it in each; the maps are then drawn whole from the view before they are next read (sunShadows.js warmShadowMaps).
   * @returns {boolean} whether a shader was drawn with for the first time, which holds the graphics card up for 50 to 70 ms
   */
  function drawAlone(mesh) {
    mesh.layers.enable(PREPARE_LAYER);
    if (compileTarget.samples !== frameSamples()) {
      compileTarget.samples = frameSamples();
      compileTarget.dispose(); // made anew at its next use
    }
    const previousTarget = renderer.getRenderTarget();
    drawShown(scene, mesh, () => {
      renderer.setRenderTarget(compileTarget);
      renderer.render(scene, prepareCamera);
      const depthShader = shadowDepthShader(mesh);
      if (mesh.castShadow && shadowCasters.length && !warmedDepthShaders.has(depthShader)) {
        warmedDepthShaders.add(depthShader);
        for (const caster of shadowCasters) warmShadowMaps(renderer, prepareCamera, caster, mesh, prepareCamera.layers.mask);
      }
    });
    renderer.setRenderTarget(previousTarget);
    mesh.layers.disable(PREPARE_LAYER);
    const key = readyKey(mesh);
    if (key !== null) readied.add(key); // only now: a model let go before its turn leaves its parts to the next
    const fresh = shadersOf(mesh).filter((program) => !drawnShaders.has(program));
    for (const program of fresh) drawnShaders.add(program);
    return fresh.length > 0;
  }

  return {
    renderer,
    scene,
    /** The faint fill light; environment.js sets it for the view and the daylight each frame. */
    ambient,
    /** Lights out of the scene that draw shadow maps (grade.js sunShadow), for prepare() to warm their shaders. */
    shadowCasters,

    /** Ready models with as many samples as the frame has now (grade.js samples), which change with the quality level. */
    likeFrame(samples) {
      frameSamples = samples;
    },

    /** Say whether the loading screen is up: prepare() may then take most of each frame. */
    setLoadingScreen(on) {
      loadingScreen = on;
    },

    /**
     * Get a model that just loaded ready to draw before it comes into view:
     * compile its shaders without blocking, upload its textures, then draw each
     * of its meshes once, alone and out of sight (the first draw of a mesh
     * uploads its geometry and finishes its shader on the GPU), a few
     * milliseconds of it in each frame. Otherwise all of it happens in the frame
     * it first shows: 255 to 290 ms when Montgomery St came into view, 5 to 11
     * ms with this (scripts/perf.mjs).
     * Call it before the model's pieces are hidden: three.js compiles only what is visible.
     * @param {THREE.Object3D} root
     * @param {(done: number, total: number) => void} [onProgress] steps done so far, for the loading screen
     */
    async prepare(root, onProgress) {
      const { images, meshes } = toPrepare(root);
      root.userData.preparing = true;
      try {
        // Shaders differ by where they draw: straight to the screen they tone map
        // themselves, into a render target they do not. The sim draws into the film
        // grade's render target (grade.js, on by default), so compile for that; with
        // the grade off, the screen's shaders compile when a model first shows.
        const previousTarget = renderer.getRenderTarget();
        const began = performance.now();
        renderer.setRenderTarget(compileTarget);
        const compiled = renderer.compileAsync(root, camera, scene);
        renderer.setRenderTarget(previousTarget);
        spend(performance.now() - began); // shaders built before are ready at once: the steps below then wait for the next frame
        const back = root.isScene ? () => {} : outOfSight(meshes); // drawn now, it would hold the frame until they are built
        try {
          await compiled;
        } finally {
          back();
        }
        for (const light of lightsOf(scene)) light.layers.enable(PREPARE_LAYER); // drawAlone() lights the mesh as the scene does
        // In strips, behind the loading screen as well: a big texture going up whole held its bar for 30 to 85 ms.
        const uploads = [...images.values()].flatMap((texture) => uploadSteps(renderer, texture));
        const toDraw = oneOfEach(meshes, readied);
        if (root.isScene) {
          const all = [];
          root.traverse((o) => o.isMesh && all.push(o));
          const listed = new Set(toDraw.flatMap(shadersOf));
          toDraw.push(...withNewShaders(all, shadersOf, { has: (shader) => listed.has(shader) || drawnShaders.has(shader) }));
        }
        for (const send of bufferSteps(renderer, toDraw, prepareCamera))
          uploads.push(() => {
            const target = renderer.getRenderTarget();
            renderer.setRenderTarget(compileTarget);
            send();
            renderer.setRenderTarget(target);
            return true; // like a new shader, it keeps the graphics card busy past its own frame
          });
        const steps = [...uploads, ...toDraw.map((mesh) => () => drawAlone(mesh))];
        for (let i = 0; i < steps.length; i++) {
          // The frame's budget is shared with every other model being prepared (nextFrame.js). While driving, an
          // upload (they come first in steps) starts only in the first half of a frame's share and ends it: started
          // late in a frame's share, one pushed the frame past its time.
          const upload = i < uploads.length && !loadingScreen;
          const budget = loadingScreen ? PREPARE_MS_LOADING : PREPARE_MS_DRIVING;
          await frameRoom(upload ? budget / 2 : budget);
          if (!root.parent && !root.isScene) return; // freed already (models.js unloads files the train has left)
          const started = performance.now();
          const newShader = steps[i]() === true;
          if (newShader && !loadingScreen) spendNewShader();
          else spend(upload ? Infinity : performance.now() - started);
          onProgress?.(i + 1, steps.length);
        }
        root.userData.prepared = true;
      } finally {
        root.userData.preparing = false;
      }
    },
  };
}

function loadOptimizedIndex() {
  optimizedIndex ??= unlessStalled(fetch(assetUrl(OPTIMIZED_INDEX_URL), { cache: 'no-cache' })
    .then((response) => (response.ok && response.headers.get('content-type')?.includes('json') ? response.json() : null)))
    .catch(() => null)
    .then((index) => ({ files: {}, imageBytes: {}, sizes: {}, ...index }));
  return optimizedIndex;
}

/**
 * The URL to load for a model: its optimized copy when that was made from the
 * file now on the server, else the model itself. A model exported again since its
 * copy was made loads as it is, with a warning. Its size alone does not tell: ground
 * whose heights had moved came out the same size, and last week's copy of it loaded.
 * @param {string} url
 * @param {(event: {loaded: number, total: number}) => void} [onProgress] told the copy's size at once
 */
async function modelUrl(url, onProgress) {
  if (!useOptimized) return url;
  const { files, imageBytes } = await loadOptimizedIndex();
  const copy = files[url.replace(/^\//, '')];
  if (!copy) return url;
  // The loading bar learns the size now, before the download waits its turn for a connection.
  // Sizes that arrived only as each download began kept adding to the total, and on a slow
  // connection the bar stood still while they did.
  onProgress?.({ loaded: 0, total: copy.webBytes });
  for (const name of copy.textures ?? []) if (imageBytes[name]) sharedImageListener?.(name, imageBytes[name]);
  const head = await fetch(assetUrl(url), { method: 'HEAD' }).catch(() => null);
  const madeAt = Date.parse(head?.headers.get('last-modified') ?? '') / 1000; // NaN where the server does not say; a build's copied files are all new, so only development compares it
  if (Number(head?.headers.get('content-length')) !== copy.sourceBytes || (import.meta.env?.DEV && madeAt > copy.sourceTime)) {
    console.warn(`${url} changed after its optimized copy was made, so it loads as it is. Run "npm run optimize" in sim/.`);
    return url;
  }
  return { url: `/${copy.url}`, gzBytes: canUnzip ? copy.gzBytes : undefined, webBytes: copy.webBytes };
}

// The optimizer's gzipped twins (scripts/optimize-models.mjs): fetched and unzipped here,
// since a static host sends a .glb as it is. Browsers without DecompressionStream (before
// Safari 16.4) load the plain copy.
const canUnzip = typeof DecompressionStream === 'function';

/**
 * A copy's gzipped twin, unzipped, with its progress told in the copy's own bytes so the
 * loading bar's total (the copy's size) still fits. null when it cannot be had, so the plain
 * copy loads instead: a server that unzips it on the way already, for one.
 */
async function fetchTwin({ url, gzBytes, webBytes }, onProgress) {
  try {
    const response = await fetch(assetUrl(`${url}.gz`));
    if (!response.ok || !response.body || response.headers.get('content-encoding')) return null;
    let loaded = 0;
    const counted = response.body.pipeThrough(
      new TransformStream({
        transform(chunk, controller) {
          loaded += chunk.byteLength;
          onProgress?.({ loaded: (loaded / gzBytes) * webBytes, total: webBytes });
          controller.enqueue(chunk);
        },
      }),
    );
    const buffer = await new Response(counted.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    return buffer.byteLength === webBytes ? buffer : null;
  } catch (error) {
    console.warn(`${url}.gz did not load, so the plain copy does`, error);
    return null;
  }
}

/** What loadGltf is rejected with when nobody wants the model any more; not a fault. */
export const NOT_WANTED = new Error('the train has left this model behind');

/**
 * Load a glTF built in Blender, or its optimized copy. Resolves to its scene, not yet added
 * anywhere, with the file's animations (the train's doors) in scene.animations.
 * @param {string} url
 * @param {(event: ProgressEvent) => void} [onProgress] bytes downloaded so far, for the loading screen
 * @param {() => boolean} [isWanted] false while the train has left the model's place behind. Looked at between the steps:
 *   the model is then given up with NOT_WANTED, before its pictures are decoded or with them closed
 */
export async function loadGltf(url, tell, isWanted = () => true) {
  const size = (await loadOptimizedIndex()).sizes[url.replace(/^\//, '')];
  // The published site says how big each model is, so the loading bar knows before the download
  // starts, and is not misled by a server that counts the compressed bytes.
  const onProgress = size ? (event) => tell?.({ loaded: Math.min(event.loaded, size), total: size }) : tell;
  if (size) onProgress({ loaded: 0 });
  const picked = await modelUrl(url, onProgress);
  if (!isWanted()) throw NOT_WANTED;
  let fileUrl = typeof picked === 'string' ? picked : picked.url;
  const twin = picked.gzBytes ? await fetchTwin(picked, onProgress) : null;
  if (!isWanted()) throw NOT_WANTED;
  const base = assetUrl(fileUrl).replace(/[^/]*$/, ''); // the copy's folder, for its images' URIs
  // A rebuilt model can match the old one's size to the byte while its copy is already deleted
  // (tunnel_s00000_s00250.glb): then the model itself loads.
  const plain = (failed) => {
    if (fileUrl === url) throw failed;
    console.warn(`${fileUrl} did not load, so ${url} does`, failed);
    fileUrl = url;
    return loader.loadAsync(url, onProgress);
  };
  const gltf = twin ? await loader.parseAsync(twin, base) : await loader.loadAsync(fileUrl, onProgress).catch(plain);
  gltf.scene.animations = gltf.animations;
  // Each texture's image URI, made absolute, for images stored once and shared between models. When a format's URI is
  // not found here nothing looks wrong, but every model uploads a copy of its own: 1.1 GB too much in a tunnel.
  const { json, associations } = gltf.parser;
  const uris = new Map();
  for (const [object, where] of associations) {
    const uri = object.isTexture && pictureUri(json, where.textures);
    if (uri) uris.set(object.source, new URL(uri, new URL(fileUrl, window.location.href)).pathname);
  }
  // On a computer the trains' pictures stay whole, for the cab's dials and signs; a phone halves the largest of them too.
  for (const fromPx of [url.startsWith('/train/') ? DETAIL.trainHalfFromPx : DETAIL.halfFromPx, DETAIL.mostPx]) {
    await halvePictures(gltf.scene, fromPx, isWanted);
    if (isWanted()) continue;
    closePictures(gltf.scene); // before shareTextures, so all of them are its own
    throw NOT_WANTED;
  }
  // Before shareTextures, while each texture still has the Source this file gave it: one with a URI is shared.
  await compressPictures(gltf.scene, url, (texture) => uris.get(texture.source));
  shareTextures(gltf.scene, (texture) => uris.get(texture.source));
  decodeColourInShader(gltf.scene);
  // three.js draws a see-through two-sided material twice, back faces then front, and marks
  // it changed each time, so it looks up its shader again on every frame (14 times a frame for
  // the ivy, the chain-link fence, the tunnel decals and the cab visor). These are
  // thin cards, so one pass draws them the same.
  gltf.scene.traverse((o) => {
    for (const material of o.isMesh ? [o.material].flat() : []) {
      if (material.transparent && material.side === THREE.DoubleSide) material.forceSinglePass = true;
      if (isPane(material)) lightAs([material], 'GLASS');
    }
  });
  return gltf.scene;
}
