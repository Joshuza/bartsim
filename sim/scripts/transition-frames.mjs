// Browser check for the screen transitions: takes a quick run of frames through each one
// (title to loading, loading to the cab view, pause in and out, settings, results, quit)
// so someone can look through the fades picture by picture. It judges nothing itself, except
// that it exits with 1 when the page threw an error.
//
//   npx vite --port 5174 --strictPort      (in another terminal)
//   SIM_URL=http://localhost:5174/ node scripts/transition-frames.mjs after
//
// Frames go to ../data/sim_screens/ui_v2/transitions_<label>/ (gitignored), named
// <transition>_<milliseconds since it started>.jpg.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { pickTrip } from './pick-trip.mjs';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const label = process.argv[2] ?? 'after';
const outDir = new URL(`../../data/sim_screens/ui_v2/transitions_${label}/`, import.meta.url).pathname;
const FRAMES_MS = 2000; // how long each run of frames lasts (longer than the slowest fade, two 800 ms curtains)

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));

/** Start an action, then save frames as fast as the browser gives them for FRAMES_MS. */
async function frames(name, action) {
  const start = Date.now();
  const pending = action();
  const times = [];
  while (Date.now() - start < FRAMES_MS) {
    const t = Date.now() - start;
    await page.screenshot({ path: `${outDir}${name}_${String(t).padStart(4, '0')}.jpg`, type: 'jpeg', quality: 60 });
    times.push(t);
  }
  await pending;
  console.log(`${name}: ${times.length} frames at ${times.join(', ')} ms`);
}

await page.goto(BASE);
await page.evaluate(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true })));
await frames('01_page_load', () => page.reload());
await page.waitForSelector('#title:not([hidden])');
await page.waitForTimeout(800);
await frames('01b_title_to_play', () => page.click('#title [data-open="play"]'));
await pickTrip(page);
await frames('02_title_to_loading', () => page.click('#drive-button'));
// The last moments of loading and the cab view coming in: start once everything has loaded.
await page.waitForFunction(() => window.bartsim || document.getElementById('loading-percent')?.textContent === '100%', null, { timeout: 180000 });
await frames('03_loading_to_cab', () => page.waitForFunction(() => window.bartsim?.run, null, { timeout: 180000 }));
await page.waitForTimeout(1500);
await frames('04_pause_in', () => page.keyboard.press('Escape'));
await frames('05_settings_in', () => page.click('#pause [data-open="settings"]'));
await frames('06_settings_out', () => page.keyboard.press('Escape'));
await frames('07_pause_out', () => page.keyboard.press('Escape'));
await page.evaluate(() => {
  const { run } = window.bartsim;
  run.results = [{ station: 'Glen Park', status: 'ok', errorM: 0.4, legS: 118, scheduledS: 120, arrivedS: 124, mode: 'manual' }];
  run.phase = 'finished';
});
await page.waitForTimeout(3600); // the results wait a few seconds after the last stop
await frames('08_results_in', () => page.waitForSelector('#results:not([hidden])', { timeout: 15000 }));
await frames('09_quit_to_title', () => page.click('#results-title-button'));
console.log(errors.length ? `page errors:\n${errors.join('\n')}` : 'no page errors');
process.exitCode = errors.length ? 1 : 0;
await browser.close();
