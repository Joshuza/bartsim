// Which file of a model the published site ships, and what its optimized.json tells the sim.
// Used by build-site.mjs, and by load-order.mjs to serve a build as the site would.
import { existsSync, statSync } from 'node:fs';
import { join } from 'node:path';

/**
 * A model's file to ship: its optimized copy when that was made from the current file and is the
 * smaller download, else the model itself.
 * @param {string} assets the assets folder
 * @param {string} url the model's path in it
 * @param {object} [copy] its entry in optimized.json
 * @returns {{from: string, bytes: number, stale: boolean}} stale: it has a copy, made from an older file
 */
export function modelFile(assets, url, copy) {
  const { size, mtimeMs } = statSync(join(assets, url));
  const current = Boolean(copy) && existsSync(join(assets, copy.url)) && size === copy.sourceBytes && Math.floor(mtimeMs / 1000) === copy.sourceTime;
  const copyBytes = current ? statSync(join(assets, copy.url)).size : Infinity;
  return copyBytes < size ? { from: copy.url, bytes: copyBytes, stale: false } : { from: url, bytes: size, stale: Boolean(copy) && !current };
}

/**
 * The site's optimized.json. Every model there already is its optimized copy, so it lists none;
 * it gives the models' sizes, for the loading bar.
 */
export function siteIndex(assets, optimized, urls) {
  return {
    about: 'On the published site every model is already its optimized copy, so no copies are listed (scripts/site-index.mjs).',
    files: {},
    sizes: Object.fromEntries(urls.map((url) => [url, modelFile(assets, url, optimized[url]).bytes])),
  };
}
