// What a search engine and a shared link are told about the game: the same name, words and picture everywhere,
// and that it is unofficial.
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
import { test } from 'node:test';
import { SITE, withAddress } from '../scripts/site-address.mjs';
import { FIXED, sitemap } from '../scripts/site-files.mjs';

const read = (path) => readFileSync(new URL(path, import.meta.url));
const page = withAddress(read('../index.html').toString()); // as the build does
const meta = (name) => page.match(new RegExp(`<meta (?:name|property)="${name}" content="([^"]*)"`))?.[1];
const data = JSON.parse(page.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);

test('search engines may list the page, under one address', () => {
  assert.doesNotMatch(page, /noindex/i);
  assert.doesNotMatch(read('../scripts/build-site.mjs').toString(), /noindex/i);
  assert.match(page, /<html lang="en">/);
  assert.ok(page.includes(`<link rel="canonical" href="${SITE}" />`));
  assert.equal(meta('og:url'), SITE);
  assert.equal(data.url, SITE);
  const listed = sitemap(new Date('2026-12-24T12:00:00Z'), ['about/']);
  for (const address of [SITE, `${SITE}about/`]) assert.ok(listed.includes(`<loc>${address}</loc><lastmod>2026-12-24</lastmod>`), address);
});

test('the search result, a shared link and the game data say what it is, that it is free and unofficial', () => {
  assert.equal(meta('og:title'), page.match(/<title>([^<]*)<\/title>/)[1]);
  for (const words of [meta('description'), meta('og:description'), data.description]) {
    assert.match(words, /free fan-made unofficial train simulator/);
    assert.doesNotMatch(words, /[\u2013\u2014]/);
  }
  assert.deepEqual(data['@type'], ['VideoGame', 'WebApplication']); // Google passes over a VideoGame alone
  assert.equal(data.author.name, 'eddyzow');
  assert.match(meta('og:title'), /^BART Simulator: /); // what people search for
  assert.deepEqual([data.name, data.alternateName, meta('og:site_name')], ['BART Simulator', 'bartsim', 'BART Simulator']);
  for (const length of [meta('description').length]) assert.ok(length >= 120 && length <= 200, `${length} characters`);
  assert.equal(data.offers.price, 0);
  assert.equal(data.playMode, 'https://schema.org/SinglePlayer'); // one of schema.org's own values, by its address
});

test('a crawler that comes as a phone reads what the game is', () => {
  const phone = page.slice(page.indexOf('<main id="phone">'), page.indexOf('</main>', page.indexOf('<main id="phone">')));
  assert.match(phone, /bartsim is a free train simulator\./);
  assert.match(phone, /Richmond and Millbrae/);
});

test('the share picture is 1200 x 630 and the icon a small square, and the site ships both', () => {
  const jpeg = read('../../assets/ui/share-train.jpg');
  let at = 2;
  while (![0xc0, 0xc2].includes(jpeg[at + 1])) at += 2 + jpeg.readUInt16BE(at + 2);
  const size = [jpeg.readUInt16BE(at + 7), jpeg.readUInt16BE(at + 5)];
  assert.deepEqual(size, [1200, 630]);
  assert.deepEqual([meta('og:image:width'), meta('og:image:height')].map(Number), size);
  assert.equal(meta('og:image'), `${SITE}ui/share-train.jpg`);
  assert.equal(data.image, meta('og:image'));
  const icon = read('../../assets/ui/icon.png');
  assert.deepEqual([icon.readUInt32BE(16), icon.readUInt32BE(20)], [192, 192]);
  assert.ok(statSync(new URL('../../assets/ui/icon.png', import.meta.url)).size < 10000);
  assert.match(page, /<link rel="icon" type="image\/png" sizes="192x192" href="\/ui\/icon\.png" \/>/);
  for (const file of ['ui/icon.png', 'ui/share-train.jpg']) assert.ok(FIXED.includes(file), file);
});
