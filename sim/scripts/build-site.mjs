// Build the public copy of the sim for GitHub Pages, at the address in site-address.mjs.
//   cd sim && node scripts/build-site.mjs           the site as it is online, ../data/site
//   cd sim && node scripts/build-site.mjs --public  without the sounds of 4 below
//
// The site goes in the bartsimulator repository as docs/, which Pages serves at bartsimulator.com. Search engines may list it.
//
// It differs from `npm run build` in six ways:
// 1. It can live in a folder: Vite's base is that folder, and every file the sim loads goes
//    through src/assetUrl.js, which puts it in front.
// 2. It ships only the files the sim loads, and each model as its optimized copy (written
//    under the model's own name, so the empty optimized.json sends the sim straight to it).
//    GitHub Pages allows 1 GB per site and 100 MB per file; the script stops if either is passed.
//    scripts/site-files.mjs lists the files, and stops the build when one is missing or out of date.
// 3. It ships every sound the game plays. One no train plays is left out, off the credits screen and licences.txt too.
// 4. With --public, it leaves out what is not openly licensed (docs/credits.md, "Not under an open license"):
//    the platform voices rendered by the Lucent engine (no licence granted) and BART's
//    own in-train announcements (a public record, but no licence came with it).
// 5. It has the pages about the game beside it (site-pages.mjs), which load none of it.
// 6. Its pages and scripts open with a note of whose work it is (copyNotice.mjs).
//
// The site is put together in ../data/site.new and takes the place of ../data/site only when it is
// whole, so a build that stops leaves the last good one as it was.
import { constants, copyFileSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { build } from 'vite';
import { withNotice } from './copyNotice.mjs';
import { creditsForScreen, creditsOfShipped, licenceTexts } from './publishing.mjs';
import { BASE, SITE } from './site-address.mjs';
import { brokenLinks, siteFiles, sitemap, withoutNotes } from './site-files.mjs';
import { writePages } from './site-pages.mjs';
import { PICTURES } from './webPictures.mjs';

const SIM = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ASSETS = resolve(SIM, '../assets');
const OUT = resolve(SIM, '../data/site');
const NEW = `${OUT}.new`;
const PAGES_SITE_LIMIT = 1024 ** 3;
const PAGES_FILE_LIMIT = 100 * 1024 ** 2;

/** Put the game's files beside the page. */
function shipFiles({ copies, written }) {
  const target = (path) => {
    mkdirSync(dirname(join(NEW, path)), { recursive: true });
    return join(NEW, path);
  };
  for (const { from, to } of copies) copyFileSync(join(ASSETS, from), target(to), constants.COPYFILE_FICLONE); // on a Mac this takes no room on the disk
  for (const [path, value] of Object.entries(written)) writeFileSync(target(path), value instanceof Uint8Array ? value : JSON.stringify(value));
}

/** The folder in front of the files index.html names (Vite does that only for public files it copies, which it does not here). */
function finishPage() {
  const indexPath = join(NEW, 'index.html');
  const page = withoutNotes(readFileSync(indexPath, 'utf8')).replaceAll('"/ui/', `"${BASE}ui/`);
  writeFileSync(indexPath, page);
  const pages = writePages(NEW);
  writeFileSync(join(NEW, 'sitemap.xml'), sitemap(new Date(), pages));
  if (BASE === '/') { // a domain of its own: Pages reads its name from CNAME, and search engines ask for robots.txt
    writeFileSync(join(NEW, 'CNAME'), `${new URL(SITE).hostname}\n`);
    writeFileSync(join(NEW, 'robots.txt'), `User-agent: *\nAllow: /\n\nSitemap: ${SITE}sitemap.xml\n`);
  }
  writeFileSync(join(NEW, 'version.txt'), String(Math.floor(Date.now() / 1000))); // src/siteVersion.js; a push writes its own
  writeFileSync(join(NEW, '.nojekyll'), ''); // Pages serves the files as they are, without Jekyll
  const broken = brokenLinks(page, NEW, BASE);
  if (broken.length) throw new Error(`index.html names files the site does not have: ${broken.join(', ')}`);
}

/**
 * The credits screen's list and licences.txt, both without the sounds this copy leaves out. Vite has put
 * sim/credits.json among the built files under a name of its own.
 */
function writeCredits() {
  const name = readdirSync(join(NEW, 'assets')).find((file) => /^credits-.*\.json$/.test(file));
  if (!name) throw new Error('the built site has no credits list');
  const readJson = (path) => JSON.parse(readFileSync(path, 'utf8'));
  const path = join(NEW, 'assets', name);
  const clipsIn = (folder) => readJson(join(folder, 'audio/manifest.json')).clips;
  const credits = creditsOfShipped(readJson(path), clipsIn(ASSETS), clipsIn(NEW));
  writeFileSync(path, JSON.stringify(creditsForScreen(credits)));
  writeFileSync(join(NEW, 'licences.txt'), licenceTexts(credits));
}

/** Say whose work this is at the top of every page and script. */
function writeNotices() {
  const pages = readdirSync(NEW, { recursive: true }).filter((name) => /\.(html|js)$/.test(name));
  for (const name of pages) writeFileSync(join(NEW, name), withNotice(readFileSync(join(NEW, name), 'utf8'), extname(name)));
}

/** Stop when the site is larger than GitHub Pages allows. */
function checkLimits(paths) {
  let total = 0;
  for (const path of paths) {
    const bytes = statSync(join(NEW, path)).size;
    total += bytes;
    if (bytes > PAGES_FILE_LIMIT) throw new Error(`${path} is ${(bytes / 1e6).toFixed(0)} MB, over GitHub Pages' 100 MB per file`);
  }
  if (total > PAGES_SITE_LIMIT) throw new Error(`the site is ${(total / 1e6).toFixed(0)} MB, over GitHub Pages' 1 GB per site`);
  console.log(`site: ${paths.length} asset files, ${(total / 1e6).toFixed(0)} MB, in ${OUT}`);
}

async function main(isPublic) {
  const files = siteFiles(ASSETS, { packing: PICTURES, isPublic });
  console.log(`sounds: ${files.sounds.shipped} of ${files.sounds.all} clips shipped`);
  // The page and its code, without the public dir: shipFiles brings only what the sim loads.
  await build({ root: SIM, base: BASE, publicDir: false, logLevel: 'warn', build: { outDir: NEW, emptyOutDir: true } });
  shipFiles(files);
  finishPage();
  writeCredits();
  writeNotices();
  checkLimits([...files.copies.map(({ to }) => to), ...Object.keys(files.written)]);
  rmSync(OUT, { recursive: true, force: true });
  renameSync(NEW, OUT);
}

try {
  // An option spelled wrong stops here: "--pubic" must not build the full copy and call it done.
  const { values } = parseArgs({ options: { public: { type: 'boolean' }, help: { type: 'boolean' } } });
  if (values.help) console.log('node scripts/build-site.mjs [--public]   builds ../data/site; what it does is at the top of this file');
  else await main(Boolean(values.public));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
