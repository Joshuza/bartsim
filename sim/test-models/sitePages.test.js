// The pages about the game (about/, privacy/): plain, whole, true to the game, and clear that BART did not make it.
import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { FIXED } from '../scripts/site-files.mjs';
import { SITE, siteAddress } from '../scripts/site-address.mjs';
import { pagesShipped, writePages } from '../scripts/site-pages.mjs';
import { CAR_COUNTS } from '../src/config.js';
import { shortName } from '../src/ui/mapGeometry.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const [game, about, privacy] = [read('../index.html'), read('../about/index.html'), read('../privacy/index.html')];
const words = (page) => page.replace(/<!--[^]*?-->|<(script|style)[^]*?<\/\1>|<[^>]+>/g, ' ').replace(/&middot;|\s+/g, ' ');

test('each page has a title and a description that fit in a search result, one h1 and its own address', () => {
  for (const [page, address] of [[about, 'about/'], [privacy, 'privacy/']]) {
    const [title, description] = [page.match(/<title>([^<]*)</)[1], page.match(/name="description" content="([^"]*)"/)[1]];
    assert.ok(title.length <= 60, title);
    assert.ok(description.length >= 100 && description.length <= 160, `${description.length}: ${description}`);
    assert.equal(page.match(/<h1/g).length, 1);
    assert.ok(page.includes(`<link rel="canonical" href="%SITE%${address}" />`));
    assert.match(page, /<html lang="en">/);
    if (page.includes('og:image"')) assert.match(page, /property="og:image:alt" content="[^"]{20,}"/);
    assert.doesNotMatch(words(page) + title + description, /[\u2013\u2014]/);
  }
});

test('the about page says who made the game, and in full that BART did not', () => {
  assert.match(about, /<h1>BART Simulator<\/h1>/);
  assert.ok(words(about).includes('An independent, non-commercial fan project. Not affiliated with, endorsed by, or connected to BART. All BART trademarks remain the property of San Francisco Bay Area Rapid Transit District.'));
  assert.match(about, /<a href="https:\/\/eddyzow\.net">@eddyzow<\/a>/);
});

test('its stations, train lengths and keys are the game\'s', () => {
  const listed = [...about.match(/<ol class="stations">([^]*?)<\/ol>/)[1].matchAll(/<li>([^<]*)</g)].map((m) => m[1]);
  const stationsOf = (file) => JSON.parse(read(`../../assets/sf/${file}.json`)).stations.map(({ name }) => shortName(name));
  const line = [...stationsOf('centerline_red_millbrae'), ...stationsOf('centerline_red').slice(1)].reverse();
  assert.deepEqual(listed, line);
  assert.ok(about.includes(`The ${line.length} stations`));
  assert.ok(about.includes(`from ${CAR_COUNTS.min} to ${CAR_COUNTS.max} cars`));
  for (const key of ['X', 'O', 'W', 'S', 'T', 'Q', 'V']) assert.match(read('../src/ui/input.js'), new RegExp(`Key${key}\\b`), key);
});

test('it claims no more about the real Red Line than BART has published', () => {
  assert.ok(words(about).includes('takes about an hour and a quarter')); // BART's GTFS feed: 74 and 77 minutes
  assert.ok(words(about).includes('Nearly all the announcements on board')); // a few lines are not recordings
  assert.doesNotMatch(words(about), /[Ee]very source is listed/);
  assert.doesNotMatch(words(about), /operators change ends/); // who takes the train out of SFO is not published
});

test('its pictures say what they show, keep their room while they load, and are shipped', () => {
  const pictures = [...about.matchAll(/<img src="\.\.\/([^"]+)" width="(\d+)" height="(\d+)"[^>]* alt="([^"]{20,})"/g)];
  assert.equal(pictures.length, about.match(/<img /g).length);
  assert.ok(pictures.length >= 4 && pictures.length <= 6);
  for (const [, file] of pictures) assert.ok(FIXED.includes(file) && statSync(new URL(`../../assets/${file}`, import.meta.url)).size < 250_000, file);
});

test('the privacy page names everything the game counts', () => {
  const said = words(privacy);
  for (const what of ['station', 'direction', 'train', 'driving mode', 'graphics quality', 'number of stops', 'minutes', 'error', 'load', 'Google Analytics', 'Do Not Track', 'Global Privacy Control', '_ga']) assert.ok(said.includes(what), what);
});

test('the menu and the phone page lead to the about page, and the pages back to the game', () => {
  const part = (start, end) => game.slice(game.indexOf(start), game.indexOf(end, game.indexOf(start)));
  assert.match(part('<p class="home-note">', '</p>'), /<a href="about\/">About the game<\/a>/);
  assert.match(part('<main id="phone">', '</main>'), /<a href="about\/">About the game<\/a>/);
  for (const page of [about, privacy]) assert.match(page, /<a (class="play" )?href="\.\.\/">Play the game<\/a>/);
});

test('the build puts the pages in place with the address written in, and privacy only where visits are counted', () => {
  assert.deepEqual([pagesShipped(''), pagesShipped('G-TEST123456')], [['about/'], ['about/', 'privacy/']]);
  const folder = mkdtempSync(join(tmpdir(), 'pages-'));
  try {
    const pages = writePages(folder);
    assert.deepEqual(pages, pagesShipped());
    const built = readFileSync(join(folder, 'about/index.html'), 'utf8');
    assert.ok(built.includes(`<link rel="canonical" href="${SITE}about/" />`));
    assert.doesNotMatch(built, /%SITE%|%BASE%|<!--/);
    for (const file of ['pages.css', 'src/ui/fonts/open-sans-latin.woff2', 'src/analytics.js']) assert.ok(existsSync(join(folder, file)), file);
  } finally {
    rmSync(folder, { recursive: true });
  }
});

test('an address for the site is https and ends in a slash', () => {
  assert.equal(siteAddress('https://example.com'), 'https://example.com/');
  assert.equal(siteAddress('https://eddyzow.net/bartsim'), 'https://eddyzow.net/bartsim/');
  for (const wrong of ['http://example.com/', 'https://example.com/?a=1', 'example.com']) assert.throws(() => siteAddress(wrong));
});
