// Browser check that no two HUD panels overlap, at the common desktop window sizes
// with HUD size 1 and 1.5, and on a phone held upright and on its side. It drives a run in
// automatic operation and looks at each phase where panels change size: standing at the first
// platform, running, on the run in to the mark (stop gauge showing) and standing with the doors
// open. Phones are also checked in the outside view. Screenshots of every case go to the output folder.
//
//   node scripts/hud-layout-check.mjs [base URL] [output folder] [extra query]
//   node scripts/hud-layout-check.mjs http://localhost:5181 ../data/sim_screens/hud_layout route=red
//
// CASES=phone,landscape runs only the phone cases. Exits 1 when any panels overlap, run off the
// window or hold text too long for them. Needs a dev server; one browser at a
// time on this machine (node scripts/hud-layout-check.mjs).
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { measureHud } from './hud-measure.mjs';
import { simAddress } from './sim-address.mjs';

const base = await simAddress(process.argv[2]);
const out = `${(process.argv[3] ?? '../data/sim_screens/hud_layout').replace(/\/$/, '')}/`;
const extra = process.argv[4] ? `&${process.argv[4]}` : '';
mkdirSync(out, { recursive: true });

const DESKTOP = [[1280, 720], [1366, 768], [1440, 810], [1440, 760], [1512, 982], [1920, 1080], [2560, 1440], [2560, 1080], [1280, 1024]];
const PHONES = {
  phone: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
  landscape: { viewport: { width: 844, height: 390 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
  landscape_small: { viewport: { width: 667, height: 375 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
};
const PHASES = [
  ['platform', () => true],
  ['running', () => window.bartsim.run.phase === 'running' && window.bartsim.run.train.v > 15],
  ['near_mark', () => {
    const { run, track } = window.bartsim;
    return run.phase === 'running' && track.stopPoint(track.stations[run.target]) - run.train.s < 120;
  }],
  ['doors_open', () => window.bartsim.run.phase === 'dwell' && window.bartsim.run.doors === 'open'],
];

const browser = await chromium.launch({ args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
const results = [];
const errors = [];

/** Load the sim in a new context, then at each phase call look(page, phase). */
async function drive(name, contextOptions, settings, look) {
  const context = await browser.newContext(contextOptions);
  await context.addInitScript(() => localStorage.setItem('bartsim.phone', 'play')); // past the page that asks for a computer
  await context.addInitScript((s) => localStorage.setItem('bartsim.settings', JSON.stringify(s)), { seenIntro: true, ...settings });
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (error) => errors.push(`${name}: ${error.message}`));
  await page.goto(`${base}?speed=6&mode=semi${extra}`);
  await page.waitForFunction(() => window.bartsim?.run && document.querySelectorAll('.screen:not([hidden])').length === 0, null, { timeout: 240000 });
  await page.waitForTimeout(600);
  for (const [phase, reached] of PHASES) {
    await page.waitForFunction(reached, null, { timeout: 240000, polling: 100 });
    await page.evaluate(() => (window.bartsim.timeScale = 1)); // hold the phase while looking
    await look(page, phase);
    // It waits at the first platform, and leaves in automatic: T goes there from Semi.
    if (phase === 'platform') await page.keyboard.press('KeyT');
    await page.evaluate(() => (window.bartsim.timeScale = 6));
  }
  await context.close();
}

async function record(page, name, phase) {
  await page.waitForTimeout(300);
  const result = { name, phase, ...(await measureHud(page)) };
  results.push(result);
  await page.screenshot({ path: `${out}${name}_${phase}.png` });
}

// CASES=phone,landscape (or desktop) runs only those.
const only = process.env.CASES?.split(',');
const want = (name) => !only || only.some((c) => name.startsWith(c));
try {
  for (const hudScale of want('desktop') ? [1, 1.5] : []) {
    await drive(`desktop_hud${hudScale}`, { viewport: { width: 1440, height: 810 } }, { hudScale }, async (page, phase) => {
      for (const [width, height] of DESKTOP) {
        await page.setViewportSize({ width, height });
        await record(page, `${width}x${height}_hud${hudScale}`, phase);
      }
      await page.setViewportSize({ width: 1440, height: 810 });
    });
  }
  for (const [name, options] of Object.entries(PHONES).filter(([name]) => want(name))) {
    await drive(name, options, {}, async (page, phase) => {
      await record(page, name, phase);
      // On a phone the route map waits behind the Line button: check it open too.
      {
        await page.keyboard.press('KeyB'); // the line map's on/off is in Settings and on B
        await record(page, `${name}_map`, phase);
        await page.keyboard.press('KeyB');
      }
      // The outside view folds the HUD further on a phone on its side (hud.css).
      await page.evaluate(() => window.bartsim.cameras.choose('outside'));
      await record(page, `${name}_outside`, phase);
      await page.evaluate(() => window.bartsim.cameras.choose('cab'));
    });
  }
} finally {
  await browser.close();
}

if (!results.length) {
  console.log(`Nothing was checked: no case starts with "${process.env.CASES}".`);
  process.exit(1);
}
writeFileSync(`${out}report.json`, JSON.stringify(results, null, 1));
const failed = results.filter((r) => r.problems.length);
for (const r of failed) console.log(`${r.name} ${r.phase} (scale ${Number(r.scale).toFixed(2)}): ${r.problems.join('; ')}`);
if (errors.length) console.log(`page errors:\n${errors.join('\n')}`);
console.log(`${results.length - failed.length} of ${results.length} cases clear; screenshots in ${out}`);
process.exit(failed.length || errors.length ? 1 : 0);
