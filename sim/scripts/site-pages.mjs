// The pages about the game: about/ and, where visits are counted, privacy/. They are plain pages that load none of
// the game, for people and for search engines. `npm run dev` serves them from the same folders.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { MEASUREMENT_ID } from '../src/analytics.js';
import { withAddress } from './site-address.mjs';
import { withoutNotes } from './site-files.mjs';

const SIM = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const BESIDE = ['pages.css', 'src/ui/fonts/open-sans-latin.woff2', 'src/analytics.js']; // analytics.js as it is, which the phone page asks for too

/** The pages there are, by their folders. */
export const pagesShipped = (id = MEASUREMENT_ID) => (id ? ['about/', 'privacy/'] : ['about/']);

/**
 * Put the pages in the built site.
 * @param {string} folder the built site
 * @returns {string[]} their folders, for the sitemap
 */
export function writePages(folder) {
  const put = (path, write) => {
    mkdirSync(dirname(join(folder, path)), { recursive: true });
    write(join(SIM, path), join(folder, path));
  };
  const pages = pagesShipped();
  for (const page of pages) put(`${page}index.html`, (from, to) => writeFileSync(to, withoutNotes(withAddress(readFileSync(from, 'utf8')))));
  for (const path of BESIDE) put(path, copyFileSync);
  return pages;
}
