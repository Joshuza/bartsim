// Browser check: drives from Balboa Park to Richmond under automatic train operation (src/ato.js)
// and logs the train's speed against arclength, for sim/scripts/compare-speeds.py.
//
//   npx vite --port 5186 --strictPort        (in another terminal, from sim/)
//   SIM_URL=http://localhost:5186/ node scripts/drive-auto.mjs
//
// Writes ../data/sim_screens/driving/auto_run.csv (sim clock s, arclength m, speed m/s,
// phase, ATO state, speed command m/s), auto_stops.json (the run's results) and a few
// screenshots there. TIME_SCALE (default 4) runs the sim clock faster than real time.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const outDir = new URL('../../data/sim_screens/driving/', import.meta.url).pathname;
const base = await simAddress();
const timeScale = Number(process.env.TIME_SCALE ?? 4);
const SAMPLE_EVERY_MS = 20;
const TIMEOUT_MS = 20 * 60 * 1000;

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));

  await page.goto(`${base}?play=1&line=red&direction=north&from=${encodeURIComponent('Balboa Park')}&mode=auto`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 60000 });
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${outDir}auto_01_start.png` });

  // Record a sample whenever the sim clock has moved on, from inside the page.
  await page.evaluate(
    ({ scale, every }) => {
      const { run } = window.bartsim;
      window.bartsim.timeScale = scale;
      window.autoLog = [];
      let lastClock = -1;
      setInterval(() => {
        if (run.clock === lastClock) return;
        lastClock = run.clock;
        const { s, v } = run.train;
        window.autoLog.push([run.clock.toFixed(2), s.toFixed(2), v.toFixed(3), run.phase, run.ato.state, run.speedCommand.toFixed(3)]);
      }, every);
    },
    { scale: timeScale, every: SAMPLE_EVERY_MS },
  );

  const started = Date.now();
  let shotAtSpeed = false;
  let shotStop = false;
  for (;;) {
    const state = await page.evaluate(() => ({ phase: window.bartsim.run.phase, v: window.bartsim.run.train.v, results: window.bartsim.run.results.length }));
    if (state.phase === 'finished' || Date.now() - started > TIMEOUT_MS) break;
    if (!shotAtSpeed && state.v > 20) {
      await page.screenshot({ path: `${outDir}auto_02_at_speed.png` });
      shotAtSpeed = true;
    }
    if (!shotStop && state.results > 0 && state.phase === 'dwell') {
      await page.screenshot({ path: `${outDir}auto_03_stopped.png` });
      shotStop = true;
    }
    await page.waitForTimeout(500);
  }
  await page.waitForSelector('#results:not([hidden])', { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${outDir}auto_04_results.png` });

  const { log, results, clock } = await page.evaluate(() => ({ log: window.autoLog, results: window.bartsim.run.results, clock: window.bartsim.run.clock }));
  writeFileSync(`${outDir}auto_run.csv`, ['clock_s,s_m,v_m_s,phase,ato,command_m_s', ...log.map((row) => row.join(','))].join('\n'));
  writeFileSync(`${outDir}auto_stops.json`, JSON.stringify({ clock, results }, null, 1));
  for (const r of results) console.log(`${r.station}: ${r.status}, ${r.errorM.toFixed(2)} m, leg ${r.legS.toFixed(1)} s (timetable ${r.scheduledS})`);
  console.log(`run ${clock.toFixed(0)} s, ${log.length} samples, ${errors.length} page errors`);
  for (const e of errors.slice(0, 10)) console.log(`  error: ${e}`);
} finally {
  await browser.close();
}
