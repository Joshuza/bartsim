// The 3D models, pictures and tables are too large for the repository. In development, a file that is missing from ../assets
// comes from the game's own site the first time it is asked for and is kept in ../assets from then on.
// Used by vite.config.js. Set SITE_ASSETS=off to work with local files alone.
import { existsSync } from 'node:fs';
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import { dirname, extname, join } from 'node:path';
import { SITE } from './site-address.mjs';

const ASSET = /^(?:optimized\.json$|(?:audio|grade|landmarks|map|people|sf|sky|textures|train|ui)\/)/;
const TYPES = { '.json': 'application/json', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.avif': 'image/avif', '.mp4': 'video/mp4', '.m4a': 'audio/mp4', '.wav': 'audio/wav' };

/** The asset an address asks for, such as sf/track.glb, or null for anything else. @param {string} url */
export function assetPath(url) {
  let path;
  try {
    path = decodeURIComponent(url.split(/[?#]/)[0]).replace(/^\//, '');
  } catch {
    return null; // not a well-formed address
  }
  const strange = path.includes('\\') || path.includes('\0') || path.split('/').some((part) => part === '' || part.startsWith('.'));
  return ASSET.test(path) && !strange ? path : null;
}

/** Download one file and keep it. False where the site has none. */
async function download(path, file) {
  const response = await fetch(new URL(path.split('/').map(encodeURIComponent).join('/'), SITE));
  if (response.status === 404) return false;
  if (!response.ok) throw new Error(`${response.url} answered ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  await mkdir(dirname(file), { recursive: true });
  await writeFile(`${file}.part`, bytes); // under another name until it is whole
  await rename(`${file}.part`, file);
  return true;
}

export const siteAssets = () => ({
  name: 'site-assets',
  apply: 'serve',
  configureServer(server) {
    if (process.env.SITE_ASSETS === 'off') return;
    const downloads = new Map(); // by path, so that a file asked for twice at once is fetched once
    server.middlewares.use(async (request, response, next) => {
      const path = request.method === 'GET' ? assetPath(request.url) : null;
      if (!path) return next();
      const file = join(server.config.publicDir, path);
      if (!downloads.has(path)) {
        if (existsSync(file)) return next();
        downloads.set(path, download(path, file));
      }
      try {
        if (!(await downloads.get(path))) return next();
        const bytes = await readFile(file);
        response.setHeader('Content-Type', TYPES[extname(path)] ?? 'application/octet-stream');
        response.setHeader('Content-Length', bytes.length);
        response.end(bytes);
      } catch (error) {
        downloads.delete(path); // asked for again next time
        server.config.logger.error(`${path} did not come from ${SITE}: ${error.message}`);
        response.statusCode = 502;
        response.end();
      }
    });
  },
});
