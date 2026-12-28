// The photographed skies made ready to show: the file read, and the trip's own photo painted into the background, the light
// it gives and the light under cloud. That is about 150 ms of work, in steps of up to 50 ms, so a worker does it
// (skyPhoto.worker.js): a trip that starts deep underground gets its sky at the first stop, with the ride under way.
// The page fetches the file itself: its fetch gives up a silent line and asks again (steadyFetch.js), a worker's does not.
import * as THREE from 'three';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { DAYLIGHT } from './config.js';

const HORIZON_BAND_ROWS = 4; // the sky's horizon colour is read this many rows above its middle

/** The same sky texture over other pixels. */
function skyCopy(sky, data, height = sky.image.height) {
  const copy = new THREE.DataTexture(data, sky.image.width, height, sky.format, sky.type);
  Object.assign(copy, { mapping: sky.mapping, colorSpace: sky.colorSpace, flipY: sky.flipY, magFilter: sky.magFilter, minFilter: sky.minFilter });
  copy.needsUpdate = true;
  return copy;
}

/**
 * A copy of the photographed sky for the background, its lower half (the photo's ground)
 * painted in the mean colour of its own horizon. The open-air models end about 150 m from the
 * track, and past their edge the outside view otherwise looked down into that dark band, so the
 * models seemed to float in a void. The light from the sky is skyWithoutSun's copy.
 * @param {THREE.DataTexture} sky equirectangular, top row first (HDRLoader sets flipY)
 */
export function hazeBelowHorizon(sky) {
  const { data, width, height } = sky.image;
  const half = data instanceof Uint16Array; // HDRLoader's default half floats
  const read = half ? THREE.DataUtils.fromHalfFloat : (v) => v;
  const horizon = Math.floor(height / 2);
  const band = (horizon - HORIZON_BAND_ROWS) * width * 4; // a row just above the horizon
  const mean = [0, 0, 0];
  for (let x = 0; x < width; x++) for (let c = 0; c < 3; c++) mean[c] += read(data[band + x * 4 + c]) / width;
  const fill = half ? mean.map((v) => THREE.DataUtils.toHalfFloat(v)) : mean;
  const painted = data.slice();
  for (let i = horizon * width * 4; i < painted.length; i += 4) painted.set(fill, i);
  return skyCopy(sky, painted);
}

/**
 * Colour the blue of the background sky in place, leaving cloud and haze alone (DAYLIGHT.skies).
 * @param {THREE.DataTexture} sky a copy the caller owns
 * @param {number[]} tint linear RGB
 */
export function tintSky(sky, tint) {
  const { data } = sky.image;
  const half = data instanceof Uint16Array;
  const read = half ? THREE.DataUtils.fromHalfFloat : (v) => v;
  const store = half ? THREE.DataUtils.toHalfFloat : (v) => v;
  for (let i = 0; i < data.length; i += 4) {
    const blue = Math.min(1, Math.max(0, 1 - read(data[i]) / Math.max(read(data[i + 2]), 1e-6)) * 1.6); // 0 on cloud and haze, 1 in the deep blue
    for (let c = 0; c < 3; c++) data[i + c] = store(read(data[i + c]) * (1 + (tint[c] - 1) * blue));
  }
  return sky;
}

/**
 * A copy of the photographed sky to light the models with: its sun capped at `cap`, because the
 * directional sun gives that light, and its lower half painted as sunlit ground.
 * @param {THREE.DataTexture} sky as hazeBelowHorizon takes it
 * @param {number} cap the most any pixel keeps, linear
 * @param {number[]} ground the ground's light, linear RGB
 */
export function skyWithoutSun(sky, cap = DAYLIGHT.skyLightCap, ground = DAYLIGHT.groundLight, colour = DAYLIGHT.skyLightColour) {
  const { data, width, height } = sky.image;
  const half = data instanceof Uint16Array;
  const store = half ? THREE.DataUtils.toHalfFloat : (v) => v;
  const read = half ? THREE.DataUtils.fromHalfFloat : (v) => v;
  const most = store(cap); // positive half floats sort like the numbers they hold
  const below = ground.map((v) => store(v));
  const horizon = Math.floor(height / 2) * width * 4;
  const painted = data.slice();
  for (let i = 0; i < painted.length; i += 4) {
    if (i >= horizon) {
      for (let c = 0; c < 3; c++) painted[i + c] = below[c];
      continue;
    }
    for (let c = 0; c < 3; c++) painted[i + c] = Math.min(painted[i + c], most);
    const grey = (read(painted[i]) + read(painted[i + 1]) + read(painted[i + 2])) / 3;
    for (let c = 0; c < 3; c++) painted[i + c] = store(grey + (read(painted[i + c]) - grey) * colour);
  }
  return skyCopy(sky, painted);
}

const OVERCAST_ROWS = 64; // the grey sky changes only with height, so a few rows hold it (and 1 MB, not 16)

/**
 * The light under cloud: a grey sky as strong as `clear` over its half above the horizon, and
 * the same ground below. Cloud is three times as bright overhead as at the horizon, the CIE standard
 * overcast sky, L(height) in proportion to (1 + 2 sin height) / 3 (Moon and Spencer 1942, the CIE's
 * sky type 1, ISO 15469:2004). Without it the glossy roofs under a grey sky mirrored the clear day's blue.
 * @param {THREE.DataTexture} clear skyWithoutSun's sky, before its pixels are let go
 */
export function overcastLight(clear) {
  const { data, width, height } = clear.image;
  const half = data instanceof Uint16Array;
  const read = half ? THREE.DataUtils.fromHalfFloat : (v) => v;
  const store = half ? THREE.DataUtils.toHalfFloat : (v) => v;
  const elevation = (row, rows) => (0.5 - (row + 0.5) / rows) * Math.PI;
  let [sum, weight] = [0, 0]; // the clear sky's luminance over the solid angle above the horizon
  for (let row = 0; row < height / 2; row++) {
    const cos = Math.cos(elevation(row, height));
    for (let x = 0; x < width; x++) {
      const i = (row * width + x) * 4;
      sum += (0.2126 * read(data[i]) + 0.7152 * read(data[i + 1]) + 0.0722 * read(data[i + 2])) * cos;
      weight += cos;
    }
  }
  const rows = Math.min(height, OVERCAST_ROWS);
  const grey = new data.constructor(width * rows * 4);
  const ground = data.slice(data.length - 4); // a pixel of the ground, which is all one colour
  for (let row = 0; row < rows; row++) {
    const up = elevation(row, rows);
    const level = store(((sum / weight) * 1.5 * (1 + 2 * Math.sin(up))) / 3); // the mean of (1 + 2 sin) / 3 over the sky is 2 / 3
    for (let x = 0; x < width; x++) grey.set(up > 0 ? [level, level, level, ground[3]] : ground, (row * width + x) * 4);
  }
  return skyCopy(clear, grey, rows);
}

/** A sky texture over half floats, as HDRLoader makes one. */
function skyTexture({ data, width, height }) {
  const sky = new THREE.DataTexture(data, width, height, THREE.RGBAFormat, THREE.HalfFloatType);
  Object.assign(sky, { mapping: THREE.EquirectangularReflectionMapping, colorSpace: THREE.LinearSRGBColorSpace, flipY: true, magFilter: THREE.LinearFilter, minFilter: THREE.LinearFilter });
  sky.needsUpdate = true;
  return sky;
}

/**
 * Read a sky's file and paint it.
 * @param {ArrayBuffer} file
 * @param {number[]} [tint] the trip's own photo is painted with this (tintSky); without it the photo comes as it is
 * @returns {Promise<Record<string, {data: Uint16Array, width: number, height: number}>>} photo, or background, light and grey
 */
export function readSky(file, tint) {
  const photo = skyTexture(new HDRLoader().parse(file));
  if (!tint) return { photo: photo.image };
  const light = skyWithoutSun(photo);
  return { background: tintSky(hazeBelowHorizon(photo), tint).image, light: light.image, grey: overcastLight(light).image };
}

/** readSky in a worker, closed after it: its memory goes with it. Null where the worker itself cannot run. */
function readAside(file, tint) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./skyPhoto.worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data: { images, error } }) => {
      worker.terminate();
      if (error) reject(new Error(error));
      else resolve(images);
    };
    worker.onerror = () => {
      worker.terminate();
      resolve(null);
    };
    worker.postMessage({ file, tint }); // a copy, so the page still has it if the worker cannot run
  });
}

/** Load a sky as textures: see readSky. @param {string} url @param {number[]} [tint] */
export async function loadSkyPhoto(url, tint) {
  const href = new URL(THREE.DefaultLoadingManager.resolveURL(url), globalThis.location?.href).href;
  const response = await fetch(href);
  if (!response.ok) throw new Error(`${href} answered ${response.status}`);
  const file = await response.arrayBuffer();
  const images = (typeof Worker === 'undefined' ? null : await readAside(file, tint)) ?? readSky(file, tint);
  return Object.fromEntries(Object.entries(images).map(([name, image]) => [name, skyTexture(image)]));
}
