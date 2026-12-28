// The plain shadow casters of a group cast as one merged mesh, on a layer only the shadow maps see (sunShadows.js
// oneShadowDraw): El Cerrito Plaza's platforms were about 300 draws a frame in the cascades, one a material.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { BoxGeometry, DoubleSide, Group, Mesh, MeshStandardMaterial, Texture } from 'three';
import { ONE_DRAW, oneShadowDraw } from '../src/sunShadows.js';

const STILL_LAYER = 29;
const MERGED_LAYER = 28;

function caster(material, x = 0) {
  const mesh = new Mesh(new BoxGeometry(1, 1, 1), material);
  mesh.position.x = x;
  mesh.castShadow = true;
  mesh.layers.enable(STILL_LAYER);
  return mesh;
}

test('a group of plain casters casts as one mesh with the same triangles in the same places', async () => {
  const group = new Group();
  const [a, b] = [caster(new MeshStandardMaterial(), 0), caster(new MeshStandardMaterial(), 10)];
  const leaves = caster(new MeshStandardMaterial({ alphaTest: 0.5, map: new Texture() }), 5);
  group.add(a, b, leaves);
  assert.equal(await oneShadowDraw(group), 1, 'two draws become one');
  assert.deepEqual(group.children.find((o) => o.name === 'one shadow draw').userData.castsFor, [a, b]);
  const merged = group.children.find((o) => o.name === 'one shadow draw');
  assert.ok(merged, 'the merged caster is in the group');
  assert.equal(merged.castShadow, true);
  assert.equal(a.castShadow, false);
  assert.equal(b.castShadow, false);
  assert.equal(leaves.castShadow, true, 'a cut-out keeps its own depth material and draw');
  assert.ok(merged.layers.isEnabled(MERGED_LAYER) && merged.layers.isEnabled(STILL_LAYER), 'it casts in the cascades and the far map');
  assert.ok(!merged.layers.isEnabled(0), 'and is not in the picture');
  assert.equal(merged.geometry.index.count, a.geometry.index.count * 2);
  merged.geometry.computeBoundingBox();
  assert.equal(merged.geometry.boundingBox.min.x, -0.5);
  assert.equal(merged.geometry.boundingBox.max.x, 10.5, 'the second box stays where it stood');
});

test('casters with another shadow side, or a group spread too far, keep their own draws', async () => {
  const sides = new Group();
  sides.add(caster(new MeshStandardMaterial()), caster(new MeshStandardMaterial({ side: DoubleSide }), 2));
  assert.equal(await oneShadowDraw(sides), 0);
  const wide = new Group();
  wide.add(caster(new MeshStandardMaterial()), caster(new MeshStandardMaterial(), ONE_DRAW.spreadM + 10));
  assert.equal(await oneShadowDraw(wide), 0);
  assert.ok([...sides.children, ...wide.children].every((o) => o.castShadow));
});

test('the cascades draw the merged casters, and models.js merges after splitting', () => {
  const shadows = readFileSync(new URL('../src/sunShadows.js', import.meta.url), 'utf8');
  assert.match(shadows, /drawSunMaps\(renderer, camera, caster, camera\.layers\.mask \| \(1 << MERGED_LAYER\)/);
  const models = readFileSync(new URL('../src/models.js', import.meta.url), 'utf8');
  const split = models.indexOf('await splitByPlace(root, sliceMs)');
  const merged = models.indexOf('await oneShadowDraw(root, sliceMs);');
  assert.ok(split > 0 && merged > split && merged < models.indexOf('        scene.add(root);'));
});
