// Every file the sim loads is named by its path from the site root, such as '/sf/track.glb'.
// The site can also be built to live in a folder (scripts/site-address.mjs says
// where), and there the files sit under that folder. Every fetch and every
// three.js loader goes through assetUrl, so the paths written in the code work in both.
// Vite sets BASE_URL from `base` in vite.config.js; under Node (the tests) it is '/'.
const BASE = import.meta.env?.BASE_URL ?? '/';

/** '/sf/track.glb' becomes '/bartsim/sf/track.glb' in a site built for the folder /bartsim/. Other URLs pass through. */
export const assetUrl = (url) => (typeof url === 'string' && url.startsWith('/') && !url.startsWith(BASE) ? BASE + url.slice(1) : url);
