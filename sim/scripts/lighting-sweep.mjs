// Browser check for the lighting: cab-view stills along a whole line in one direction,
// for finding places that are blown out and lamps that light nothing. The train is held still at
// each arclength in turn, and each still waits until the models near it have loaded.
//
//   npx vite --port 5189 --strictPort                 (in another terminal)
//   node scripts/lighting-sweep.mjs <port> <line> <direction> <from> <to> <step> [outDir]
//   e.g. node scripts/lighting-sweep.mjs 5189 red north -18400 41600 500
//
// Stills go to ../data/sim_screens/lighting/<line>_<direction>/ (or outDir) as s<arclength>.png,
// with log.json listing page errors. scripts/lighting-stats.py then measures each still.
// EXTRA='time=22:00' adds to the page's query. PLACES='120,4935,8140' shoots those arclengths instead
// of from..to (for matching reference frames).
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const [port, line, direction, from, to, step, outArg] = process.argv.slice(2);
if (!step) throw new Error('usage: lighting-sweep.mjs <port> <line> <direction> <from> <to> <step> [outDir]');
const outDir = outArg ?? new URL(`../../data/sim_screens/lighting/${line}_${direction}/`, import.meta.url).pathname;
const FIRST_SETTLE_MS = 8000; // the first place's models load and are prepared
const MIN_SETTLE_MS = 1500; // after each move: models fetched as the train nears them
const QUIET_MS = 1200; // the number of loaded files must hold this long

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
const log = [];
const shots = [];
let atS = null; // where the train is held, for the error log

/** A page with the train held at s and the HUD hidden. */
async function openAt(context, s) {
  atS = s;
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => log.push(`[pageerror] s ${atS}: ${e.message}`));
  page.on('console', (m) => m.type() === 'error' && log.push(`[console] s ${atS}: ${m.text()}`));
  const query = new URLSearchParams({ play: '1', line, direction, s });
  for (const [k, v] of new URLSearchParams(process.env.EXTRA ?? '')) query.set(k, v);
  await page.goto(`http://localhost:${port}/?${query}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 180000 });
  await page.addStyleTag({ content: '#hud, #hud-bar, #change-ends { display: none !important; }' });
  await page.evaluate(() => {
    const { train } = window.bartsim.run;
    window.heldS = train.s;
    Object.defineProperty(train, 's', { get: () => window.heldS, set() {} });
    Object.defineProperty(train, 'v', { get: () => 0, set() {} });
  });
  await page.waitForTimeout(FIRST_SETTLE_MS);
  return page;
}

/** Hold the train at s, wait until no model has finished loading for QUIET_MS (at most 15 s), and shoot. */
async function shoot(page, s) {
  atS = s;
  if (!(await page.evaluate((x) => window.heldS !== undefined && ((window.heldS = x), true), s))) throw new Error('the page reloaded');
  await page.waitForTimeout(MIN_SETTLE_MS);
  await page.evaluate(async (quietMs) => {
    const t0 = performance.now();
    let last = window.bartsim.models.loaded;
    let since = performance.now();
    while (performance.now() - since < quietMs && performance.now() - t0 < 15000) {
      await new Promise((r) => setTimeout(r, 200));
      const now = window.bartsim.models.loaded;
      if (now !== last) (last = now), (since = performance.now());
    }
  }, QUIET_MS);
  if (!(await page.evaluate(() => window.heldS !== undefined))) throw new Error('the page reloaded');
  const file = `s${String(Math.round(s)).replace('-', 'm')}.png`;
  await page.screenshot({ path: `${outDir}${file}` });
  shots.push({ s, file });
}

try {
  const context = await browser.newContext({ viewport: { width: 960, height: 540 }, deviceScaleFactor: 1 });
  await context.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true })));
  const sign = Number(to) >= Number(from) ? 1 : -1;
  const places = [];
  for (let s = Number(from); sign * (Number(to) - s) >= 0; s += sign * Number(step)) places.push(s);
  let page = null;
  for (const s of process.env.PLACES ? process.env.PLACES.split(',').map(Number) : places) {
    // A file in sim/src may be saved meanwhile, and Vite then reloads the page, which drops the held
    // train: open it again at this place, up to three times.
    for (let attempt = 1; ; attempt++) {
      try {
        page ??= await openAt(context, s);
        await shoot(page, s);
        break;
      } catch (error) {
        await page?.close().catch(() => {});
        page = null;
        if (attempt === 3) throw error;
        console.log(`s ${s}: ${error.message.split('\n')[0]}; trying again`);
      }
    }
  }
} finally {
  writeFileSync(`${outDir}log.json`, JSON.stringify({ line, direction, shots, errors: log }, null, 1));
  await browser.close();
}
console.log(`${shots.length} stills in ${outDir}`, log.length ? log.join('\n') : 'no page errors');
