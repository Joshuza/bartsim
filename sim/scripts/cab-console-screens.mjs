// Browser check for the cab console: the two screens and the desk from the
// operator's seat, standing at the first stop and again while the train drives itself.
//
//   npx vite --port 5181 --strictPort                 (in another terminal, from sim/)
//   node scripts/cab-console-screens.mjs [--label before]
//
// Writes data/sim_screens/cab_console/<label>_{stop,moving}_{level,desk}.png: "level" is the
// view as the game opens it, "desk" the same seat looking down at the console. Fails on any
// page error.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';

const BASE = process.env.SIM_URL ?? 'http://localhost:5181/';
const args = process.argv.slice(2);
const label = args.includes('--label') ? args[args.indexOf('--label') + 1] : 'latest';
const outDir = new URL('../../data/sim_screens/cab_console/', import.meta.url).pathname;
// A drag of this many pixels tilts the view down onto the desk: 0.51 rad, as -170 did at the old 0.003 rad a pixel. Since
// a pixel turns 2 tan(fov / 2) / 900 rad (look.js), 0.00186 at the Settings' 80 degrees in this 900 pixel high window.
const LOOK_DOWN_PX = -274;
const MOVING_MPH = 30;
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'],
});
const errors = [];
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  await page.goto(`${BASE}?play=1&mode=auto`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await page.addStyleTag({ content: '#hud, #hud-bar { display: none !important; }' }); // the game shows the HUD again itself
  await page.waitForTimeout(6000);

  async function shots(name) {
    await page.screenshot({ path: `${outDir}${label}_${name}_level.png` });
    await page.evaluate((px) => window.bartsim.cameras.look(0, px), LOOK_DOWN_PX);
    await page.waitForTimeout(400);
    await page.screenshot({ path: `${outDir}${label}_${name}_desk.png` });
    await page.evaluate((px) => window.bartsim.cameras.look(0, -px), LOOK_DOWN_PX);
  }

  await shots('stop');
  await page.evaluate(() => (window.bartsim.timeScale = 4));
  await page.waitForFunction((mph) => window.bartsim.run.train.v > mph * 0.44704, MOVING_MPH, { timeout: 240000 });
  await page.evaluate(() => (window.bartsim.timeScale = 1));
  await shots('moving');
  console.log(`wrote ${outDir}${label}_*.png`);
} finally {
  await browser.close();
  for (const e of errors) console.log(`[page error] ${e}`);
  if (errors.length) process.exitCode = 1;
}
