// The aerial through West Oakland has guard posts and wires along its outer edges and a plank walkway between the
// tracks, all in one material (wo_edge_kit), as the film shows (blender/aerial_edge_posts.py). Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SUN_SHADOW } from '../src/sunShadows.js';

const SF = new URL('../../assets/sf/', import.meta.url);

/** The material names used by each stretch (node) of a .glb. */
function stretches(file) {
  const bytes = readFileSync(new URL(file, SF));
  const doc = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)).toString('utf8'));
  return doc.nodes.map((n) => ({ ...n.extras, materials: doc.meshes[n.mesh].primitives.map((p) => doc.materials[p.material].name) }));
}

test('the edge posts and wires run from the ramp to the tunnel into Oakland', () => {
  const all = ['west_oakland.glb', 'aerial_red_s20068.glb', 'aerial_red_s21000.glb'].flatMap(stretches);
  const open = all.filter(({ s0, s1 }) => s1 > 18250 && s0 < 21100);
  assert.ok(open.length >= 10, `${open.length} stretches`);
  for (const { s0, s1, materials } of open) assert.ok(materials.includes('wo_edge_kit'), `from s ${s0} to ${s1}`);
});

test('the posts, wires and walkway are one mesh a stretch and stay out of the sun shadow maps, which kept them cheap', () => {
  for (const { materials } of stretches('west_oakland.glb')) assert.ok(materials.filter((m) => /edge_|walk_/.test(m)).length <= 1, materials.join(' '));
  assert.ok(SUN_SHADOW.tooLow.test('wo_edge_kit'));
});
