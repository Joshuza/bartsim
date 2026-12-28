// Every station model has a solid body under its platform floor, down to the trackbed, so no camera
// sees through the floor or under it (a thin sheet over open air is a fault).
// pipeline/platform_body.py adds the node to a finished model; a station rebuilt without it fails here.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { readGlb } from '../scripts/clearance.mjs';

const ASSETS = new URL('../../assets/', import.meta.url);
const LIST = new URL('sf/models.json', ASSETS);
const isStation = (url) => url.startsWith('sf/stations/') && !url.endsWith('_concourse.glb'); // SFO's terminal end has no platform

test('every station model has a platform body', { skip: !existsSync(LIST) && 'no model list' }, () => {
  const listed = JSON.parse(readFileSync(LIST)).models ?? [];
  const stations = [...new Set(listed.map((m) => m.url).filter(isStation))];
  assert.ok(stations.length >= 24, `only ${stations.length} station models listed`);
  const missing = stations.filter((url) => !readGlb(new URL(url, ASSETS)).json.nodes.some((n) => n.name === 'platform_body'));
  assert.deepEqual(missing, [], 'run pipeline/platform_body.py NAME on these after installing them');
});

test('every platform body has the concrete face finish, not a flat colour', { skip: !existsSync(LIST) && 'no model list' }, () => {
  const listed = JSON.parse(readFileSync(LIST)).models ?? [];
  const stations = [...new Set(listed.map((m) => m.url).filter(isStation))];
  const flat = stations.filter((url) => {
    const { json } = readGlb(new URL(url, ASSETS));
    return json.nodes.filter((n) => n.name === 'platform_body').some((n) => {
      const part = json.meshes[n.mesh].primitives[0];
      const picture = json.materials[part.material].pbrMetallicRoughness?.baseColorTexture;
      return !picture || !('TEXCOORD_0' in part.attributes) || !('COLOR_0' in part.attributes);
    });
  });
  assert.deepEqual(flat, [], 'run pipeline/platform_body.py NAME on these again: it takes the old body out and builds the finished one');
});
