/**
 * Take triangles out of a mesh and keep the edges between its colours, for blender/road_vehicle_ready.py.
 *
 *   node blender/thin_mesh.mjs in.json out.json
 *
 * in.json: { positions: [x, y, z, ...], colours: [r, g, b, ...], indices: [...], triangles: how many may be left, locked: [...] }.
 * `locked` are the points that stay where they are, such as the edge of a wheel arch.
 * A point where two colours meet is there once for each, at the same place. out.json: the indices that are left.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { MeshoptSimplifier } from '../sim/node_modules/meshoptimizer/index.js';

const COLOUR_WEIGHT = 0.4; // how much a wrong colour counts beside a wrong shape
const ANY_ERROR = 1;

const [source, target] = process.argv.slice(2);
const { positions, colours, indices, triangles, locked } = JSON.parse(readFileSync(source, 'utf8'));
const stays = new Uint8Array(positions.length / 3);
for (const i of locked) stays[i] = 1;
await MeshoptSimplifier.ready;
const thin = (flags) => MeshoptSimplifier.simplifyWithAttributes(
  new Uint32Array(indices), new Float32Array(positions), 3, new Float32Array(colours), 3, [COLOUR_WEIGHT, COLOUR_WEIGHT, COLOUR_WEIGHT],
  stays, triangles * 3, ANY_ERROR, flags);
// Prune leaves small loose pieces out, which keeps the rest cleaner, but may leave out a body made of many. Permissive lets the edges between colours go too.
const fits = ([left]) => left.length <= triangles * 3 && left.length > triangles * 2;
const best = [['Prune'], [], ['Prune', 'Permissive'], ['Permissive']].map(thin).find(fits);
if (!best) throw new Error(`no way to bring ${indices.length / 3} triangles down to ${triangles}`);
writeFileSync(target, JSON.stringify([...best[0]]));
