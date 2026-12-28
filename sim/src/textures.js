// What happens to textures between loading and drawing. scene.js uses the two steps below;
// models.js lets go of decoded pictures and draws light-only bakes as light maps;
// environment.js and carNumbers.js drop pixels once sent; trainSigns.js paints canvases.
//
// 1. Colour textures go to the GPU as plain RGBA and are turned from sRGB to linear in
//    the shader, instead of being stored as sRGB textures. Chrome on a Mac takes a slow
//    path to fill sRGB texture storage: a 2048 x 2048 JPEG lightmap took 45 to 52 ms to
//    upload that way and 7 to 9 ms as plain RGBA, mipmaps included (median of eight
//    station lightmaps). That upload was the hitch a station gave
//    when it loaded 1.5 km ahead. three.js already has the shader step, for video
//    textures (DECODE_VIDEO_TEXTURE in its map and emissive map chunks); this turns it on.
//    The mipmaps are then averaged in sRGB, not linear: a screenshot check found no
//    visible difference.
// 2. Images that several models share (scripts/optimize-models.mjs stores them once in
//    assets/textures/ and the models point at them by URI) are uploaded once: every
//    texture with the same image URI gets the same three.js Source, and three.js keeps
//    one GPU texture per Source, counting its users. The tunnel kit's skins are in every
//    tunnel file, so without this two or three tunnel files near the train held two or
//    three copies of each.
import * as THREE from 'three';
import { SLICE_MS, frameRoom, spend } from './nextFrame.js';

// The material slots glTF stores as sRGB colour (all others hold plain numbers).
const COLOUR_SLOTS = { map: 'DECODE_VIDEO_TEXTURE', emissiveMap: 'DECODE_VIDEO_TEXTURE_EMISSIVE' };

/** Store a model's colour textures as plain RGBA and decode sRGB in its shaders. */
export function decodeColourInShader(root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const material of [o.material].flat()) {
      for (const [slot, define] of Object.entries(COLOUR_SLOTS)) {
        const texture = material[slot];
        // Compressed textures upload quickly into sRGB formats; leave them to three.js.
        if (!texture || texture.isCompressedTexture) continue;
        if (texture.colorSpace === THREE.SRGBColorSpace) texture.colorSpace = THREE.NoColorSpace;
        if (texture.colorSpace !== THREE.NoColorSpace) continue;
        material.defines = { ...material.defines, [define]: '' };
        material.needsUpdate = true;
      }
    }
  });
}

/**
 * A picture the sim paints itself, to stand in for a colour texture of a model. The model's
 * shader already turns sRGB to linear (above), so the texture must not ask the GPU to do it too:
 * that made every painted sign darker and redder than its colours say.
 */
export function paintedTexture(canvas) {
  const map = new THREE.CanvasTexture(canvas);
  map.flipY = false; // as glTF textures: canvas row 0 is the top of the picture
  map.colorSpace = THREE.NoColorSpace;
  map.anisotropy = 4;
  return map;
}

const toLight = Float32Array.from({ length: 256 }, (_, i) => new THREE.Color().setRGB(i / 255, 0, 0, THREE.SRGBColorSpace).r);
const LIGHT_STEPS = 4095; // fine enough that no two steps are more than one byte apart, black included
const toByte = Uint8ClampedArray.from({ length: LIGHT_STEPS + 1 }, (_, i) => 255 * new THREE.Color(i / LIGHT_STEPS, 0, 0).getRGB({}, THREE.SRGBColorSpace).r);

/**
 * The smaller copies of an opaque picture the GPU shows from afar, each half the one before, averaged as light. The GPU
 * would average the sRGB numbers, which leaves a seventh of the light of thin bright letters on black.
 * @param {{data: ArrayLike<number>, width: number, height: number}} picture RGBA
 * @returns {{data: Uint8ClampedArray, width: number, height: number}[]} down to 1 by 1
 */
export function smallerCopies({ data, width, height }) {
  const copies = [];
  let light = new Float32Array(width * height * 4);
  for (let i = 0; i < light.length; i++) light[i] = toLight[data[i]];
  while (width > 1 || height > 1) {
    const [w, h] = [Math.max(1, width >> 1), Math.max(1, height >> 1)];
    const half = new Float32Array(w * h * 4);
    const bytes = new Uint8ClampedArray(half.length);
    const right = width > 1 ? 4 : 0; // from a number to its neighbour's, and to the one below
    const below = height > 1 ? width * 4 : 0;
    for (let y = 0; y < h; y++) {
      for (let i = 0; i < w * 4; i++) {
        const from = 2 * y * width * 4 + 2 * (i & ~3) + (i & 3); // `i & 3` is the colour, the rest its pixel
        const to = y * w * 4 + i;
        half[to] = (light[from] + light[from + right] + light[from + below] + light[from + right + below]) / 4;
        bytes[to] = toByte[Math.round(half[to] * LIGHT_STEPS)];
      }
    }
    copies.push({ data: bytes, width: w, height: h });
    [light, width, height] = [half, w, h];
  }
  return copies;
}

/** Send a painted sign to the GPU again after a change, with smaller copies that keep its light. */
export function sendSign(map) {
  const canvas = map.image;
  const picture = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
  map.generateMipmaps = false;
  map.mipmaps = [canvas, ...smallerCopies(picture).map(({ data, width, height }) => new ImageData(data, width, height))];
  map.needsUpdate = true;
}

// At most this many bytes go to the GPU in one frame while driving. A 2048 x 2048 image in one
// go took 7 to 11 ms with the sim running, more than a whole frame on a 120 Hz screen, and every
// station has about ten. In quarters, each takes about a third of the time of the whole.
// A sky's half floats take twice the bytes, and its 16 MB in one go held a frame for 95 ms.
export const UPLOAD_BYTES = 4 * 1024 * 1024;

const halfSent = new WeakSet(); // Sources on the GPU without all their strips yet

/**
 * Send some rows of a picture of plain numbers. One to be turned over is turned over here: Firefox refuses to do that
 * for a part of a picture, and its skies stayed black.
 */
function sendRows(renderer, texture, data, y, end, place) {
  const { width, height } = texture.image;
  const { flipY } = texture;
  const rowLength = data.length / height;
  let rows = data.subarray(y * rowLength, end * rowLength);
  if (flipY) {
    rows = new data.constructor(rows.length);
    for (let row = y; row < end; row++) rows.set(data.subarray(row * rowLength, (row + 1) * rowLength), (end - 1 - row) * rowLength);
  }
  texture.flipY = false;
  renderer.copyTextureToTexture(new THREE.DataTexture(rows, width, end - y, texture.format, texture.type), texture, null, place);
  texture.flipY = flipY;
}

/**
 * The steps that put a texture on the GPU, one a frame: a big image goes up in strips.
 * A picture another model is still sending is sent by this one too: that model may be dropped before its last strip,
 * as after a jump along the line, and the rest of the picture would stay black.
 * @param {THREE.WebGLRenderer} renderer
 * @param {THREE.Texture} texture
 * @returns {(() => void)[]}
 */
export function uploadSteps(renderer, texture) {
  const { image, source } = texture;
  const rows = Math.ceil(UPLOAD_BYTES / ((image?.width ?? 1) * (texture.type === THREE.HalfFloatType ? 8 : 4)));
  const started = renderer.properties.get(source).__version !== undefined; // on the GPU, or on its way there
  if (texture.isCompressedTexture || (started && !halfSent.has(source)) || !(image?.height > rows)) return [() => renderer.initTexture(texture)];
  // three.js copies from the image itself only for a texture it has not uploaded
  const pixels = texture.isDataTexture ? null : new THREE.Texture(image);
  const { data } = image; // held here: dropPixelsOnceSent takes it off the image after the first step
  const steps = [
    () => {
      halfSent.add(source);
      source.dataReady = false; // three.js then makes room for the image without filling it
      renderer.initTexture(texture);
      source.dataReady = true;
    },
  ];
  for (let y = 0; y < image.height; y += rows) {
    const end = Math.min(y + rows, image.height);
    const strip = new THREE.Box2(new THREE.Vector2(0, y), new THREE.Vector2(image.width, end));
    const place = new THREE.Vector2(0, texture.flipY ? image.height - end : y);
    steps.push(() => {
      const { generateMipmaps } = texture;
      texture.generateMipmaps = generateMipmaps && end === image.height; // once, from the whole image
      if (pixels) renderer.copyTextureToTexture(pixels, texture, strip, place);
      else sendRows(renderer, texture, data, y, end, place);
      texture.generateMipmaps = generateMipmaps;
      if (end === image.height) halfSent.delete(source);
    });
  }
  return steps;
}

/**
 * A copy of a picture at half its sides, read as GLTFLoader reads one: its numbers stay as they are.
 * At half the size 'low' averages the same four pixels as 'medium', which Firefox gets wrong: clear parts came back half solid.
 * @param {ImageBitmap | HTMLImageElement} whole
 */
export function halved(whole) {
  const side = (px) => Math.max(1, Math.round(px / 2));
  return createImageBitmap(whole, { resizeWidth: side(whole.width), resizeHeight: side(whole.height), resizeQuality: 'low', premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
}

/**
 * Halve the sides of a model's large pictures, for a quarter of their graphics memory (the lighter graphics
 * qualities). Call it on a model just loaded, before shareTextures.
 * @param {THREE.Object3D} root
 * @param {number} fromPx pictures at least this long on a side; Infinity for none
 * @param {() => boolean} [isWanted] false once the train has left the model behind: the rest stay as they are
 */
export async function halvePictures(root, fromPx, isWanted = () => true) {
  if (fromPx === Infinity) return;
  const sources = new Set();
  root.traverse((o) => {
    for (const material of o.isMesh ? [o.material].flat() : []) for (const value of Object.values(material)) if (value?.isTexture) sources.add(value.source);
  });
  // One after another, each in a frame with room: the browser makes them smaller on the page's own thread, and a
  // station's all at once held one frame for 80 ms.
  for (const source of sources) {
    const whole = source.data;
    if (!(whole instanceof ImageBitmap) || Math.max(whole.width, whole.height) < fromPx) continue;
    await frameRoom(SLICE_MS);
    if (!isWanted()) return;
    const started = performance.now();
    try {
      const smaller = halved(whole);
      spend(performance.now() - started);
      source.data = await smaller;
      whole.close();
    } catch (error) {
      console.warn('A picture could not be made smaller, so it stays whole', error);
    }
  }
}

// Image URI -> the Source already loaded for it. A WeakRef, so an image no model uses any
// more is let go; three.js frees its GPU copy when the last texture using it is disposed.
const sharedSources = new Map();
const beingSent = new WeakMap(); // a Source in it -> how many models still have to send it to the GPU

/**
 * The image URI of a glTF's texture, or undefined for a picture inside the file. A JPEG or PNG is named in the
 * texture's `source`, every newer format in an extension of its own (EXT_texture_avif, EXT_texture_webp). While only
 * `source` was read, no shared picture was found and each model put a copy of its own on the GPU.
 */
export function pictureUri(json, index) {
  const { source, extensions = {} } = json.textures?.[index] ?? {};
  const named = Object.values(extensions).find((extension) => extension.source !== undefined);
  return json.images?.[named?.source ?? source]?.uri;
}


/**
 * A GLTFLoader plugin: the pictures packed inside a model are decoded from its bytes. GLTFLoader makes a web address for
 * each (URL.createObjectURL), and the page stands still until the browser's main process answers: up to 86 ms in one frame
 * as a station loaded, and Glen Park has 40 of them.
 * @param {object} parser GLTFLoader's
 */
export function picturesFromBytes(parser) {
  const plain = parser.loadImageSource;
  parser.loadImageSource = (index, loader) => {
    const { bufferView, mimeType: type } = parser.json.images[index];
    if (bufferView === undefined || !loader.isImageBitmapLoader) return plain.call(parser, index, loader);
    const parse = (bytes, done, failed) =>
      createImageBitmap(new Blob([bytes], { type }), { ...loader.options, colorSpaceConversion: 'none' }) // as ImageBitmapLoader does
        .then((picture) => {
          const texture = new THREE.Texture(picture);
          texture.needsUpdate = true;
          done(texture);
        })
        .catch(failed);
    return plain.call(parser, index, { isKTX2Loader: true, parse }); // the one kind of loader it hands the bytes themselves
  };
  return { name: 'pictures from bytes' };
}

/**
 * Give every texture whose image came from a shared file the one Source loaded for that file.
 * @param {THREE.Object3D} root
 * @param {(texture: THREE.Texture) => string | undefined} uriOf the image URI a texture was loaded from
 */
export function shareTextures(root, uriOf) {
  const replaced = new Map(); // this model's Source -> the shared one
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const material of [o.material].flat()) {
      for (const value of Object.values(material)) {
        if (!value?.isTexture) continue;
        if (!replaced.has(value.source)) {
          const uri = uriOf(value);
          const known = uri && sharedSources.get(uri)?.deref();
          if (uri && !known) sharedSources.set(uri, new WeakRef(value.source));
          const source = known ?? value.source;
          if (uri) {
            const senders = beingSent.get(source) ?? 0;
            if (known && !senders) [source.data, value.source.data] = [value.source.data, source.data]; // its own was let go (closePictures)
            beingSent.set(source, senders + 1);
          }
          replaced.set(value.source, source);
        }
        value.source = replaced.get(value.source);
      }
    }
  });
  // The copies this model decoded for itself are not needed: free their pixels now.
  for (const [own, shared] of replaced) if (own !== shared) own.data?.close?.();
}

/**
 * Let go of a DataTexture's pixels once three.js has sent them to the GPU, for a texture that nothing reads
 * again and that is not shared with another texture object (which might need them sent once more). Its size stays.
 * With `redraw`, three.js gets them made again whenever it sends the texture once more, as after a lost graphics
 * context, where a texture without them comes back blank (the car numbers); they are let go again after.
 * @param {THREE.DataTexture} texture
 * @param {() => ArrayBufferView} [redraw] makes the same pixels again
 */
export function dropPixelsOnceSent(texture, redraw = null) {
  texture.onUpdate = () => {
    const { width, height } = texture.image;
    let pixels = null; // made at the first read, kept until three.js has sent them
    texture.image = redraw ? { width, height, get data() { return (pixels ??= redraw()); } } : { width, height, data: null };
  };
}

// What makes three.js keep a second GPU texture for the same image (WebGLTextures.js getTextureCacheKey), as far as models differ in it.
export const wayRead = ({ wrapS, wrapT, magFilter, minFilter, anisotropy, colorSpace }) => [wrapS, wrapT, magFilter, minFilter, anisotropy, colorSpace].join();

/**
 * Let go of a model's decoded pictures, once all of them are on the GPU or the model is gone. Each takes 4 bytes a
 * pixel, as much as its texture, and the browser keeps it until it next collects garbage: 1.2 to 2.7 GB during
 * a trip. One that another model is still sending stays, and so does one read in two ways, as three.js may send it again.
 * @param {THREE.Object3D} root
 */
export function closePictures(root) {
  const ways = new Map(); // Source -> how it is read, or null for more than one way
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const material of [o.material].flat())
      for (const value of Object.values(material)) {
        if (!value?.isTexture) continue;
        const way = wayRead(value);
        ways.set(value.source, ways.has(value.source) && ways.get(value.source) !== way ? null : way);
      }
  });
  for (const [source, way] of ways) {
    if (way === null) continue;
    const others = (beingSent.get(source) ?? 1) - 1;
    if (beingSent.has(source)) beingSent.set(source, others);
    if (!others) source.data?.close?.();
  }
}

// three.js has no such step for light maps, so it is added to its shader here, for the materials
// that ask for it with DECODE_LIGHT_MAP.
const LIGHT_MAP_READ = 'vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );';
if (!THREE.ShaderChunk.lights_fragment_maps.includes(LIGHT_MAP_READ)) {
  console.error('textures: three.js lights_fragment_maps changed; baked light will look too bright');
}
THREE.ShaderChunk.lights_fragment_maps = THREE.ShaderChunk.lights_fragment_maps.replace(
  LIGHT_MAP_READ,
  `${LIGHT_MAP_READ}
		#ifdef DECODE_LIGHT_MAP
			lightMapTexel = sRGBTransferEOTF( lightMapTexel );
		#endif
		#ifdef BAKED_DAY // part of this light is the sky's: what is left at night is BAKED_DAY of it (models.js)
			lightMapTexel.rgb *= mix( BAKED_DAY, 1.0, hour.x );
		#endif`,
);

// Stations and tunnels carry their light baked in, and the sun casts no shadow on them, so the full
// sun would burn through their roofs. BAKED_SUN is the share of it they take (models.js).
const SUN_READ = 'getDirectionalLightInfo( directionalLight, directLight );';
if (!THREE.ShaderChunk.lights_fragment_begin.includes(SUN_READ)) {
  console.error('textures: three.js lights_fragment_begin changed; the sun will shine through station roofs');
}
THREE.ShaderChunk.lights_fragment_begin = THREE.ShaderChunk.lights_fragment_begin.replace(
  SUN_READ,
  `${SUN_READ}
		#ifdef BAKED_SUN
			directLight.color *= BAKED_SUN;
		#endif`,
);

// three.js lights every material from scene.environment at one strength and ignores the material's own
// envMapIntensity (WebGLRenderer.js setProgram), so a share of the sky needs the shader too. SKY_SHARE
// is the share a model with its own baked light takes (models.js), and skyHere the daylight at
// the pixel (placeLight.js).
const SKY_READ = '* envMapIntensity;';
if (!THREE.ShaderChunk.envmap_physical_pars_fragment.includes(SKY_READ)) {
  console.error('textures: three.js envmap_physical_pars_fragment changed; the sky will light tunnel walls');
}
THREE.ShaderChunk.envmap_physical_pars_fragment = `#ifndef SKY_SHARE
	#define SKY_SHARE 1.0
#endif
${THREE.ShaderChunk.envmap_physical_pars_fragment.replaceAll(SKY_READ, '* envMapIntensity * SKY_SHARE * skyHere;')}`;

// A leaf lets about as much light through as it throws back, so the side away from the sun glows
// instead of going black. LEAF_GLOW is the share of the sun that comes through (models.js softCutouts).
// A leaf card's normals point out of the crown on both its sides (blender/above_ground_trees.py), so
// they are not turned round for its back.
// Light that has come through a leaf is yellower than light off its face: leaves keep most of the blue and red, and pass
// green best (Jacquemoud and Baret 1990, PROSPECT). It also comes on in much the same direction, so a crown between the
// eye and the sun glows most. LEAF_TINT and the 2.2 times straight toward the sun are ASSUMED, judged by eye.
const SUN_ON_FACE = 'vec3 irradiance = dotNL * directLight.color;';
const BACK_FACE = 'normal *= faceDirection;';
if (!THREE.ShaderChunk.lights_physical_pars_fragment.includes(SUN_ON_FACE) || !THREE.ShaderChunk.normal_fragment_begin.includes(BACK_FACE)) {
  console.error('textures: three.js lights_physical_pars_fragment or normal_fragment_begin changed; leaves away from the sun will be black');
}
THREE.ShaderChunk.lights_physical_pars_fragment = THREE.ShaderChunk.lights_physical_pars_fragment.replace(
  SUN_ON_FACE,
  `${SUN_ON_FACE}
	#ifdef LEAF_GLOW
		#define LEAF_TINT vec3( 1.15, 1.25, 0.45 )
		// diffuse only: the highlight divides by the light's angle, which is past 90 degrees here
		float towardSun = saturate( - dot( geometryViewDir, directLight.direction ) );
		reflectedLight.directDiffuse += LEAF_GLOW * LEAF_TINT * ( 1.0 + 1.2 * towardSun * towardSun * towardSun ) * saturate( - dot( geometryNormal, directLight.direction ) ) * directLight.color * BRDF_Lambert( material.diffuseColor );
	#endif`,
);
THREE.ShaderChunk.normal_fragment_begin = THREE.ShaderChunk.normal_fragment_begin.replace(
  BACK_FACE,
  `#ifndef LEAF_GLOW
			${BACK_FACE}
		#endif`,
);

// A crown is drawn with one soft surface's normals, and at a grazing angle that surface mirrored the sun and the
// sky: crowns seen against the light had a pale rim. Thousands of leaves facing every way have none.
const SHEEN = THREE.ShaderChunk.lights_physical_fragment;
if (!SHEEN.includes('material.specularF90 = 1.0;')) console.error('textures: three.js lights_physical_fragment changed; crowns will have pale rims');
THREE.ShaderChunk.lights_physical_fragment = `${SHEEN}
#ifdef LEAF_GLOW
	material.specularColor = vec3( 0.0 );
	material.specularColorBlended = vec3( 0.0 );
	material.specularF90 = 0.0;
#endif`;

// Every copy of a tree model gets its own green, worked out from where it stands: lighter or darker by up to
// LEAF_VARY, and as much yellower or bluer as LEAF_HUE. One model drawn a hundred times looked like a hundred
// casts of one tree.
const LEAF_VARY = 0.24;
const LEAF_HUE = 0.09;
const VERTEX_COLOUR = THREE.ShaderChunk.color_vertex;
if (!VERTEX_COLOUR.includes('vColor *= color;')) console.error('textures: three.js color_vertex changed; every tree will be the same green');
THREE.ShaderChunk.color_vertex = `${VERTEX_COLOUR}
#if defined( LEAF_GLOW ) && defined( USE_INSTANCING ) && ( defined( USE_COLOR ) || defined( USE_COLOR_ALPHA ) )
	vec2 treeChance = fract( sin( vec2( dot( instanceMatrix[ 3 ].xz, vec2( 12.99, 78.23 ) ), dot( instanceMatrix[ 3 ].xz, vec2( 39.35, 11.14 ) ) ) ) * 4375.85 ) * 2.0 - 1.0;
	vColor.rgb *= ( 1.0 + ${LEAF_VARY} * treeChance.x ) * vec3( 1.0 + ${LEAF_HUE} * treeChance.y, 1.0, 1.0 - ${LEAF_HUE} * treeChance.y );
#endif`;

// A leaf picture is four quarters: three sprays, and the solid middle of a crown at the right of its lower half
// (blender/tree_shapes.py ATLAS). Seen small, a pixel at the edge of a spray also takes in the quarter beside it, and
// the solid one drew a row of dots along the edge of every card, loose in the sky beside the crown. So the two sprays
// that touch it, one above and one beside, stop a pixel short of it, or a tenth of their size when that is less.
THREE.ShaderChunk.map_fragment += `
#if defined( LEAF_GLOW ) && defined( USE_MAP )
	vec2 leafQuarter = fract( vMapUv * 2.0 );
	vec2 leafToEdge = 0.5 - abs( leafQuarter - 0.5 );
	bvec2 leafHalf = greaterThan( fract( vMapUv ), vec2( 0.5 ) );
	vec2 leafPixel = 2.0 * fwidth( vMapUv );
	float leafStop = min( max( leafPixel.x, leafPixel.y ), 0.1 );
	if ( leafHalf.x != leafHalf.y && ( leafHalf.x ? leafToEdge.y : leafToEdge.x ) < leafStop ) diffuseColor.a = 0.0;
#endif`;

/**
 * Draw light-only bakes as light maps. A material whose glTF extras have baked_light carries
 * the baked light alone (divided by baked_light) as its emissive texture, not light times
 * colour (blender/station_kit.py, compose_lightmap). As a three.js light map it multiplies
 * the base colour texture at that texture's own resolution, so tiles stay sharp under a small
 * lightmap. models.js calls this after loading, before it scales the light. three.js divides light-map light by pi before it meets the colour, hence the pi.
 * The light map is stored and decoded like the colour textures above: as an sRGB texture, the 2048 px
 * maps of a station took about 50 ms each to upload, ten frames in a row.
 */
export function bakedLightAsLightMap(root) {
  const materials = new Set();
  root.traverse((o) => o.isMesh && [o.material].flat().forEach((m) => materials.add(m)));
  for (const material of materials) {
    const range = material.userData?.baked_light;
    if (!(range > 0) || !material.emissiveMap || !('lightMap' in material)) continue;
    material.lightMap = material.emissiveMap;
    const plain = !material.lightMap.isCompressedTexture;
    material.lightMap.colorSpace = plain ? THREE.NoColorSpace : THREE.SRGBColorSpace;
    material.lightMapIntensity = Math.PI * range * material.emissiveIntensity;
    material.emissiveMap = null;
    material.emissive.setRGB(0, 0, 0);
    material.defines = { ...material.defines, ...(plain && { DECODE_LIGHT_MAP: '' }) };
    delete material.defines.DECODE_VIDEO_TEXTURE_EMISSIVE; // set by decodeColourInShader for the emissive map
    material.needsUpdate = true;
  }
}

// A spray seen nearly edge on is a thin dark stroke across the crown. It fades out as it turns, and the sprays
// behind it, which face the camera, show instead. The gapless leaves of the crown's heart (the lower right of
// the picture, blender/tree_shapes.py ATLAS) and the bark stay whole.
THREE.ShaderChunk.alphatest_fragment = `#ifdef LEAF_GLOW
	if ( vMapUv.x < 0.5 || vMapUv.y < 0.5 ) {
		vec3 cardFacing = normalize( cross( dFdx( vViewPosition ), dFdy( vViewPosition ) ) );
		diffuseColor.a *= smoothstep( 0.12, 0.42, abs( dot( cardFacing, normalize( vViewPosition ) ) ) );
	}
#endif
${THREE.ShaderChunk.alphatest_fragment}`;

// A crown's edge is smoothed with four samples a pixel (grade.js), and a pixel that a leaf card only clips has its middle
// off the card: the leaf picture was then read past the spray's own quarter, which drew dark dots in the sky beside the crown
// "centroid" reads it at a point that lies on the card.
const MAP_UV = 'varying vec2 vMapUv;';
for (const part of ['uv_pars_vertex', 'uv_pars_fragment']) {
  if (!THREE.ShaderChunk[part].includes(MAP_UV)) console.error(`textures: three.js ${part} changed; dots will hang beside the crowns`);
  THREE.ShaderChunk[part] = THREE.ShaderChunk[part].replace(MAP_UV, `#ifdef LEAF_GLOW\n\t\tcentroid ${MAP_UV}\n\t#else\n\t\t${MAP_UV}\n\t#endif`);
}
