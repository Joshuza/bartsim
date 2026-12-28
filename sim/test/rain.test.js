// Falling rain (src/rain.js): none under an open-air station's roof (coverMap.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createRain } from '../src/rain.js';
import { COVER } from '../src/coverMap.js';

test('the streaks read the roof map that the open-air stations share, so none falls under a roof', () => {
  const added = [];
  createRain({ add: (o) => added.push(o) });
  const [streaks] = added;
  for (const name of ['coverMap', 'coverOrigin', 'coverAlong', 'coverAcross', 'coverLevel']) assert.equal(streaks.material.uniforms[name], COVER[name], name);
  assert.match(streaks.material.vertexShader, /underRoof\(p\)/);
  assert.match(streaks.material.vertexShader, /outside = [^;]*\(1\.0 - inHall\(p\)\)/, 'nor in SFO\'s and San Bruno\'s halls');
});
