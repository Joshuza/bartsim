import { defineConfig } from 'vite';
import { computerOnly } from './scripts/computer-only.mjs';
import { addressInPages } from './scripts/site-address.mjs';
import { siteAssets } from './scripts/site-assets.mjs';

// The built 3D assets live in ../assets (gitignored, outside sim/). Using it as
// Vite's public dir serves ../assets/sf/track.glb at /sf/track.glb in dev and
// copies the folder into dist/ on build.
export default defineConfig({
  publicDir: '../assets',
  plugins: [siteAssets(), addressInPages(), computerOnly()], // phones and tablets get the page alone, without the game's files
  // 'mpa' makes a missing file a real 404 instead of index.html, so the sim can
  // tell that an optional asset is not there.
  appType: 'mpa',
  // No hot reload: an edit does not restart a ride under way, nor give a page that is loading files from before and after it.
  server: { port: 5173, strictPort: true, hmr: false },
});
