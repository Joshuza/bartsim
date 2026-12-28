// Where the game is online. This is the one place that says so: the page's tags, the sitemap, the folder the files are
// asked from and the scripts in data/ that put it online all follow it.
//   node scripts/build-site.mjs                                      for ONLINE below
//   SITE=https://example.com/ node scripts/build-site.mjs      for another address
// To move for good, change ONLINE.
import { pathToFileURL } from 'node:url';

const ONLINE = 'https://bartsimulator.com/';

/** An address as the pages write it: https, no query, and a slash at the end. */
export function siteAddress(text) {
  const { protocol, origin, pathname, search, hash } = new URL(text);
  if (protocol !== 'https:' || search || hash) throw new Error(`SITE is ${text}; it has to look like https://example.com/`);
  return `${origin}${pathname.replace(/\/*$/, '/')}`;
}

export const SITE = siteAddress(process.env.SITE || ONLINE);
/** The site's folder on its server: '/' for a domain of its own, '/bartsim/' at https://example.com/bartsim/. */
export const BASE = new URL(SITE).pathname;

/** A page with the address written in: %SITE% is the whole of it and %BASE% the folder. */
export const withAddress = (page, base = BASE) => page.replaceAll('%SITE%', SITE).replaceAll('%BASE%', base);

/** For vite.config.js, in development and in a build alike. */
export const addressInPages = () => {
  let base = BASE;
  return {
    name: 'site-address',
    configResolved(config) {
      base = config.base;
    },
    transformIndexHtml: { order: 'pre', handler: (page) => withAddress(page, base) },
  };
};

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) console.log(SITE);
