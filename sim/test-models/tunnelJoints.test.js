// The construction joints in the pictures of the concrete tunnels are even lines. A joint is narrower than a pixel, and the
// bake drew it as a row of dark dots across the wall. blender/even_joints.py makes it even; a tunnel made from older pictures fails
// here until that has been run on it again.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import sharp from 'sharp';

const TUNNELS = new URL('../../assets/sf/tunnels/', import.meta.url);
const HAS_JOINTS = /^(?!steel).*_skin_(v\d_(baseao|emitao)|normal)$/; // as in blender/even_joints.py: a bore of steel has none
const DOTTED = 2; // a joint is dotted when it changes this many times as much from row to row as the wall does

/** The pictures with joints in a tunnel: [name, bytes]. */
function pictures(file) {
  const glb = readFileSync(new URL(file, TUNNELS));
  const length = glb.readUInt32LE(12);
  const tree = JSON.parse(glb.subarray(20, 20 + length));
  return (tree.images ?? []).filter((image) => HAS_JOINTS.test(image.name)).map((image) => {
    const { byteOffset = 0, byteLength } = tree.bufferViews[image.bufferView];
    return [image.name, glb.subarray(28 + length + byteOffset, 28 + length + byteOffset + byteLength)];
  });
}

/** How many times as much the picture changes from row to row at its joints as it does elsewhere. */
async function roughness(bytes) {
  const { data, info: { width, height } } = await sharp(bytes).greyscale().raw().toBuffer({ resolveWithObject: true });
  const change = new Float64Array(width);
  for (let i = width; i < data.length; i++) change[i % width] += Math.abs(data[i] - data[i - width]) / (height - 1);
  const joints = [width / 4, (3 * width) / 4].flatMap((c) => [change[c - 1], change[c]]);
  return joints.reduce((sum, one) => sum + one, 0) / joints.length / Math.max(change.toSorted()[width / 2], 0.05);
}

test('no tunnel wall has a row of dots for a joint', async () => {
  const seen = new Map(); // many tunnels hold the same pictures: each is measured once
  for (const file of readdirSync(TUNNELS).filter((name) => name.endsWith('.glb') && !name.endsWith('.web.glb'))) {
    for (const [name, bytes] of pictures(file)) {
      const key = createHash('md5').update(bytes).digest('hex');
      if (!seen.has(key)) seen.set(key, { where: `${file} ${name}`, bytes });
    }
  }
  assert.ok(seen.size > 10, 'the concrete tunnels have pictures with joints');
  const rough = await Promise.all([...seen.values()].map(async ({ where, bytes }) => [where, await roughness(bytes)]));
  assert.deepEqual(rough.filter(([, times]) => times > DOTTED).map(([where, times]) => `${where}: ${times.toFixed(1)} times the wall`), []);
});
