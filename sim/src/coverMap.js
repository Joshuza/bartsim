/**
 * How much of the open sky a point at an open-air station does not see: the shade under a deck or canopy loses the
 * sky's blue and takes the warm light the sunlit ground round it throws in (placeLight.js SKY_COVER). The station models
 * carry no baked cover, so each station has a small map cast from its model (assets/people/roofs.json),
 * over both platforms and the tracks between, laid flat in the world: in each cell, how
 * much of it a roof covers (blurred, so the roof's edge reads about half) and how high the roof's underside is over the
 * platform floor. Only points between a little under the floor and that underside take it, so the roof's top and
 * anything above it stay in the open; each point reads the map a little out along its own facing, so the deck's outer
 * side, facing away from the roof, does too. One map at a time, the nearest station's.
 */
import * as THREE from 'three';
import { fetchAsset } from './fetchAsset.js';

export const COVER_SHAPE = {
  peak: 0.4, // the most a point deep under a roof is covered: it still sees sky past the roof's sides. With bounce 1.0
  // the sky's blue goes and the platform keeps its light: floors 92 to 112% of what they were without it at del Norte, Plaza and West Oakland; at 0.65 they went 10 to 25% darker
  bounce: 1.0, // how much the sunlit ground round throws in under it (placeLight.js COVER_BOUNCE)
  grey: 1, // how far that light's colour goes from the ground's toward a grey of its brightness: the deck's shade reads neutral
  lookM: 1.0, // how far out along its facing a point reads the map
  belowM: 1.5, // points this far under the platform floor still take it: the trackbed beside it
  overM: 0.15, // and this far over the roof's underside: the underside itself
};
const ROOFS_URL = '/people/roofs.json';
const NEAR_M = 400; // how far from a station's middle its map is in use

// Shared by every material that reads the map (useCoverMap): writing here reaches them all.
export const COVER = {
  coverMap: { value: null }, // r: the share covered, g: the roof's underside over the floor, in roofs.json's under_step
  coverOrigin: { value: new THREE.Vector2() },
  coverAlong: { value: new THREE.Vector2() }, // a world offset (x, z) dotted with this gives the map's u, 0 to 1 along the track
  coverAcross: { value: new THREE.Vector2() }, // and with this its v, 0 to 1 across
  coverLevel: { value: new THREE.Vector4(0, 0, 0, 0) }, // the floor's height at u 0 and its rise to u 1, the under_step, and 1 while a map is in use
  // the most a point is covered (COVER_SHAPE.peak), how much the sunlit ground round throws in (placeLight.js COVER_BOUNCE), and how far
  // that light's colour goes from the ground's toward a grey of its brightness
  coverTune: { value: new THREE.Vector4(COVER_SHAPE.peak, COVER_SHAPE.bounce, COVER_SHAPE.grey, 0) },
};

/** A base64 string's bytes. */
const bytesOf = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

/**
 * The map's picture: two bytes a cell, the share covered and the roof's height, row by row of v.
 * @param {{ ns: number, nl: number, cover: string, under: string }} entry a station of roofs.json
 */
export function coverPicture({ ns, nl, cover, under }) {
  const parts = [cover, under].map(bytesOf);
  if (parts.some((part) => part.length !== ns * nl)) throw new Error(`${ROOFS_URL}: a map of ${ns} x ${nl} cells holds ${parts.map((part) => part.length).join(' and ')}`);
  const cells = new Uint8Array(2 * ns * nl);
  parts.forEach((part, i) => part.forEach((byte, k) => { cells[2 * k + i] = byte; }));
  const picture = new THREE.DataTexture(cells, ns, nl, THREE.RGFormat, THREE.UnsignedByteType);
  picture.magFilter = picture.minFilter = THREE.LinearFilter;
  picture.needsUpdate = true;
  return picture;
}

/** The station whose map is in use at this place, or null. @param {Record<string, { centre: number[] }>} stations */
export function nearestRoof(stations, [x, , z]) {
  let best = null, bestM = NEAR_M;
  for (const [name, entry] of Object.entries(stations)) {
    const m = Math.hypot(entry.centre[0] - x, entry.centre[1] - z);
    if (m < bestM) [best, bestM] = [name, m];
  }
  return best;
}

/** Mark materials to read the map, sharing COVER's uniforms. @param {Iterable<THREE.Material>} materials */
export function useCoverMap(materials) {
  for (const material of materials) {
    if (material.defines?.COVER_MAP !== undefined) continue;
    material.defines = { ...material.defines, SKY_COVER: '', COVER_MAP: '' };
    const before = material.onBeforeCompile;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      Object.assign(shader.uniforms, COVER);
    };
    material.needsUpdate = true;
  }
}

/**
 * Keep the nearest station's map in COVER.
 * @param {{ at(s: number): number[] }} track
 * @param {(url: string) => Promise<object>} [load] reads roofs.json
 */
export function createCoverMap(track, load = (url) => fetchAsset(url).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${url}: ${r.status}`))))) {
  let roofs = null;
  let shown = null;
  load(ROOFS_URL).then((data) => { roofs = data; }, (error) => console.warn(`coverMap: no roofs, so no sky cover (${error.message})`));
  return {
    /** @param {number} s the train's place along the track */
    update(s) {
      if (!roofs) return;
      const near = nearestRoof(roofs.stations, track.at(s));
      if (near === shown) return;
      COVER.coverMap.value?.dispose();
      COVER.coverMap.value = null;
      COVER.coverLevel.value.w = 0; // nothing takes the map
      shown = near;
      if (!near) return;
      const entry = roofs.stations[near];
      COVER.coverMap.value = coverPicture(entry);
      COVER.coverOrigin.value.fromArray(entry.origin);
      COVER.coverAlong.value.fromArray(entry.along);
      COVER.coverAcross.value.fromArray(entry.across);
      COVER.coverLevel.value.set(...entry.floor, roofs.under_step, 1);
    },
  };
}
