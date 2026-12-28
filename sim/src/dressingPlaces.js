// Reads the list of the stations' small things, assets/sf/dressing.json, made by pipeline/place_dressing.py. stationDressing.js
// draws them, and test-models/stationDressing.test.js measures them against the stations' models.
import * as THREE from 'three';

/**
 * Every thing in every station, the platforms of one station together, but for the shadows under the pigeons.
 * @param {{kinds: string[], stations: Record<string, {at: number[], things: number[][]}>}} places dressing.json
 * @param {{stations: Record<string, number[][]>}} [walks] pigeons.json: where each pigeon may walk (pipeline/pigeon_walks.py)
 * @returns {{name: string, at: THREE.Vector3, things: {kind: string, matrix: THREE.Matrix4, walk?: number[]}[]}[]} matrices are
 *   from `at`; a pigeon's walk is [tx, tz, back, ahead], the way along its wall and how far it may go against and along it
 */
export function dressedStations({ kinds, stations }, walks) {
  const found = new Map();
  for (const [key, { at, things }] of Object.entries(stations)) {
    const name = key.replace(/ \((lower level|toward Millbrae|other platform)\)$/, '');
    if (!found.has(name)) found.set(name, { name, at: new THREE.Vector3(...at), things: [] });
    const station = found.get(name);
    const from = new THREE.Vector3(...at).sub(station.at);
    const walkOf = new Map((walks?.stations[key] ?? []).map(([thing, ...walk]) => [thing, walk]));
    things.forEach(([kind, x, y, z, qx, qy, qz, qw, size, tall], k) => {
      // place_dressing.py lays a soft shadow under each thing just after it; a pigeon walks off, so it brings its own (pigeons.js)
      if (kinds[kind] === 'mark_shadow' && /^pigeon/.test(kinds[things[k - 1]?.[0]])) return;
      const matrix = new THREE.Matrix4().compose(new THREE.Vector3(x, y, z).add(from), new THREE.Quaternion(qx, qy, qz, qw).normalize(), new THREE.Vector3(size, size * tall, size));
      station.things.push(walkOf.has(k) ? { kind: kinds[kind], matrix, walk: walkOf.get(k) } : { kind: kinds[kind], matrix });
    });
  }
  return [...found.values()];
}
