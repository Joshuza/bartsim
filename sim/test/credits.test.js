// Tests for the credits screen's list (src/ui/credits.js) and the file it reads, which
// pipeline/build_credits.py writes. Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { creditElements } from '../src/ui/credits.js';

const credits = JSON.parse(readFileSync(new URL('../credits.json', import.meta.url), 'utf8'));
const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');

/** Just enough of a page to build the list and read it back as text. */
globalThis.document = {
  createElement: (tag) => ({
    tag,
    parts: [],
    append(...parts) {
      this.parts.push(...parts);
    },
  }),
};
const textOf = (node) => (typeof node === 'string' ? node : (node.textContent ?? node.parts.map(textOf).join('')));


test('the credits come in five parts, each with something in it', () => {
  assert.deepEqual(
    credits.sections.map((section) => section.heading),
    ['Data', 'Films and photos', 'Sounds', 'Typefaces', 'Software'],
  );
  for (const section of credits.sections) assert.ok(section.blocks.length && section.blocks.every((block) => block.works.length), section.heading);
});

test('every work names its title, its author and a web address', () => {
  for (const work of credits.sections.flatMap((section) => section.blocks).flatMap((block) => block.works)) {
    assert.ok(work.title && work.author, JSON.stringify(work));
    assert.match(work.url, /^https?:\/\//, work.title);
  }
});

test('no film is listed by its bare address, and the cab films name BART', () => {
  const works = credits.sections.flatMap((section) => section.blocks).flatMap((block) => block.works);
  assert.deepEqual(works.filter((work) => work.title === 'watch' || work.author === 'youtube.com'), []);
  assert.equal(works.filter((work) => work.title.startsWith('BART Cab Cam: Red Line')).length, 2);
  const unnamed = works.filter((work) => work.url.includes('commons.wikimedia.org/wiki/File:') && /wikimedia/i.test(work.author));
  assert.deepEqual(unnamed, [], 'a photo names its photographer');
});

test('no page is listed by its address: its publisher has a name, and a work is listed once in its block', () => {
  const blocks = credits.sections.flatMap((section) => section.blocks);
  const works = blocks.flatMap((block) => block.works);
  assert.deepEqual(works.filter(({ author }) => /^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(author)).map(({ url }) => url), []);
  const twice = blocks.flatMap((block) => block.works.filter((work, k) => block.works.findIndex(({ url, title }) => url === work.url && title === work.title) !== k));
  assert.deepEqual(twice, []);
});

test('the ground heights of the USGS are one entry', () => {
  const works = credits.sections.flatMap((section) => section.blocks).flatMap((block) => block.works);
  const heights = works.filter(({ url }) => /3DEPElevation|3d-elevation-program/.test(url));
  assert.deepEqual(heights.map(({ title, author }) => [title, author]), [['USGS 3D Elevation Program', 'U.S. Geological Survey']]);
});

test('Tunnel Vision is one film in the list of films', () => {
  const films = credits.sections.flatMap((section) => section.blocks).find((block) => block.heading === 'Films');
  assert.equal(films.works.filter((film) => film.author.includes('Vincent Woo')).length, 1);
  assert.ok(films.works.length > 3);
});

test('one line above the works says films and photos were reference only, and no sound is cut from Tunnel Vision', () => {
  const films = credits.sections.flatMap((section) => section.blocks).find((block) => block.heading === 'Films');
  for (const film of films.works) {
    assert.equal(film.note, undefined, film.title);
  }
  for (const place of PARTS) {
    assert.doesNotMatch(place, /only watched/i);
    const at = place.indexOf('All films and photos were viewed and used as reference only, and none were copied directly into the game');
    assert.ok(at > 0 && at < place.indexOf('<ul>'), 'the line comes before the first credit');
  }
  const { clips } = JSON.parse(readFileSync(new URL('../../assets/audio/manifest.json', import.meta.url), 'utf8'));
  const authors = clips.flatMap(({ credit, also_credit: others = [] }) => [credit, ...others]).map(({ author }) => author);
  assert.ok(!authors.includes('Vincent Woo'));
  assert.ok(clips.some(({ role }) => role === 'body'), 'the drone in the tunnels');
});

test('sounds made for this game need no credit', () => {
  const markdown = readFileSync(new URL('../../docs/credits.md', import.meta.url), 'utf8');
  for (const text of [JSON.stringify(credits), markdown, page]) assert.ok(!/ElevenLabs/i.test(text));
});

test('a work is one line, its title by its author, and nothing else', () => {
  const works = [
    { title: 'A map', author: 'Ann', url: 'https://a.example', terms: 'CC0', terms_url: 'https://c.example', changes: ['cropped'] },
    { title: 'A film', author: 'Bo', url: 'https://b.example' },
  ];
  const [heading, block, list] = creditElements({ sections: [{ heading: 'Data', blocks: [{ heading: 'Maps', changes: 'cropped', works }] }] });
  assert.equal(heading.tag, 'h3');
  assert.equal(textOf(block), 'Maps');
  assert.deepEqual(list.parts.map(textOf), ['A map by Ann', 'A film by Bo']);
  assert.equal(list.parts[0].parts[0].href, 'https://a.example');
});

const part = (start, end) => page.slice(page.indexOf(start), page.indexOf(end, page.indexOf(start)));
const PARTS = [part('<section id="credits"', '</section>'), part('<main id="phone"', '</main>')];
const REMARK = /permission|no licen|without credit|abandonware|proprietary|public records act/i;
const LICENCE_NAME = /\bCC[ -]?(BY|0)|\bODbL|Open Database Licen|\bOFL\b|Open Font Licen|\bMIT\b|\bApache\b|RemArc|Public domain/i;

test('the credits screen gives titles and authors only; licences are in docs/credits.md', () => {
  const lines = creditElements(credits).map(textOf);
  for (const text of [...lines, ...PARTS]) {
    assert.doesNotMatch(text, REMARK);
    assert.doesNotMatch(text, LICENCE_NAME);
  }
  for (const text of PARTS) {
    assert.match(text, /is an independent, non-commercial student tribute project created for Bay Area transit fans\. It is not affiliated with, sponsored by, or endorsed by the San Francisco Bay Area Rapid Transit District \(BART\)\./);
    assert.match(text, /© <a href="https:\/\/www\.openstreetmap\.org\/copyright"[^>]*>OpenStreetMap contributors<\/a>/);
    assert.match(text, /<a href="licences\.txt"[^>]*>Licenses and notices<\/a>/);
    assert.doesNotMatch(text, /makes no money/);
  }
  assert.doesNotMatch(PARTS[0], /mocap\.cs\.cmu\.edu/); // the people and their motion are Microsoft Rocketbox's since
});
