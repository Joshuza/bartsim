// Browser check for one route: the cab view at given arclengths, with the console output.
//
//   npx vite --port 5184 --strictPort                       (in another terminal)
//   node scripts/route-check.mjs --port 5184 --route west-oakland 10700 15000 19600
// Screenshots go to ../data/sim_screens/<route>/cab_s<s>.png; the script prints, per view, where the
// train is, how many model files have loaded and anything the page logged, and fails on page errors
// and on files that did not load.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const args = process.argv.slice(2);
const option = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback);
const port = option('--port', null);
const route = option('--route', 'sf-balboa-embarcadero');
const valued = new Set(['--port', '--route']);
const stops = args.filter((a, i) => !a.startsWith('--') && !valued.has(args[i - 1])).map(Number);
const SETTLE_MS = 6000; // models near the train load and draw
if (!stops.length || !stops.every(Number.isFinite)) {
  console.error('usage: node scripts/route-check.mjs [--port 5184] [--route west-oakland] S [S ...]');
  process.exit(1);
}

const outDir = new URL(`../../data/sim_screens/${route}/`, import.meta.url).pathname;
mkdirSync(outDir, { recursive: true });
const base = await simAddress(port ? `http://localhost:${port}/` : undefined);
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const logged = [];
page.on('console', (m) => m.type() !== 'debug' && logged.push(`[${m.type()}] ${m.text()}`));
page.on('pageerror', (e) => logged.push(`[pageerror] ${e.message}`));
page.on('response', (r) => r.status() >= 400 && logged.push(`[http ${r.status()}] ${r.url()}`));

let failed = false;
try {
  for (const s of stops) {
    logged.length = 0;
    await page.goto(`${base}?route=${route}&s=${s}`);
    await page.waitForFunction(() => window.bartsim, null, { timeout: 60000 });
    await page.waitForTimeout(SETTLE_MS);
    const state = await page.evaluate(() => ({
      s: Math.round(window.bartsim.run.train.s),
      length: Math.round(window.bartsim.track.length),
      models: `${window.bartsim.models.loaded}/${window.bartsim.models.total}`,
    }));
    const file = `${outDir}cab_s${String(Math.round(s)).padStart(5, '0')}.png`;
    await page.screenshot({ path: file });
    console.log(JSON.stringify({ ...state, file }));
    for (const line of logged) console.log(`  ${line}`);
    failed ||= logged.some((l) => /^\[(pageerror|http)/.test(l));
  }
} finally {
  await browser.close();
}
process.exit(failed ? 1 : 0);
