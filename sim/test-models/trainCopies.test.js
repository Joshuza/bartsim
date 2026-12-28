// The web copy of every car, which is what players load, has all that its full model has. The cab once lost the handset's keypad and a sign.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const folder = new URL('../../assets/train/', import.meta.url);
const TEXTURES = ['baseColorTexture', 'metallicRoughnessTexture', 'emissiveTexture', 'normalTexture', 'occlusionTexture'];
const picture = (texture) => texture.source ?? Object.values(texture.extensions ?? {})[0]?.source;

/** For each object of a glb that is drawn: its materials, each with its triangles and the pictures it reads. */
function drawn(file) {
  const glb = readFileSync(new URL(file, folder));
  const doc = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)));
  const pictures = (material) => TEXTURES.filter((name) => {
    const slot = material[name] ?? material.pbrMetallicRoughness?.[name];
    return slot && doc.images[picture(doc.textures[slot.index])];
  });
  const objects = {};
  const visit = (index, owner) => {
    const node = doc.nodes[index];
    const name = node.name || owner; // the packing may hang a mesh on a nameless node under its object
    for (const part of doc.meshes[node.mesh]?.primitives ?? []) {
      const material = doc.materials[part.material];
      const seen = ((objects[name] ??= {})[material.name] ??= { triangles: 0, pictures: pictures(material) });
      seen.triangles += doc.accessors[part.indices].count / 3;
    }
    for (const child of node.children ?? []) visit(child, name);
  };
  for (const root of doc.scenes[doc.scene ?? 0].nodes) visit(root, '');
  return objects;
}

const cars = readdirSync(folder).filter((name) => name.endsWith('.glb') && !name.endsWith('.web.glb'));

test('both fleets are here', () => assert.ok(cars.length >= 5, cars.join(', ')));

for (const car of cars) {
  test(`the web copy of ${car} has every mesh, face and picture of its model`, () => {
    assert.deepEqual(drawn(car.replace('.glb', '.web.glb')), drawn(car));
  });
}
