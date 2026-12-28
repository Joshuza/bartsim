// The wall pattern of the Fleet of the Future saloon (src/saloonWalls.js) stands where the models and their builder put things.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as THREE from 'three';
import { doorways } from '../src/saloonWalls.js';

const root = new URL('../../', import.meta.url);
const builder = (name) => readFileSync(new URL(`blender/${name}.py`, root), 'utf8');

function carWithDoors(middles) {
  const car = new THREE.Group();
  middles.forEach((z, n) => ['a', 'b'].forEach((leaf, k) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.02, 1.8, 0.8));
    mesh.position.z = -z + (k ? 0.4 : -0.4);
    car.add(Object.assign(mesh, { name: `door_left_${n + 1}${leaf}` }));
  }));
  return car;
}

test('the doorways are read off the door leaves of each car', () => {
  assert.equal(doorways(carWithDoors([5.248, 10.668, 16.088])), 'vec2( 10.668, 5.420 )');
  assert.equal(doorways(carWithDoors([5.24, 10.49, 15.74])), 'vec2( 10.490, 5.250 )');
});

test('a model without those doors gets no pattern', () => assert.equal(doorways(new THREE.Group()), null));

test('the colours are found where the saloon builder keeps them', () => {
  const swatches = [...builder('fotf_saloon_parts').match(/SWATCHES = \{([\s\S]*?)\n\}/)[1].replace(/#.*/g, '').matchAll(/"(\w+)": \(/g)].map((m) => m[1]);
  assert.deepEqual([0, 2, 14, 24].map((n) => swatches[n]), ['wall', 'panel', 'heater', 'surround']);
  assert.match(builder('fotf_saloon_parts'), /"vent": \(0, 808, 512, 904\)/);
});

test('the screws lie on the window frames', () => {
  const layout = builder('fotf_layout');
  assert.match(layout, /PAIR_W, PAIR_GAP = 0\.916, 0\.138/);
  assert.match(layout, /WINDOWS_TO_END_E = \(\(1\.66, 2\.81\), \(2\.875, 4\.11\)\)/);
  assert.match(layout, /WINDOWS_TO_END_D = \(\(1\.62, 2\.76\), \(2\.825, 4\.05\)\)/);
});

test('the pattern is in the shaders, only for materials that ask for it', () => {
  for (const part of ['fog_pars_vertex', 'fog_vertex', 'fog_pars_fragment', 'emissivemap_fragment']) assert.match(THREE.ShaderChunk[part], /#ifdef SALOON_WALLS/);
  assert.match(THREE.ShaderChunk.emissivemap_fragment, /#ifdef SALOON_DOORS/);
  assert.doesNotMatch(THREE.ShaderChunk.emissivemap_fragment, /undefined|NaN/);
});

test('the floor takes its smooth charcoal only where the walls are drawn', () => {
  const at = THREE.ShaderChunk.emissivemap_fragment.indexOf('vec3 speckled');
  assert.ok(at > 0);
  assert.ok(THREE.ShaderChunk.emissivemap_fragment.lastIndexOf('#ifdef SALOON_WALLS', at) > THREE.ShaderChunk.emissivemap_fragment.lastIndexOf('#endif', at));
});
