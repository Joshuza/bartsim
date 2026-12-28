// Checks src/textures.js: colour textures are stored as plain RGBA and decoded in the
// shader, and models that load the same shared image get one Source (one GPU upload).
//   cd sim && npm test
import assert from 'node:assert/strict';
import { closeSync, existsSync, openSync, readFileSync, readSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { bakedLightAsLightMap, closePictures, decodeColourInShader, dropPixelsOnceSent, pictureUri, shareTextures, uploadSteps } from '../src/textures.js';

/** A model with one mesh whose material has a colour map, a baked-light map and a normal map. */
function model(image) {
  const texture = (colorSpace) => Object.assign(new THREE.Texture(image), { colorSpace });
  const material = new THREE.MeshStandardMaterial({
    map: texture(THREE.SRGBColorSpace),
    emissiveMap: texture(THREE.SRGBColorSpace),
    normalMap: texture(THREE.NoColorSpace),
  });
  const root = new THREE.Group();
  root.add(new THREE.Mesh(new THREE.BufferGeometry(), material));
  return { root, material };
}

test('colour maps are stored as plain RGBA and decoded in the shader; other maps are left alone', () => {
  const { root, material } = model({ width: 4, height: 4 });
  decodeColourInShader(root);
  assert.equal(material.map.colorSpace, THREE.NoColorSpace);
  assert.equal(material.emissiveMap.colorSpace, THREE.NoColorSpace);
  assert.ok('DECODE_VIDEO_TEXTURE' in material.defines);
  assert.ok('DECODE_VIDEO_TEXTURE_EMISSIVE' in material.defines);
  assert.equal(material.normalMap.colorSpace, THREE.NoColorSpace);
});

test('compressed textures keep their sRGB format', () => {
  const { root, material } = model({ width: 4, height: 4 });
  material.map = Object.assign(new THREE.CompressedTexture([], 4, 4), { colorSpace: THREE.SRGBColorSpace });
  decodeColourInShader(root);
  assert.equal(material.map.colorSpace, THREE.SRGBColorSpace);
  assert.ok(!('DECODE_VIDEO_TEXTURE' in material.defines));
});

test('a picture stored once is found however the model names it: a plain JPEG, AVIF, WebP or a format still to come', () => {
  const json = {
    images: [{ uri: 'own.jpg' }, { uri: 'kit.avif' }, { uri: 'kit.webp' }, { bufferView: 0 }, { uri: 'kit.next' }],
    textures: [{ source: 0 }, { extensions: { EXT_texture_avif: { source: 1 } } }, { extensions: { EXT_texture_webp: { source: 2 } } }, { extensions: { EXT_texture_avif: { source: 3 } } }, { extensions: { SOME_other: {}, EXT_texture_next: { source: 4 } } }],
  };
  assert.deepEqual([0, 1, 2, 3, 4, undefined].map((index) => pictureUri(json, index)), ['own.jpg', 'kit.avif', 'kit.webp', undefined, 'kit.next', undefined]);
  assert.equal(pictureUri({}, 0), undefined, 'a model without pictures');
});

/** The JSON of a GLB, without reading its geometry. */
function glbJson(path) {
  const file = openSync(path);
  try {
    const head = Buffer.alloc(20);
    readSync(file, head, 0, 20, 0);
    const text = Buffer.alloc(head.readUInt32LE(12));
    readSync(file, text, 0, text.length, 20);
    return JSON.parse(text);
  } finally {
    closeSync(file);
  }
}

test('every picture the optimizer stored once is found in every model that uses it', (t) => {
  const assets = new URL('../../assets/', import.meta.url);
  if (!existsSync(new URL('optimized.json', assets))) return t.skip('no assets/optimized.json made yet');
  const { files } = JSON.parse(readFileSync(new URL('optimized.json', assets)));
  for (const { url } of Object.values(files)) {
    if (!existsSync(new URL(url, assets))) continue; // being made again
    const json = glbJson(new URL(url, assets));
    const found = new Set((json.textures ?? []).map((_, index) => pictureUri(json, index)));
    for (const { uri } of json.images ?? []) assert.ok(!uri || found.has(uri), `${url}: ${uri}`);
  }
});

test('two models with the same shared image use one Source, and the second copy is closed', () => {
  let closed = 0;
  const image = () => ({ width: 4, height: 4, close: () => (closed += 1) });
  const a = model(image());
  const b = model(image());
  const uriOf = (texture) => (texture === a.material.map || texture === b.material.map ? '/textures/kit.jpg' : undefined);
  shareTextures(a.root, uriOf);
  shareTextures(b.root, uriOf);
  assert.equal(b.material.map.source, a.material.map.source);
  assert.notEqual(b.material.emissiveMap.source, a.material.emissiveMap.source); // not a shared image
  assert.equal(closed, 1);
});

test('a model lets go of its decoded pictures, but not of one that may go to the GPU again', () => {
  let closed = 0;
  const onePicture = () => {
    const made = model({ width: 4, height: 4, close: () => (closed += 1) });
    Object.assign(made.material, { emissiveMap: null, normalMap: null });
    return made;
  };
  closePictures(onePicture().root);
  assert.equal(closed, 1);

  const twoWays = onePicture();
  twoWays.material.normalMap = twoWays.material.map.clone();
  twoWays.material.normalMap.wrapS = THREE.MirroredRepeatWrapping;
  closePictures(twoWays.root);
  assert.equal(closed, 1, 'three.js makes a GPU texture for each way one is read');
});

test('a shared picture stays open while a model that uses it is made ready, and the next model brings its own copy', () => {
  const closed = [];
  const kit = (name) => {
    const made = model({ width: 4, height: 4, close: () => closed.push(name) });
    Object.assign(made.material, { emissiveMap: null, normalMap: null });
    shareTextures(made.root, () => '/textures/skin.avif');
    return made;
  };
  const a = kit('a');
  const b = kit('b');
  assert.deepEqual(closed, ['b'], "b reads a's copy");
  closePictures(a.root);
  assert.deepEqual(closed, ['b'], 'b may still have to send it');
  closePictures(b.root);
  assert.deepEqual(closed, ['b', 'a']);
  const c = kit('c'); // a and b may be gone by now, and the GPU's copy with them
  assert.equal(c.material.map.source, a.material.map.source);
  assert.equal(closed.includes('c'), false, 'the fresh copy stands in for the one let go');
  closePictures(c.root);
  assert.equal(closed.at(-1), 'c');
});

test('a light-only bake becomes a light map with the emissive light moved into it', () => {
  const { root, material } = model({ width: 4, height: 4 });
  material.userData.baked_light = 4;
  material.emissiveIntensity = 1.5;
  const lightmap = material.emissiveMap;
  decodeColourInShader(root);
  bakedLightAsLightMap(root);
  assert.equal(material.lightMap, lightmap);
  // Stored plain and decoded in the shader: as an sRGB texture each map held a frame for about 50 ms.
  assert.equal(material.lightMap.colorSpace, THREE.NoColorSpace);
  assert.ok('DECODE_LIGHT_MAP' in material.defines);
  assert.match(THREE.ShaderChunk.lights_fragment_maps, /DECODE_LIGHT_MAP/);
  assert.equal(material.lightMapIntensity, Math.PI * 4 * 1.5);
  assert.equal(material.emissiveMap, null);
  assert.equal(material.emissive.getHex(), 0);
  assert.ok(!('DECODE_VIDEO_TEXTURE_EMISSIVE' in material.defines));
  assert.ok('DECODE_VIDEO_TEXTURE' in material.defines, 'the colour map is still decoded in the shader');
});

test('a bake of light times colour is left as an emissive map', () => {
  const { root, material } = model({ width: 4, height: 4 });
  bakedLightAsLightMap(root);
  assert.equal(material.lightMap, null);
  assert.ok(material.emissiveMap);
});

test("three.js's shader still has the place where a baked model's share of the sun goes in", () => {
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /getDirectionalLightInfo[^;]*;\s*#ifdef BAKED_SUN\s*directLight.color \*= BAKED_SUN;/);
});

test('a leaf picture is read on the leaf card in both halves of the shader, so no dots hang beside a crown', () => {
  for (const part of ['uv_pars_vertex', 'uv_pars_fragment']) {
    assert.match(THREE.ShaderChunk[part], /#ifdef LEAF_GLOW\s*centroid varying vec2 vMapUv;\s*#else\s*varying vec2 vMapUv;\s*#endif/);
  }
});

/** Stands in for the renderer: notes each call, and that a texture is on the GPU once initTexture ran. */
function fakeRenderer() {
  const known = new Map();
  const calls = [];
  const get = (source) => known.get(source) ?? known.set(source, {}).get(source);
  return {
    calls,
    properties: { get },
    initTexture(texture) {
      calls.push(texture.source.dataReady ? 'whole' : 'room');
      get(texture.source).__version = texture.source.version;
    },
    copyTextureToTexture(from, to, box) {
      calls.push(`${box.min.y}-${box.max.y}${to.generateMipmaps ? ' mipmaps' : ''}`);
    },
  };
}

test('a big texture goes to the GPU in strips, with its mipmaps made once at the end', () => {
  const renderer = fakeRenderer();
  const texture = new THREE.Texture({ width: 2048, height: 1500 });
  for (const step of uploadSteps(renderer, texture)) step();
  assert.deepEqual(renderer.calls, ['room', '0-512', '512-1024', '1024-1500 mipmaps']);
  assert.ok(texture.generateMipmaps && texture.source.dataReady, 'the texture is left as it was');
  assert.equal(uploadSteps(renderer, texture).length, 1, 'one already on the GPU is not sent again');
});

test('a shared picture whose first model was dropped halfway is sent in full by the next one', () => {
  const renderer = fakeRenderer();
  const first = new THREE.Texture({ width: 2048, height: 1024 });
  const second = first.clone(); // shares its Source, as shareTextures leaves them
  const [room, top] = uploadSteps(renderer, first);
  room();
  top(); // and the train is gone from there: scene.js prepare stops
  const next = uploadSteps(renderer, second);
  renderer.calls.length = 0;
  for (const step of next) step();
  assert.deepEqual(renderer.calls.slice(-2), ['0-512', '512-1024 mipmaps'], 'the lower half stayed black');
  assert.equal(uploadSteps(renderer, second).length, 1, 'and once it is whole nobody sends it again');
});

test('a sky, half floats kept bottom row first, goes to the GPU in strips each put where it belongs', () => {
  const renderer = fakeRenderer();
  const placed = [];
  renderer.copyTextureToTexture = (from, to, box, { y }) => placed.push([from.image.data[255 * 2048 * 4], from.image.data.length, to.flipY, y]);
  const sky = new THREE.DataTexture(new Uint16Array(2048 * 1024 * 4), 2048, 1024, THREE.RGBAFormat, THREE.HalfFloatType);
  sky.flipY = true;
  for (const row of [0, 256, 512, 768]) sky.image.data[row * 2048 * 4] = row + 1;
  dropPixelsOnceSent(sky);
  const steps = uploadSteps(renderer, sky);
  steps[0]();
  sky.onUpdate(sky); // three.js calls this as soon as there is room for it
  for (const step of steps.slice(1)) step();
  const quarter = 2048 * 256 * 4; // turned over before it goes, the first row last: Firefox does not do it for a part
  assert.deepEqual(placed, [[1, quarter, false, 768], [257, quarter, false, 512], [513, quarter, false, 256], [769, quarter, false, 0]]);
  assert.equal(sky.flipY, true);
});

test('a small texture goes to the GPU in one step', () => {
  const renderer = fakeRenderer();
  for (const step of uploadSteps(renderer, new THREE.Texture({ width: 1024, height: 1024 }))) step();
  assert.deepEqual(renderer.calls, ['whole']);
});

test('a data texture lets go of its pixels once sent, and keeps its size', () => {
  const texture = new THREE.DataTexture(new Uint8Array(4 * 8 * 2), 8, 2);
  dropPixelsOnceSent(texture);
  assert.equal(texture.image.data.length, 64); // not before three.js has sent it
  texture.onUpdate(texture); // three.js calls this once the GPU has it
  assert.deepEqual(texture.image, { width: 8, height: 2, data: null });
});

test("a picture inside a model's file is decoded from its bytes, without a web address of its own", async () => {
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
  const { picturesFromBytes } = await import('../src/textures.js');
  const { self, createImageBitmap } = globalThis;
  const { createObjectURL } = URL;
  let asked = null;
  globalThis.self = globalThis;
  globalThis.ProgressEvent ??= class {}; // three.js tells its progress with one, and node has none
  globalThis.createImageBitmap = async (blob, options) => {
    asked = { type: blob.type, bytes: [...new Uint8Array(await blob.arrayBuffer())], ...options };
    return { width: 2, height: 2 };
  };
  URL.createObjectURL = () => assert.fail('it made an address');
  try {
    const json = {
      asset: { version: '2.0' },
      buffers: [{ byteLength: 4, uri: 'data:application/octet-stream;base64,AQIDBA==' }],
      bufferViews: [{ buffer: 0, byteOffset: 1, byteLength: 2 }],
      images: [{ bufferView: 0, mimeType: 'image/png' }],
      textures: [{ source: 0 }, { source: 0, sampler: 0 }],
      samplers: [{ wrapS: 33071 }],
    };
    const { parser } = await new GLTFLoader().register(picturesFromBytes).parseAsync(JSON.stringify(json), '');
    const [one, clamped] = await parser.getDependencies('texture');
    assert.deepEqual(asked, { type: 'image/png', bytes: [2, 3], premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    assert.deepEqual([one.image.width, one.flipY, one.userData.mimeType], [2, false, 'image/png']);
    assert.ok(clamped.source === one.source && clamped.wrapS === THREE.ClampToEdgeWrapping, 'decoded once, for both');
  } finally {
    Object.assign(globalThis, { self, createImageBitmap });
    URL.createObjectURL = createObjectURL;
  }
});
