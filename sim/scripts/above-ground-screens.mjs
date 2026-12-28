// Browser check for the open-air stretch: cab, outside and high free-camera views at Balboa Park
// and in the open cut south of Glen Park, with the frame rate and the console, then cab views with the
// HUD hidden at the places pipeline/above_ground_compare.py --from sim pairs with the film.
//
//   npx vite --port 5176 --strictPort                       (in another terminal)
//   node scripts/above-ground-screens.mjs [port]            screenshots go to ../data/above_ground/sim/
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const port = process.argv[2] ?? '5176';
const outDir = process.env.OUT_DIR ?? new URL('../../data/above_ground/sim/', import.meta.url).pathname; // OUT_DIR: keep a set apart (before/after)
const POINTS = [400, 900, 1100, 1400]; // Balboa Park platform, open cut, beside the freeway, walls before the portal
const COMPARE = [820, 905, 960, 1010, 1100, 1150, 1240, 1320, 1430]; // true arclengths, as the Blender shots
const SETTLE_MS = 9000; // the above-ground and tunnel files are large; let them load and draw

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'] }); // uncapped, so fps is the work
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const log = [];
page.on('console', (m) => log.push(`[${m.type()}] ${m.text()}`));
page.on('pageerror', (e) => log.push(`[pageerror] ${e.message}`));
page.on('response', (r) => r.status() >= 400 && log.push(`[http ${r.status()}] ${r.url()}`));

const fps = () =>
  page.evaluate(
    () =>
      new Promise((resolve) => {
        let frames = 0;
        const t0 = performance.now();
        const tick = () => (++frames, performance.now() - t0 < 2000 ? requestAnimationFrame(tick) : resolve((frames * 1000) / (performance.now() - t0)));
        requestAnimationFrame(tick);
      }),
  );

// Other people edit sim/src while this runs, and Vite then reloads the page: try a place again.
async function retried(what, job) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await job();
    } catch (error) {
      if (attempt === 3) throw error;
      console.log(`${what}: ${error.message.split('\n')[0]}; trying again`);
    }
  }
}

try {
  for (const s of POINTS) await retried(`s ${s}`, async () => {
    await page.goto(`http://localhost:${port}/?s=${s}`);
    await page.waitForFunction(() => window.bartsim, null, { timeout: 60000 });
    await page.waitForTimeout(SETTLE_MS);
    const state = await page.evaluate(() => ({ s: window.bartsim.run.train.s, models: `${window.bartsim.models.loaded}/${window.bartsim.models.total}` }));
    await page.screenshot({ path: `${outDir}cab_s${s}.png` });
    const cabFps = await fps();
    await page.keyboard.press('KeyV');
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${outDir}outside_s${s}.png` });
    // The free camera zoomed right out and raised: the far view must hold up from high above too.
    await page.mouse.move(720, 405);
    await page.mouse.down();
    await page.mouse.move(720, 555, { steps: 10 });
    await page.mouse.up();
    for (let i = 0; i < 30; i++) await page.mouse.wheel(0, 400);
    await page.waitForTimeout(2000);
    await page.screenshot({ path: `${outDir}high_s${s}.png` });
    const highFps = await fps();
    console.log(`s ${s}: train at ${state.s.toFixed(0)}, models ${state.models}, ${cabFps.toFixed(0)} fps in the cab, ${highFps.toFixed(0)} from high above`);
  });
  for (const s of COMPARE) await retried(`compare s ${s}`, async () => {
    await page.goto(`http://localhost:${port}/?s=${s}`);
    await page.waitForFunction(() => window.bartsim, null, { timeout: 60000 });
    await page.waitForTimeout(SETTLE_MS);
    await page.keyboard.press('KeyH');
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${outDir}compare_s${String(s).padStart(5, '0')}.png` });
  });
} finally {
  writeFileSync(`${outDir}console.txt`, log.join('\n'));
  await browser.close();
}
console.log(`screenshots and console.txt in ${outDir}`);
