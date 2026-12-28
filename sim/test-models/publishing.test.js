// What a hosted copy may contain and must carry (scripts/publishing.mjs).
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { isSilenced } from '../src/trains.js';
import { clearedForPublishing, creditsForScreen, creditsOfShipped, forPlayers, licenceTexts } from '../scripts/publishing.mjs';
import { SPOTS } from '../scripts/station-spots.mjs';
import { FIXED, FIXED_MODELS, WRITTEN, brokenLinks, siteFiles, withoutNotes } from '../scripts/site-files.mjs';

const open = { license: 'CC0 1.0', url: 'https://freesound.org/people/someone/sounds/1/' };

test('an openly licensed recording may be published', () => {
  assert.equal(clearedForPublishing({ credit: open }), true);
});

test('a sound with no licence may not be published', () => {
  assert.equal(clearedForPublishing({ credit: { license: 'Proprietary; no license granted', url: 'https://example.org' } }), false);
});

test('only an open licence counts as one, however the terms are worded', () => {
  for (const license of ['All rights reserved', 'CC BY-NC 3.0', 'CC BY-ND 4.0', 'BBC RemArc licence (non-commercial)', '', undefined]) {
    assert.equal(clearedForPublishing({ credit: { license, url: 'https://example.org' } }), false, String(license));
  }
  for (const license of ['CC BY 3.0 (YouTube Creative Commons Attribution)', 'CC BY-SA 4.0', 'CC0 1.0', 'Public domain']) {
    assert.equal(clearedForPublishing({ credit: { license, url: 'https://example.org' } }), true, license);
  }
});

test('a line with one generated name may not be published', () => {
  const spoken = { license: 'Generated', generated: true, url: 'https://elevenlabs.io/text-to-speech' };
  assert.equal(clearedForPublishing({ credit: open, also_credit: [spoken] }), false);
});

test('generated train noise, which is nobody\'s voice, may be published', () => {
  assert.equal(clearedForPublishing({ credit: { license: 'Generated', generated: true, url: 'https://elevenlabs.io/sound-effects' } }), true);
});

test('the credits of a public copy leave out the voices and the BBC sounds left out with it, and nothing else', () => {
  const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
  const credits = read('../credits.json');
  const { clips } = read('../../assets/audio/manifest.json');
  const titles = (list) => list.sections.flatMap(({ blocks }) => blocks.flatMap(({ works }) => works.map(({ title }) => title)));
  const kept = titles(creditsOfShipped(credits, clips, clips.filter(clearedForPublishing)));
  const gone = titles(credits).filter((title) => !kept.includes(title));
  const notBbc = gone.filter((title) => !title.startsWith('BBC Sound Effects')); // the BBC's are for non-commercial use
  assert.equal(notBbc.length, 2, notBbc.join(', '));
  assert.match(notBbc.join(), /Lucent/);
  assert.match(notBbc.join(), /BART's recorded/);
  assert.deepEqual(creditsOfShipped(credits, clips, clips), credits); // localhost plays every sound
});

test('every sound the game plays is in the copy online, the BBC recordings too', () => {
  const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
  const { clips } = read('../../assets/audio/manifest.json');
  const sent = JSON.stringify(creditsForScreen(creditsOfShipped(read('../credits.json'), clips, clips.filter((clip) => !isSilenced(clip)))));
  for (const name of ['BBC Sound Effects', 'Lucent']) assert.ok(sent.includes(name), name);
});

test('the licence file covers every library the sim is built with, and the typeface', () => {
  const { dependencies } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  const text = licenceTexts({ sections: [] });
  for (const name of [...Object.keys(dependencies), 'Open Sans', 'RVO2 Library']) assert.ok(text.includes(`${name}\n\n`), name);
  assert.match(text, /three\.js authors/);
  assert.match(text, /SIL OPEN FONT LICENSE/i);
});

const readJson = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));

// The titles the credited pages gave themselves (pipeline/page_titles.json). Every other title is worded here.
const OWN_TITLES = new Set(Object.values(readJson('../../pipeline/page_titles.json')).map(([title]) => title));

/** The texts with a tracker number in them, such as "#12". A source's own title may hold a "#". */
const withIssueNumber = (texts, ownTitles = OWN_TITLES) => texts.filter((text) => /#\d/.test(text) && !ownTitles.has(text));

test('an issue number is caught in any published text, and a "#" in a source\'s own title is not one', () => {
  const own = ['National Register #96000761: South San Francisco Hillside Sign', 'San Francisco Municipal Airport, United Airlines Hangar #2'];
  assert.deepEqual(withIssueNumber(own), []);
  const ours = ['  Changes: cropped (#12)', '  Used for: the sign, #34', 'Station photos #56', `${own[1]} (#78)`];
  assert.deepEqual(withIssueNumber([...own, ...ours]), ours);
});

test('licences.txt gives every openly licensed work its author, source, licence and changes', () => {
  const credits = readJson('../credits.json');
  const text = licenceTexts(credits);
  const works = credits.sections.flatMap(({ blocks }) => blocks.flatMap((block) => block.works));
  const open = works.filter(({ terms }) => /^(CC|Public domain|ODbL|PDDL|OFL|MIT|Apache)/.test(terms ?? ''));
  assert.ok(open.length > 200);
  for (const { title, author, url, terms, terms_url: address } of open) {
    const at = text.indexOf(`${title}\n  by ${author}\n  ${url}\n  License: ${terms}, ${address}\n`);
    assert.ok(at >= 0, title);
    assert.match(text.slice(at).split('\n\n', 1)[0], /\n {2}Changes: \S/, title);
  }
  for (const { title, author, url } of works) assert.ok(text.includes(`${title}\n  by ${author}\n  ${url}\n`), title);
  const lists = text.slice(0, text.indexOf('License texts\n=')).split('\n').filter((line) => !/^ {2}http/.test(line)).join('\n');
  assert.deepEqual(lists.split('\n').filter((line) => /permission|no licen[cs]e|abandonware|proprietary|public records act|Users\/|data\/|assets\/|blender\/|pipeline\//i.test(line)), []);
  assert.deepEqual(withIssueNumber(lists.split('\n')), []);
  assert.equal(readFileSync(new URL('../../assets/licences.txt', import.meta.url), 'utf8'), text, 'run node scripts/licences.mjs');
});

test('the credits and the sounds as the site sends them give title and author only', () => {
  const { clips } = readJson('../../assets/audio/manifest.json');
  const shipped = clips.filter((clip) => !isSilenced(clip));
  const sent = shipped.map(forPlayers);
  const credits = creditsOfShipped(readJson('../credits.json'), clips, sent);
  assert.deepEqual(credits, creditsOfShipped(readJson('../credits.json'), clips, shipped), 'the same works without the notes');
  const text = JSON.stringify([creditsForScreen(credits), sent]);
  assert.doesNotMatch(text, /licen[cs]e|permission|abandonware|public record|ElevenLabs|"(credit|also_credit|speech_check|terms|changes|uses|prompt)"/i);
  const shown = creditsForScreen(credits).sections.flatMap(({ heading, blocks }) => [heading, ...blocks.flatMap((block) => [block.heading, ...block.works.flatMap(({ title, author, note = '' }) => [title, author, note])])]);
  assert.deepEqual(withIssueNumber([...shown, ...sent.flatMap(({ says = '', words = '' }) => [says, words])]), []);
  assert.match(text, /Lucent Articulator/);
  assert.equal(sent.length, shipped.length);
});

test('the online demo is built with every file the sim asks for by name', () => {
  const src = new URL('../src/', import.meta.url);
  const shipped = new Set([...FIXED, ...FIXED_MODELS, ...WRITTEN]);
  const elsewhere = [
    /^\/sf\/centerline_/, // from each line's directions in ui/routes.js
  ];
  const asked = readdirSync(src, { recursive: true })
    .filter((name) => name.endsWith('.js'))
    .flatMap((name) => readFileSync(new URL(name, src), 'utf8').split('\n'))
    .filter((line) => !/^\s*(\/\/|\/?\*)/.test(line))
    .flatMap((line) => [...line.matchAll(/'(\/[a-z]+\/[\w./-]+\.\w+)'/g)].map(([, path]) => path));
  assert.ok(asked.includes('/people/people.glb'), 'the search finds the names');
  const missing = asked.filter((path) => !elsewhere.some((rule) => rule.test(path)) && !shipped.has(path.slice(1)));
  assert.deepEqual(missing, []);
});

test('the online demo is built with the files the sim names by a code, such as a station picture', () => {
  const src = new URL('../src/', import.meta.url);
  const shipped = [...FIXED, ...FIXED_MODELS, ...WRITTEN];
  const asked = readdirSync(src, { recursive: true })
    .filter((name) => name.endsWith('.js'))
    .flatMap((name) => [...readFileSync(new URL(name, src), 'utf8').matchAll(/`\/(ui\/[^`?]*\$\{[^`?]*\.\w+)[`?]/g)].map(([, path]) => path));
  assert.ok(asked.includes('ui/stations/${code}.avif'), 'the search finds the names');
  const pattern = (path) => new RegExp(`^${path.replace(/\$\{[^}]*\}/g, '*').replace(/\./g, '\\.').replace(/\*/g, '[^/]+')}$`);
  assert.deepEqual(asked.filter((path) => !shipped.some((file) => pattern(path).test(file))), []);
});

test('every station of the Red Line has a picture for the Play screen, and the demo ships them', () => {
  const stopsOf = (name) => JSON.parse(readFileSync(new URL(`../../assets/sf/${name}.json`, import.meta.url), 'utf8')).stations.map((stop) => stop.gtfs_stop_id.split('-')[0]);
  const red = new Set([...stopsOf('centerline_red_millbrae'), ...stopsOf('centerline_red')]); // it turns round at SFO
  assert.deepEqual(Object.keys(SPOTS).sort(), [...red].sort());
  for (const code of red) assert.ok(FIXED.includes(`ui/stations/${code}.avif`), code);
});

const PACKING = 'the way of today';
const LINE = [
  { id: 'red', directions: [{ centerlineUrl: '/sf/line.json' }] },
  { id: 'yellow', building: true, directions: [{ centerlineUrl: '/sf/not_built.json' }] },
];
const clip = (url, license) => ({ url, credit: { license, url: 'https://example.org' } });

/** A small assets folder with one of everything the site needs. */
function smallAssets(t) {
  const folder = mkdtempSync(join(tmpdir(), 'site-files-'));
  t.after(() => rmSync(folder, { recursive: true }));
  const put = (path, content = 'x') => {
    mkdirSync(dirname(join(folder, path)), { recursive: true });
    writeFileSync(join(folder, path), typeof content === 'string' ? content : JSON.stringify(content));
  };
  const files = {};
  const putModel = (url, textures = []) => {
    put(url, 'the whole model');
    put(`${url}.web`, 'small');
    const { size, mtimeMs } = statSync(join(folder, url));
    files[url] = { url: `${url}.web`, sourceBytes: size, sourceTime: Math.floor(mtimeMs / 1000), pictures: PACKING, textures };
  };
  for (const path of FIXED) put(path);
  for (const url of [...FIXED_MODELS, 'landmarks/tower.glb', 'landmarks/tower_far.glb']) putModel(url);
  putModel('sf/track.glb', ['rail.avif']);
  putModel('sf/yellow_track.glb', ['only_yellow.avif']);
  put('textures/rail.avif');
  put('landmarks/landmarks.json', { landmarks: [{ near: 'landmarks/tower.glb', far: 'landmarks/tower_far.glb' }] });
  put('sf/models.json', { models: [{ url: 'sf/track.glb', kind: 'track' }, { url: 'sf/yellow_track.glb', kind: 'track', route: 'yellow' }] });
  put('sf/models.d/track.json', { url: 'sf/track.glb' });
  put('sf/line.json', { continues: { centerline: 'line_2.json' } });
  put('sf/line_2.json', {});
  put('sf/lamps.bin', '');
  put('sf/road_traffic.json', { lanes: [] });
  put('audio/manifest.json', { clips: [clip('audio/open.m4a', 'CC0 1.0'), clip('audio/voice.m4a', 'No license granted'), clip('audio/bbc.m4a', 'BBC RemArc licence (non-commercial)'), { ...clip('audio/operator.m4a', 'CC0 1.0'), voice: 'train', train: 'legacy' }], traction_tones: 'audio/tones.json', indexes: ['data/private'] });
  for (const path of ['audio/open.m4a', 'audio/voice.m4a', 'audio/bbc.m4a', 'audio/operator.m4a', 'audio/tones.json']) put(path);
  put('optimized.json', { files });
  return { folder, put, files, list: (options) => siteFiles(folder, { packing: PACKING, lines: LINE, ...options }) };
}

test('the site gets each model as its small copy, and everything else the trip needs', (t) => {
  const { list } = smallAssets(t);
  const { copies, written } = list();
  const to = copies.map((copy) => copy.to);
  assert.equal(copies.find((copy) => copy.to === 'sf/track.glb').from, 'sf/track.glb.web');
  for (const path of [...FIXED, ...FIXED_MODELS, 'landmarks/tower_far.glb', 'textures/rail.avif', 'audio/tones.json', 'audio/voice.m4a']) assert.ok(to.includes(path), path);
  assert.ok(to.includes('audio/bbc.m4a'), 'the BBC recordings');
  assert.ok(!JSON.stringify([copies, written]).includes('operator.m4a'), 'a voice no train plays');
  assert.deepEqual(written['audio/manifest.json'].clips, [{ url: 'audio/open.m4a' }, { url: 'audio/voice.m4a' }, { url: 'audio/bbc.m4a' }], 'without the notes on their source');
  assert.deepEqual(to.filter((path) => /yellow|not_built/.test(path)), [], 'nothing of a line still being built');
  assert.deepEqual(Object.keys(written), [...WRITTEN, 'sf/line.json', 'sf/line_2.json']);
  assert.equal(written['optimized.json'].sizes['sf/track.glb'], 5);
});

test('the public release leaves out a sound without permission, and its entry in the list', (t) => {
  const { copies, written } = smallAssets(t).list({ isPublic: true });
  assert.ok(!JSON.stringify([copies, written]).includes('voice.m4a'));
  assert.ok(copies.some((copy) => copy.to === 'audio/open.m4a'));
});

test('a build stops, and says why, when something is missing, old or cut short', (t) => {
  const broken = (change, message) => {
    const assets = smallAssets(t);
    change(assets);
    assert.throws(() => assets.list(), message);
  };
  broken(({ folder }) => rmSync(join(folder, 'people/people.glb')), /people\/people\.glb is not there/);
  broken(({ folder }) => rmSync(join(folder, 'textures/rail.avif')), /textures\/rail\.avif is not there/);
  broken(({ folder }) => rmSync(join(folder, 'sf/track.glb.web')), /sf\/track\.glb changed after/);
  broken(({ put }) => put('sf/track.glb', 'a model exported again'), /sf\/track\.glb changed after/);
  broken(({ put }) => put('sf/models.d/station.json', { url: 'sf/station.glb' }), /sf\/station\.glb is in sf\/models\.d but not/);
  broken(({ put }) => put('sf/models.json', { models: [] }), /no track/);
  broken(({ put }) => put('sf/models.json', '{"models": ['), /cannot read assets\/sf\/models\.json/);
  broken(({ put }) => put('map/streets.json', ''), /map\/streets\.json is empty/);
  broken(({ put }) => put('people/people.json', { from: `${homedir()}/people` }), /people\/people\.json names a folder on this computer/);
  broken(({ put, files }) => put('optimized.json', { files: { ...files, 'sf/track.glb': { ...files['sf/track.glb'], pictures: 'another way' } } }), /packed the old way/);
  broken(({ put, files }) => put('optimized.json', { files: { ...files, 'sf/track.glb': undefined } }), /sf\/track\.glb has no optimized copy/);
});

test('a link in index.html to a file the site does not have is found', (t) => {
  const { folder, put } = smallAssets(t);
  put('ui/menu.jpg');
  const page = '<link href="/bartsim/ui/menu.jpg"><script>document.write("<script src=\\"/bartsim/gone.js\\">")</script><img src="/ui/menu.jpg"><a href="https://example.org/">';
  assert.deepEqual(brokenLinks(page, folder, '/bartsim/'), ['/bartsim/gone.js', '/ui/menu.jpg']);
  assert.deepEqual(brokenLinks('<link href="/bartsim/ui/menu.jpg?v=1224"><a href="/bartsim/ui/menu.jpg#top">', folder, '/bartsim/'), [], 'a version mark or an anchor is not part of the name');
  assert.deepEqual(brokenLinks('<link href="/bartsim/ui/gone.jpg?v=1224">', folder, '/bartsim/'), ['/bartsim/ui/gone.jpg'], 'a missing file is found behind its version mark');
});

test("the built page leaves index.html's working notes out and keeps every tag", () => {
  const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const built = withoutNotes(page);
  assert.ok(!/<!--|-->/.test(built));
  const tags = (html) => html.replace(/<!--[^]*?-->/g, '').match(/<[a-z][^>]*>/g);
  assert.deepEqual(tags(built), tags(page));
});

test('the online copy has every layer of the weather sound, each in two or more recordings, and credited', () => {
  const { clips } = JSON.parse(readFileSync(new URL('../../assets/audio/manifest.json', import.meta.url), 'utf8'));
  const layers = ['rain bed_light', 'rain bed_heavy', 'rain roof_light', 'rain roof_heavy', 'rain screen', 'rain gust_in', 'rain gust_out',
    'rain canopy', 'rain drip', 'wiper sweep', 'wiper turn', 'wiper squeak', 'thunder near', 'thunder far'];
  for (const layer of layers) {
    const ofIt = clips.filter(({ role, variant }) => `${role} ${variant ?? ''}` === layer);
    assert.ok(ofIt.length >= 2, `${layer}: ${ofIt.length}`);
    for (const { credit } of ofIt) assert.ok(credit.title && credit.author && credit.url, `${layer} is credited by title and author`);
  }
  const carRoof = clips.filter(({ credit }) => /Peugeot|SoundAction/.test(credit.title));
  assert.deepEqual(carRoof, [], 'not the car-roof rain or the unrealistic car wiper');
});
