// Which addresses the development server fetches from the game's site (scripts/site-assets.mjs).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { assetPath } from '../scripts/site-assets.mjs';

test('models, pictures and tables count as assets, with their query left off', () => {
  assert.equal(assetPath('/sf/track.glb?v=12'), 'sf/track.glb');
  assert.equal(assetPath('/optimized.json'), 'optimized.json');
  assert.equal(assetPath('/ui/stations/12th%20St.webp'), 'ui/stations/12th St.webp');
});

test('the game\'s own code and anything outside the asset folders do not', () => {
  for (const url of ['/', '/src/main.js', '/@vite/client', '/sf/../../package.json', '/sf/%2e%2e/%2e%2e/secret', '/sf/..%5c..%5csecret', '/sf//x', '/sf/.env', '/%E0%A4%A']) assert.equal(assetPath(url), null, url);
});
