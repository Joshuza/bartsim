// How much room there is round points near the track: the distance from each to the nearest triangle of any model.
// For camera-room.mjs, which checks where the Outside camera stands.
import { readFileSync } from 'node:fs';
import * as THREE from 'three';
import { eachTriangle, readGlb } from './clearance.mjs';

export const ASSETS = new URL('../../assets/', import.meta.url);
export const json = async (url) => JSON.parse(readFileSync(new URL(url.replace(/^\//, ''), ASSETS)));
const CELL_M = 1.5;
const cellOf = (x, y, z) => ((x + 32768) * 65536 + z + 32768) * 256 + y + 128; // 49 km each way, 190 m up and down

/**
 * @param {Float32Array | number[]} at x, y, z of each point, in the world
 * @param {number} reachM things farther off than this are not measured
 * @param {number} [enoughM] a point with less room than this is not measured further
 * @returns {Promise<{room: Float32Array, what: (i: number) => string}>} the metres free, and what is nearest
 */
export async function roomRound(at, reachM, enoughM = 0) {
  const n = at.length / 3;
  const room = new Float32Array(n).fill(reachM);
  const nearestName = new Int32Array(n);
  const names = [''];
  const cells = new Map();
  for (let i = 0; i < n; i++) {
    const key = cellOf(...[0, 1, 2].map((k) => Math.floor(at[3 * i + k] / CELL_M)));
    if (cells.has(key)) cells.get(key).push(i);
    else cells.set(key, [i]);
  }
  const triangle = new THREE.Triangle();
  const eye = new THREE.Vector3();
  const nearest = new THREE.Vector3();
  const low = [0, 0, 0];
  const high = [0, 0, 0];
  const index = await json('sf/models.json');
  for (const { url } of index.models.filter((m) => m.kind !== 'terrain' && !m.url.includes('far_') && (!m.route || m.route === 'red'))) {
    const file = url.split('/').pop();
    eachTriangle(readGlb(new URL(url, ASSETS)), (a, b, c, name) => {
      for (let k = 0; k < 3; k++) {
        low[k] = Math.min(a[k], b[k], c[k]) - reachM;
        high[k] = Math.max(a[k], b[k], c[k]) + reachM;
      }
      triangle.a.fromArray(a);
      triangle.b.fromArray(b);
      triangle.c.fromArray(c);
      const [x0, y0, z0] = low.map((v) => Math.floor(v / CELL_M));
      const [x1, y1, z1] = high.map((v) => Math.floor(v / CELL_M));
      for (let x = x0; x <= x1; x++) for (let z = z0; z <= z1; z++) for (let y = y0; y <= y1; y++) {
        const here = cells.get(cellOf(x, y, z));
        if (!here) continue;
        for (let k = here.length - 1; k >= 0; k--) {
          const i = here[k];
          eye.set(at[3 * i], at[3 * i + 1], at[3 * i + 2]);
          const m = triangle.closestPointToPoint(eye, nearest).distanceTo(eye);
          if (m >= room[i]) continue;
          room[i] = m;
          if (names.at(-1) !== `${file} ${name}`) names.push(`${file} ${name}`);
          nearestName[i] = names.length - 1;
          if (m < enoughM) { // it needs no more measuring
            here[k] = here.at(-1);
            here.pop();
          }
        }
      }
    }, { instanced: true });
  }
  return { room, what: (i) => names[nearestName[i]] };
}
