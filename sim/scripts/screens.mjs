// Browser check for the Blender models: cab and outside views at fixed points
// on the line, the credits panel, frame rate and console output.
//
//   npx vite --port 5181 --strictPort                       (in another terminal)
//   node scripts/screens.mjs          screenshots go to ../data/sim_screens/v2/
import { existsSync, mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const outDir = new URL('../../data/sim_screens/v2/', import.meta.url).pathname;
const stationModel = new URL('../../assets/sf/stations/montgomery.glb', import.meta.url).pathname;
const BASE = await simAddress();
const SETTLE_MS = 4000; // models load and draw
const FPS_SAMPLE_MS = 3000;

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
  await page.screenshot({ path: `${outDir}${name}.png` });
  console.log(`screenshot ${outDir}${name}.png`);
};

async function open(query) {
  await page.goto(`${BASE}?${query}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 30000 });
  await page.waitForTimeout(SETTLE_MS);
  return page.evaluate(() => ({
    s: window.bartsim.run.train.s,
    models: `${window.bartsim.models.loaded}/${window.bartsim.models.total}`,
  }));
}

const fps = () =>
  page.evaluate(
    (ms) =>
      new Promise((resolve) => {
        let frames = 0;
        const t0 = performance.now();
        const tick = () => {
          frames += 1;
          if (performance.now() - t0 < ms) requestAnimationFrame(tick);
          else resolve((frames / (performance.now() - t0)) * 1000);
        };
        requestAnimationFrame(tick);
      }),
    FPS_SAMPLE_MS,
  );

console.log('tunnel', await open('s=9400'));
await shot('01_cab_tunnel_s9400');
console.log(`fps cab view in the tunnel, standing: ${(await fps()).toFixed(1)}`);

// Move through the tunnel at speed and sample again.
await page.evaluate(() => {
  const { train } = window.bartsim.run;
  window.bartsim.run.phase = 'running';
  train.v = 12;
  train.handle = 0;
  train.effort = 0;
});
console.log(`fps cab view in the tunnel, moving: ${(await fps()).toFixed(1)}`);

await page.keyboard.press('KeyV');
await page.waitForTimeout(800);
await shot('02_outside_tunnel');
console.log(`fps outside view in the tunnel: ${(await fps()).toFixed(1)}`);

if (existsSync(stationModel)) {
  console.log('montgomery', await open('s=9530'));
  await shot('03_cab_entering_montgomery');
  console.log(`fps entering Montgomery: ${(await fps()).toFixed(1)}`);
} else {
  console.log(`no ${stationModel} yet, skipped the station shot`);
}

console.log('at grade', await open('s=1100'));
await shot('04_cab_at_grade');
await page.keyboard.press('KeyV');
await page.waitForTimeout(800);
await shot('05_outside_at_grade');

// Closer looks: the nose from ahead, and the turned-round last car from behind.
// The free camera keeps aiming at the middle of the lead car, so only its position is set.
await page.evaluate(() => {
  const { cameras } = window.bartsim;
  cameras.orbitFrom(cameras.camera.position.clone().set(-6, 3, 14).applyMatrix4(cameras.rig.matrixWorld));
});
await page.waitForTimeout(400);
await shot('05b_outside_nose');
await page.evaluate(() => {
  const { cameras, track, run } = window.bartsim;
  const p = track.at(run.train.s - 185);
  cameras.orbitFrom(cameras.camera.position.clone().set(p[0] + 5, p[1] + 4, p[2] + 5));
});
await page.waitForTimeout(400);
await shot('05c_outside_tail');

await page.keyboard.press('KeyK');
await page.waitForTimeout(300);
await shot('06_credits');

console.log(`--- browser console (${consoleLines.length} lines) ---`);
console.log(consoleLines.join('\n') || '(nothing)');
await browser.close();
