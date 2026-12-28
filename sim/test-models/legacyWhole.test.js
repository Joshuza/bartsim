// The web copies of the older cars keep every face of the saloon: a cut that took faces out of them left slits at the windows.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const saloonTriangles = (file) => {
  const glb = readFileSync(new URL(`../../assets/train/${file}`, import.meta.url));
  const doc = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)));
  const parts = doc.meshes.flatMap((mesh) => mesh.primitives);
  return parts.filter((part) => doc.materials[part.material]?.name === 'legacy_saloon_lit_saloon_body')
    .reduce((sum, part) => sum + doc.accessors[part.indices].count / 3, 0);
};

for (const car of ['a', 'b', 'c']) {
  test(`the ${car.toUpperCase()} car's web copy has every face of the saloon`, () => {
    const whole = saloonTriangles(`legacy_${car}_car.glb`);
    assert.ok(whole > 10000, `the saloon is in the full model (${whole} triangles)`);
    assert.equal(saloonTriangles(`legacy_${car}_car.web.glb`), whole);
  });
}
