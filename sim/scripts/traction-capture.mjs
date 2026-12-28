// Browser check for the traction sound: drives the sim through departures and stops and
// records what it plays, so it can be compared with the real
// recordings at the same speeds.
//
//   npx vite --port 5181 --strictPort        (in another terminal; or SIM_URL=... for another server)
//   node scripts/traction-capture.mjs
//
// Writes to ../data/sim_screens/audio_v2/ (with scripts/record-sound.mjs):
//   auto_glen_park_to_24th     automatic operation leaving Glen Park, running to 24th St and
//                              stopping there: its own acceleration, cruise and braking
//   manual_power_coast_brake   from standing at 16th St: full power 16 s, coast 8 s, full
//                              service brake to a stop
// Each with a log of speed, acceleration, effort and brakes every 0.1 s.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { recordSound } from './record-sound.mjs';
import { simAddress } from './sim-address.mjs';

// OUT_DIR=... writes a run elsewhere, to keep a before and an after side by side.
const outDir = `${(process.env.OUT_DIR ?? new URL('../../data/sim_screens/audio_v2/', import.meta.url).pathname).replace(/\/$/, '')}/`;
const BASE = await simAddress();
const LOG_EVERY_MS = 100;

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
try {
  const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const consoleLines = [];
  page.on('console', (m) => consoleLines.push(`[${m.type()}] ${m.text()}`));
  page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));

  /** Load the sim standing on a station's mark with the doors shut, and start the sound. */
  async function standAt(mode, stationName) {
    await page.goto(`${BASE}?play=1&mode=${mode}`); // play=1 skips the title screen
    await page.waitForFunction(() => window.bartsim?.sound?.engine, null, { timeout: 180000 }); // the first load packs the station's pictures
    await page.keyboard.press('KeyC'); // a key press lets the browser start the audio
    await page.waitForFunction(() => window.bartsim.sound.engine.running, null, { timeout: 30000 });
    await page.evaluate((name) => {
      const { run, track } = window.bartsim;
      const index = track.stations.findIndex((st) => st.name === name);
      run.train.s = track.stopPoint(track.stations[index]);
      Object.assign(run.train, { v: 0, a: 0, effort: -1, handle: -5 });
      run.target = index + 1;
      run.legClock = 0;
      run.underwayS = 0;
      run.phase = 'doors_closing'; // the chime has sounded; the doors shut in a moment
      run.phaseTime = 2;
    }, stationName);
  }

  // 1. Automatic operation: it closes up and departs by itself.
  await standAt('auto', 'Glen Park');
  await recordSound(page, outDir, 'auto_glen_park_to_24th', 150, LOG_EVERY_MS);

  // 2. Manual: power, coast, brake.
  await standAt('manual', '16th Street / Mission');
  await page.evaluate(() => {
    const { run } = window.bartsim;
    run.phase = 'running';
    const { train } = run;
    const t0 = performance.now();
    const timer = setInterval(() => {
      const t = (performance.now() - t0) / 1000;
      train.handle = t < 1 ? -5 : t < 17 ? 5 : t < 25 ? 0 : -5;
      if (t > 25 && train.v === 0) clearInterval(timer);
    }, 50);
  });
  await recordSound(page, outDir, 'manual_power_coast_brake', 45, LOG_EVERY_MS);

  console.log(`--- browser console (${consoleLines.length} lines) ---`);
  console.log(consoleLines.slice(-40).join('\n') || '(nothing)');
} finally {
  await browser.close();
}
