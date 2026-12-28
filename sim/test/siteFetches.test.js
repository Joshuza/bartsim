// The site can be built to live in a folder (scripts/site-address.mjs), so a file asked for by its bare path is not found there, while
// the dev server, which has no folder, finds it. Every fetch goes through assetUrl, or fetchAsset, which uses it.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const SRC = new URL('../src/', import.meta.url);
const RIGHT_AS_THEY_ARE = {
  'ui/credits.js': 'fetch(CREDITS_URL)', // made from import.meta.url, which knows the folder
  'skyPhoto.js': 'fetch(href)', // loadSkyPhoto has made it the whole address
};
const code = (line) => (/^\s*(\/\/|\/?\*)/.test(line) ? '' : line.replace(/\s\/\/ .*$/, ''));
const bareFetches = (text) => text.split('\n').map(code).flatMap((line) => line.match(/(?<![.\w])fetch\((?!assetUrl\()[^)]*\)?/g) ?? []);

test('a bare fetch is told from one through assetUrl, and from a comment', () => {
  assert.deepEqual(bareFetches("const a = fetch('/people/roofs.json');\n// fetch(url)\n * fetch() that asks again\nfetch(assetUrl(url)); // not fetch(url)\nx.fetch(url)"), ["fetch('/people/roofs.json')"]);
});

test('every file of the site is fetched through assetUrl', () => {
  const found = {};
  for (const name of readdirSync(SRC, { recursive: true }).filter((file) => file.endsWith('.js'))) {
    const bare = bareFetches(readFileSync(new URL(name, SRC), 'utf8'));
    if (bare.length) found[name] = bare.join(' ');
  }
  assert.deepEqual(found, RIGHT_AS_THEY_ARE);
});
