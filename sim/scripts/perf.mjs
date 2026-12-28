// Performance check: how long the sim takes to load over an ordinary home
// connection, how fast it draws in the cab view, how much GPU memory the models
// take, how long the frame is when a station first comes into view, and whether
// the optimized models (name.web.glb, see "Optimized models" in sim/README.md)
// look the same as the plain ones.
//
// It runs every measurement twice in Chromium: once with ?web=0 (the plain glb
// files Blender exported) and once as the sim normally runs (the optimized
// copies), then compares screenshots of the same views pixel by pixel.
//
//   npx vite --port 5181 --strictPort       (in another terminal; or SIM_URL=... for another server)
//   node scripts/perf.mjs
//   ... --label before                       name for the results file
//   ... --only web                           measure one mode (plain or web), skip the picture check
//   ... --pictures                           the picture check only
//   ... --hitch                              the station frame times only
//
// Writes data/perf/<label>.json and screenshots to data/perf/<label>/.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const args = process.argv.slice(2);
const option = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback);
const label = option('--label', 'latest');
const modes = option('--only', null) ? [option('--only')] : ['plain', 'web'];
const outDir = new URL(`../../data/perf/${label}/`, import.meta.url).pathname;
mkdirSync(outDir, { recursive: true });

// An ordinary home connection: 50 Mbit/s down, 20 ms round trip. Chrome's
// own "Fast 4G" preset is about 9 Mbit/s, which would make every number here a
// download time and hide the rest.
const NETWORK = { offline: false, latency: 20, downloadThroughput: (50e6 / 8) | 0, uploadThroughput: (10e6 / 8) | 0 };
const START_S = 9400; // in the tunnel, close enough to Montgomery St that the loading screen waits for it
const VIEWS = [
  { name: 'tunnel', s: 5000 },
  { name: 'montgomery', s: 9600 },
  { name: 'open_air', s: 1100 },
];
const RENDER_SCALES = [1, 0.5];
const FRAME_SAMPLE_MS = 3000;
const SETTLE_MS = 2500; // models near the view load and the grade's lookup table arrives
// A pixel counts as changed when a channel moves by more than this (of 255).
// The film grade's 3D lookup table and dithering move single levels.
const CHANGED_LEVELS = 8;

const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  // No vsync and no frame cap, so a frame takes as long as its work does.
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'],
});

const modeQuery = (mode) => (mode === 'plain' ? '&web=0' : '');

/** A fresh page with an empty cache and the settings it should start with. */
async function newPage(settings = {}) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 810 }, deviceScaleFactor: 1 });
  await context.addInitScript((s) => localStorage.setItem('bartsim.settings', JSON.stringify(s)), { frameRate: 'screen', ...settings });
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => console.log(`  [pageerror] ${e.message}`));
  page.on('console', (m) => m.type() === 'error' && console.log(`  [console] ${m.text()}`));
  return page;
}

/** Seconds from navigation to the loading screen finishing, over the throttled connection. */
async function measureLoad(mode) {
  const page = await newPage();
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
  await cdp.send('Network.emulateNetworkConditions', NETWORK);
  let modelBytes = 0;
  cdp.on('Network.loadingFinished', (e) => (modelBytes += e.encodedDataLength));
  const t0 = Date.now();
  await page.goto(`${BASE}?s=${START_S}${modeQuery(mode)}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 600000, polling: 50 });
  const seconds = (Date.now() - t0) / 1000;
  const files = await page.evaluate(() =>
    performance
      .getEntriesByType('resource')
      .filter((r) => r.name.endsWith('.glb'))
      .map((r) => ({ file: new URL(r.name).pathname, mb: +(r.encodedBodySize / 1e6).toFixed(2), ms: Math.round(r.duration) })),
  );
  await page.context().close();
  return { seconds, transferredMB: +(modelBytes / 1e6).toFixed(1), files };
}

/** Open the sim standing at s, HUD hidden, and wait for it to settle. */
async function openAt(page, s, mode) {
  await page.goto(`${BASE}?s=${s}${modeQuery(mode)}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await page.evaluate(() => (document.getElementById('hud').hidden = true));
  await page.waitForTimeout(SETTLE_MS);
}

/** Mean and 95th percentile frame time, and the draw calls and triangles of one frame. */
function measureFrames(page) {
  return page.evaluate(async (ms) => {
    const times = [];
    let last = await new Promise(requestAnimationFrame);
    const t0 = last;
    while (last - t0 < ms) {
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    const { renderer, grade } = window.bartsim;
    renderer.info.autoReset = false;
    renderer.info.reset();
    grade.render();
    const { calls, triangles } = renderer.info.render;
    renderer.info.autoReset = true;
    return {
      meanMs: +(times.reduce((a, b) => a + b, 0) / times.length).toFixed(2),
      p95Ms: +times[Math.floor(times.length * 0.95)].toFixed(2),
      drawCalls: calls,
      triangles,
    };
  }, FRAME_SAMPLE_MS);
}

/** Bytes of GPU memory the models take, counted from what the renderer has uploaded. */
function measureMemory(page) {
  return page.evaluate(() => {
    const { scene, renderer } = window.bartsim;
    const geometries = new Set();
    const textures = new Set();
    scene.traverse((o) => {
      if (!o.isMesh) return;
      geometries.add(o.geometry);
      for (const material of [o.material].flat())
        for (const value of Object.values(material)) if (value?.isTexture) textures.add(value);
    });
    const uploaded = (resource) => renderer.properties.has(resource) && Object.keys(renderer.properties.get(resource)).length > 0;
    let geometryBytes = 0;
    for (const g of geometries) {
      for (const a of [...Object.values(g.attributes), g.index]) if (a) geometryBytes += a.count * a.itemSize * a.array.BYTES_PER_ELEMENT; // the list itself is let go once sent (src/freeArrays.js)
    }
    // GLTFLoader clones a texture for each material that reads it through a
    // second UV set; the clones share one image, and three.js uploads it once.
    const sources = new Set();
    let textureBytes = 0;
    for (const t of textures) {
      if (!uploaded(t) || sources.has(t.source)) continue;
      sources.add(t.source);
      if (t.isCompressedTexture) textureBytes += t.mipmaps.reduce((sum, m) => sum + m.data.byteLength, 0);
      else textureBytes += t.image.width * t.image.height * 4 * (t.generateMipmaps ? 4 / 3 : 1);
    }
    return {
      geometryMB: +(geometryBytes / 1e6).toFixed(1),
      textureMB: +(textureBytes / 1e6).toFixed(1),
      jsHeapMB: +(performance.memory.usedJSHeapSize / 1e6).toFixed(1),
      geometries: renderer.info.memory.geometries,
      textureImages: sources.size,
    };
  });
}

/**
 * The longest frames around Montgomery St, as a drive meets them: start 1.6 km
 * out, where it is not fetched yet; move to 1.4 km out, where it is fetched,
 * decoded and prepared (scene.js) while hidden; then move to where it is shown.
 */
async function measureStationHitch(mode) {
  const page = await newPage();
  await openAt(page, 7940, mode);
  const result = await page.evaluate(async () => {
    const longest = async (ms) => {
      let worst = 0;
      let last = await new Promise(requestAnimationFrame);
      const t0 = last;
      while (last - t0 < ms) {
        const now = await new Promise(requestAnimationFrame);
        worst = Math.max(worst, now - last);
        last = now;
      }
      return +worst.toFixed(1);
    };
    const { run, scene } = window.bartsim;
    const before = await longest(1000);
    run.train.s = 8100; // within MODELS.loadAheadM of the station's start at 9542
    const t0 = performance.now();
    let whileFetching = 0;
    for (let last = t0; !scene.getObjectByName('station_montgomery_s09542_s09570'); ) {
      const now = await new Promise(requestAnimationFrame);
      whileFetching = Math.max(whileFetching, now - last);
      last = now;
    }
    const fetchedMs = Math.round(performance.now() - t0);
    const whileLoading = Math.max(whileFetching, await longest(8000)); // prepare() takes a few seconds
    run.train.s = 9000; // the station starts within MODELS.showAheadM
    const comingIntoView = await longest(1000);
    return { longestBeforeMs: before, longestWhileFetchingAndPreparingMs: whileLoading, longestComingIntoViewMs: comingIntoView, fetchedMs };
  });
  await page.context().close();
  return result;
}

async function measureMode(mode) {
  console.log(`\n== ${mode} ==`);
  const load = await measureLoad(mode);
  console.log(`load over 50 Mbit/s: ${load.seconds.toFixed(1)} s, ${load.transferredMB} MB`);
  const views = {};
  for (const scale of RENDER_SCALES) {
    const page = await newPage({ renderScale: scale });
    for (const view of VIEWS) {
      await openAt(page, view.s, mode);
      const frames = await measureFrames(page);
      views[`${view.name}@${scale}`] = frames;
      console.log(`${view.name} at render scale ${scale}: ${JSON.stringify(frames)}`);
    }
    if (scale === 1) {
      // Memory after visiting the views in one page: what is uploaded at Montgomery St.
      await openAt(page, 9600, mode);
      views.memoryAtMontgomery = await measureMemory(page);
      console.log(`memory at Montgomery St: ${JSON.stringify(views.memoryAtMontgomery)}`);
      // Past the station's end by more than MODELS.unloadBehindM, it should be freed.
      await page.evaluate(() => (window.bartsim.run.train.s = 10300));
      await page.waitForTimeout(1500);
      views.memoryPastMontgomery = await measureMemory(page);
      console.log(`memory 500 m past Montgomery St: ${JSON.stringify(views.memoryPastMontgomery)}`);
    }
    await page.context().close();
  }
  const hitch = await measureStationHitch(mode);
  console.log(`station coming into view: ${JSON.stringify(hitch)}`);
  return { load, views, hitch };
}

/** PSNR and share of changed pixels between two screenshots, computed in the browser. */
async function compare(a, b) {
  const page = await newPage();
  const { readFileSync } = await import('node:fs');
  const toUrl = (path) => `data:image/png;base64,${readFileSync(path).toString('base64')}`;
  const result = await page.evaluate(
    async ({ a, b, threshold }) => {
      const pixels = async (src) => {
        const image = new Image();
        image.src = src;
        await image.decode();
        const canvas = new OffscreenCanvas(image.width, image.height);
        const context = canvas.getContext('2d');
        context.drawImage(image, 0, 0);
        return context.getImageData(0, 0, image.width, image.height).data;
      };
      const [pa, pb] = await Promise.all([pixels(a), pixels(b)]);
      let squared = 0;
      let changed = 0;
      let largest = 0;
      for (let i = 0; i < pa.length; i += 4) {
        let worst = 0;
        for (let c = 0; c < 3; c++) {
          const d = Math.abs(pa[i + c] - pb[i + c]);
          squared += d * d;
          worst = Math.max(worst, d);
        }
        if (worst > threshold) changed += 1;
        largest = Math.max(largest, worst);
      }
      const mse = squared / ((pa.length / 4) * 3);
      return { psnrDb: mse ? +(10 * Math.log10((255 * 255) / mse)).toFixed(1) : Infinity, changedPercent: +((changed / (pa.length / 4)) * 100).toFixed(3), largestLevels: largest };
    },
    { a: toUrl(a), b: toUrl(b), threshold: CHANGED_LEVELS },
  );
  await page.context().close();
  return result;
}

// Views for the picture check: the measured views, the station wall with its
// sign and the platform side (the cab view turned each way), and the outside view of the whole train.
const PICTURES = [
  ...VIEWS,
  // The cab turned 0.6 rad right and 0.75 left, as -200 and 250 pixels did at 0.003 rad a pixel. A pixel now
  // turns 2 tan(fov / 2) / 810 rad in this window (look.js), 0.00207 at the Settings' 80 degrees.
  { name: 'montgomery_wall', s: 9600, look: -290 },
  { name: 'montgomery_platform', s: 9600, look: 362 },
  { name: 'outside', s: 9600, outside: true },
];

/** Screenshot one view in one mode. */
async function picture(view, mode, path) {
  const page = await newPage();
  await openAt(page, view.s, mode);
  if (view.look) await page.evaluate((dx) => window.bartsim.cameras.look(dx, 0), view.look);
  if (view.outside) await page.keyboard.press('KeyV');
  await page.waitForTimeout(800);
  await page.screenshot({ path });
  await page.context().close();
}

/**
 * Each view drawn plain, optimized, and plain again, back to back, so other
 * changes to the sim during a long run do not count. Plain against plain again
 * is the noise floor: what changes between two loads of the same files.
 */
async function comparePictures() {
  const pictures = {};
  for (const view of PICTURES) {
    const path = (name) => `${outDir}${name}_${view.name}.png`;
    await picture(view, 'plain', path('plain'));
    await picture(view, 'web', path('web'));
    await picture(view, 'plain', path('plain_again'));
    pictures[view.name] = { optimized: await compare(path('plain'), path('web')), noiseFloor: await compare(path('plain'), path('plain_again')) };
    console.log(`picture ${view.name}: ${JSON.stringify(pictures[view.name])}`);
  }
  return pictures;
}

const results = { url: BASE, network: '50 Mbit/s down, 20 ms', viewport: '1440x810 at device pixel ratio 1' };
if (args.includes('--hitch')) for (const mode of modes) results[mode] = { hitch: await measureStationHitch(mode) };
else if (!args.includes('--pictures')) for (const mode of modes) results[mode] = await measureMode(mode);
if (modes.length === 2 && !args.includes('--hitch')) results.pictures = await comparePictures();

writeFileSync(`${outDir}../${label}.json`, JSON.stringify(results, null, 1));
console.log(`\nwrote data/perf/${label}.json`);
await browser.close();
