// Browser check: opens the sim in Chromium, drives the whole run in manual operation
// with key presses (the handle, then O and X for the doors), saves
// screenshots and prints the console output.
//
//   npx vite --port 5181 --strictPort                      (in another terminal)
//   npm run drive                    (real track)
//   npm run drive -- --fixture       (made-up test line in fixtures/)
//
// Screenshots go to ../data/sim_screens/ (gitignored).
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const fixture = process.argv.includes('--fixture');
const outDir = process.env.SCREENS_DIR ?? new URL('../../data/sim_screens/', import.meta.url).pathname; // SCREENS_DIR ends in /
const prefix = fixture ? 'fixture_' : '';
// SIM_URL picks the dev server (sim-address.mjs). ?play=1 skips the title screen.
const base = await simAddress();
const url = `${base}${fixture ? '?centerline=/fixtures/centerline.json' : '?play=1'}&mode=manual`;
const CRUISE_TIME_SCALE = 6;
const COMFORT_BRAKE = 0.8; // m/s², the autopilot's planned braking rate
const NOTCH = 1.341 / 5; // m/s² of brake per notch

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const consoleLines = [];
page.on('console', (m) => consoleLines.push(`[${m.type()}] ${m.text()}`));
page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));
page.on('requestfailed', (r) => consoleLines.push(`[requestfailed] ${r.url()} ${r.failure()?.errorText}`));
page.on('response', (r) => r.status() >= 400 && consoleLines.push(`[http ${r.status()}] ${r.url()}`));

const shot = async (name) => {
  await page.screenshot({ path: `${outDir}${prefix}${name}.png` });
  console.log(`screenshot ${outDir}${prefix}${name}.png`);
};

const read = () =>
  page.evaluate(() => {
    const { run, track } = window.bartsim;
    const station = track.stations[Math.min(run.target, track.stations.length - 1)];
    const lower = track.nextLowerLimit(run.train.s);
    return {
      s: run.train.s,
      v: run.train.v,
      handle: run.train.handle,
      phase: run.phase,
      held: run.held,
      target: run.target,
      limit: track.limitAt(run.train.s),
      lower,
      toStop: track.stopPoint(station) - run.train.s,
      results: run.results,
      message: run.message,
      penalty: run.train.penalty,
      clock: run.clock,
      phaseTime: run.phaseTime,
      canOpenDoors: run.canOpenDoors,
      canCloseDoors: run.canCloseDoors,
    };
  });

async function setHandle(current, wanted) {
  for (let h = current; h < wanted; h++) await page.keyboard.press('KeyW');
  for (let h = current; h > wanted; h--) await page.keyboard.press('KeyS');
}

// Pick a handle notch: hold just under the limit, slow for lower limits ahead, stop on the mark.
function autopilot(state) {
  const { v, toStop, limit, lower } = state;
  if (state.held) return 1; // ready at the first station: power leaves
  if (state.phase !== 'running') return -5;
  let target = Math.min(limit - 1.0, Math.sqrt(2 * COMFORT_BRAKE * Math.max(0, toStop - 0.5)));
  if (lower) target = Math.min(target, Math.sqrt((lower.limit - 1.0) ** 2 + 2 * COMFORT_BRAKE * Math.max(0, lower.s0 - state.s - 20)));
  if (toStop < 0.8) return -5;
  if (v < 0.2 && toStop > 2.5) return 1; // stopped short: pull forward
  if (v > target + 0.3) {
    const needed = toStop < 400 ? v ** 2 / (2 * Math.max(toStop - 0.5, 0.2)) : COMFORT_BRAKE;
    return -Math.min(5, Math.max(1, Math.ceil(needed / NOTCH)));
  }
  if (v < target - 2) return toStop < 60 ? 1 : 5;
  return 0;
}

await page.goto(url);
await page.waitForFunction(() => window.bartsim, null, { timeout: 30000 });
await page.waitForTimeout(2500); // let the track model load and draw
const webgl = await page.evaluate(() => {
  const gl = document.createElement('canvas').getContext('webgl2');
  const info = gl?.getExtension('WEBGL_debug_renderer_info');
  return gl ? gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) : 'no webgl2';
});
console.log(`WebGL renderer: ${webgl}`);
await shot('01_start');

await page.keyboard.press('KeyK'); // pauses and opens the credits
await page.waitForTimeout(300);
await shot('02_credits');
await page.keyboard.press('Escape'); // back to the pause menu
await page.keyboard.press('Escape'); // and back to driving

let tookSpeed = false;
let tookOutside = false;
let stopsShot = 0;
let last = await read();
const started = Date.now();
while (last.phase !== 'finished' && Date.now() - started < 9 * 60 * 1000) {
  const state = await read();
  const slowWork = state.phase !== 'running' ? false : state.toStop < 250 || (state.lower && state.lower.s0 - state.s < 250);
  await page.evaluate((scale) => (window.bartsim.timeScale = scale), slowWork ? 1 : CRUISE_TIME_SCALE);
  await setHandle(state.handle, autopilot(state));
  // The operator's keys: open on the mark, close when the suggested dwell is up; the train then leaves.
  if (state.canOpenDoors) await page.keyboard.press('KeyO');
  else if (state.canCloseDoors && state.phaseTime <= 0) await page.keyboard.press('KeyX');

  if (!tookSpeed && state.v > 24 && state.phase === 'running') {
    await page.evaluate(() => (window.bartsim.timeScale = 1));
    await page.waitForTimeout(200);
    await shot('03_at_speed');
    tookSpeed = true;
  }
  if (!tookOutside && tookSpeed && state.v > 20 && state.toStop > 600) {
    await page.keyboard.press('KeyV');
    await page.waitForTimeout(400);
    await shot('04_outside_view');
    await page.evaluate(() => window.bartsim.cameras.show('cab'));
    tookOutside = true;
  }
  if (state.results.length > stopsShot) {
    const result = state.results[state.results.length - 1];
    console.log(`${result.station}: ${result.status}, error ${result.errorM.toFixed(2)} m, leg ${result.legS.toFixed(0)} s, scheduled ${result.scheduledS}`);
    if (stopsShot === 0) {
      await page.waitForTimeout(300);
      await shot('05_stopped_at_station');
    }
    stopsShot = state.results.length;
  }
  if (state.message !== last.message) console.log(`t=${state.clock.toFixed(0)}s s=${state.s.toFixed(0)}m  ${state.message}`);
  last = state;
  await page.waitForTimeout(40);
}

await page.waitForSelector('#results:not([hidden])', { timeout: 15000 }); // shows a few seconds after the last stop
await page.waitForTimeout(500);
await shot('06_results');
console.log(`finished: ${last.phase === 'finished'}`);
console.log(`--- browser console (${consoleLines.length} lines) ---`);
console.log(consoleLines.join('\n') || '(nothing)');
await browser.close();
