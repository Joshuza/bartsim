// Browser check for the open-air buildings, trees and poles (blender/build_open_air.py): the train
// held still at each place, seen from the cab, a seat, the trackside and
// above, with the frame rate of each.
//
//   npx vite --port 5181 --strictPort                       (in another terminal)
//   OUT_DIR=../data/open_air/glen_park/shots/views/ node scripts/open-air-views.mjs [port] [s ...]
//   QUERY='route=west-oakland' ...    adds to the page's query, for places past the default trip's end
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const args = process.argv.slice(2);
const port = args[0] ?? '5181';
const PLACES = args.length > 1 ? args.slice(1).map(Number) : [850, 1000, 1150, 1300, 1430];
const outDir = process.env.OUT_DIR ?? new URL('../../data/open_air/shots/', import.meta.url).pathname;
const SETTLE_MS = 9000; // the tiles are several megabytes; let them load and draw
// VIEWS=cab,outside picks other views; ABOVE=0 skips the one from above.
const VIEWS = (process.env.VIEWS ?? 'cab,passenger,trackside').split(',');
const UP = 30; // times as far off as Outside starts: some 600 m up
const ABOVE = process.env.ABOVE !== '0';

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'] });
const log = [];
const fps = (page) =>
  page.evaluate(() => new Promise((resolve) => {
    let frames = 0;
    const t0 = performance.now();
    const tick = () => (++frames, performance.now() - t0 < 2000 ? requestAnimationFrame(tick) : resolve((frames * 1000) / (performance.now() - t0)));
    requestAnimationFrame(tick);
  }));

try {
  for (const s of PLACES) for (let attempt = 1; attempt <= 3; attempt++) {
    // A file in sim/src may be saved while this runs and Vite then reloads the page, which drops the
    // held train and the hidden HUD: such a place is shot again.
    const context = await browser.newContext({ viewport: { width: 1440, height: 810 } });
    await context.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true, hudLevel: 'off' })));
    const page = await context.newPage();
    await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
    page.on('pageerror', (e) => log.push(`[pageerror] ${e.message}`));
    page.on('console', (m) => ['error', 'warning'].includes(m.type()) && log.push(`[${m.type()}] ${m.text()}`));
    await page.goto(`http://localhost:${port}/?s=${s}${process.env.QUERY ? `&${process.env.QUERY}` : ''}`);
    await page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 180000 }); // before that the keys do nothing
    await page.evaluate(() => { // hold the train still, as view-screens.mjs does
      const { train } = window.bartsim.run;
      window.heldS = train.s;
      Object.defineProperty(train, 's', { get: () => window.heldS, set() {} });
      Object.defineProperty(train, 'v', { get: () => 0, set() {} });
    });
    await page.waitForTimeout(SETTLE_MS);
    const rates = [];
    for (const name of VIEWS) {
      await page.evaluate((view) => window.bartsim.cameras.show(view), name);
      await page.waitForTimeout(1500);
      await page.screenshot({ path: `${outDir}${name}_s${s}.png` });
      rates.push(`${name} ${(await fps(page)).toFixed(0)}`);
    }
    if (ABOVE) {
      await page.evaluate((times) => {
        window.bartsim.cameras.show('outside');
        requestAnimationFrame(() => window.bartsim.cameras.zoom(times)); // once it stands somewhere
      }, UP);
      await page.waitForTimeout(2000);
      await page.screenshot({ path: `${outDir}above_s${s}.png` });
      rates.push(`above ${(await fps(page)).toFixed(0)}`);
    }
    const held = await page.evaluate(() => window.heldS !== undefined).catch(() => false);
    await context.close();
    if (held) {
      console.log(`s ${s}: fps ${rates.join(', ')}`);
      break;
    }
    console.log(`s ${s}: the page reloaded during the shots; again`);
  }
} finally {
  writeFileSync(`${outDir}console.txt`, log.join('\n'));
  await browser.close();
}
