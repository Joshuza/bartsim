// Browser check: a whole run in semi-automatic operation (src/operation.js), driven only by
// the operator's key, as a BART operator works: the train opens its doors once it stands on the mark,
// X closes them when the suggested dwell is up, and the train leaves once they are shut. The handle
// is never touched. It also measures whether the sim keeps to real time in the browser.
//
//   npx vite --port 5186 --strictPort        (in another terminal, from sim/)
//   SIM_URL=http://localhost:5186/ node scripts/drive-semi.mjs
//
// Writes to ../data/sim_screens/driving/: semi_log.json (every key press with what the run
// said, each stop's result, the real-time check), semi_run.csv (sim clock, arclength, speed,
// phase, doors, who had the throttle) and screenshots: the cab and the outside view standing at two stations.
// TIME_SCALE (default 4) runs the sim faster than real time after the first 20 s. TRIP adds to the address
// (say '&line=red&from=Embarcadero&direction=south'), SHOTS names the stations to photograph, comma separated,
// and TIMEOUT_MIN (default 20) ends the drive early.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const outDir = new URL('../../data/sim_screens/driving/', import.meta.url).pathname;
const base = await simAddress();
const timeScale = Number(process.env.TIME_SCALE ?? 4);
const REAL_TIME_CHECK_MS = 20000;
const TIMEOUT_MS = Number(process.env.TIMEOUT_MIN ?? 20) * 60 * 1000;
const SHOT_STATIONS = process.env.SHOTS?.split(',') ?? ['Civic Center / UN Plaza', 'Montgomery Street'];
const KEYS = { close: 'x', view: 'v' };

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist'] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));

  await page.goto(`${base}?play=1${process.env.TRIP ?? ''}`);
  await page.waitForFunction(() => window.bartsim?.run, null, { timeout: 120000 });
  await page.waitForTimeout(1000);
  await page.evaluate(() => {
    const { run } = window.bartsim;
    window.semiLog = [];
    let lastClock = -1;
    setInterval(() => {
      if (run.clock === lastClock) return;
      lastClock = run.clock;
      window.semiLog.push([run.clock.toFixed(2), run.train.s.toFixed(2), run.train.v.toFixed(3), run.phase, run.doors, run.mode]);
    }, 20);
  });
  const state = () =>
    page.evaluate(() => {
      const { run } = window.bartsim;
      return {
        clock: run.clock, phase: run.phase, doors: run.doors, operation: run.operation, mode: run.mode, handle: run.train.handle,
        v: run.train.v, s: run.train.s, phaseTime: run.phaseTime, target: run.target, results: run.results.length,
        canOpenDoors: run.canOpenDoors, canCloseDoors: run.canCloseDoors, message: run.message,
      };
    });

  const presses = [];
  async function press(action, before) {
    await page.keyboard.press(KEYS[action]);
    await page.waitForTimeout(50);
    const after = await state();
    presses.push({ action, clock: +after.clock.toFixed(1), s: +after.s.toFixed(1), allowedBefore: before, doors: after.doors, phase: after.phase, message: after.message });
    return after;
  }

  // Real time: the sim clock against the wall clock, at time scale 1, with the train under way.
  // The trip starts at the first platform with the doors open; once they are shut the train leaves.
  await page.waitForFunction(() => document.getElementById('loading').hidden, null, { timeout: 60000 });
  await page.waitForFunction(() => window.bartsim.run.canCloseDoors, null, { timeout: 60000 });
  await press('close', true);
  await page.waitForFunction(() => window.bartsim.run.phase === 'running', null, { timeout: 60000 });
  const wall0 = Date.now();
  const sim0 = (await state()).clock;
  await page.waitForTimeout(REAL_TIME_CHECK_MS);
  const realTime = { wallS: (Date.now() - wall0) / 1000, simS: (await state()).clock - sim0 };
  realTime.ratio = +(realTime.simS / realTime.wallS).toFixed(3);
  const frames = await page.evaluate(async () => {
    const times = [];
    let last = await new Promise(requestAnimationFrame);
    for (let i = 0; i < 120; i++) {
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    return { medianMs: +times[60].toFixed(1), worstMs: +times.at(-1).toFixed(1) };
  });
  console.log(`real time: ${realTime.simS.toFixed(2)} sim s in ${realTime.wallS.toFixed(2)} s (${realTime.ratio}), frames ${JSON.stringify(frames)}`);
  await page.evaluate((scale) => (window.bartsim.timeScale = scale), timeScale);

  const started = Date.now();
  const shots = [];
  let stops = 0; // the stops seen so far: a new one is the train opening its doors
  let speedChecked = false;
  for (;;) {
    const now = await state();
    if (now.phase === 'finished' || Date.now() - started > TIMEOUT_MS) break;
    if (!speedChecked && now.v > 15) {
      await page.screenshot({ path: `${outDir}semi_01_under_way.png` });
      speedChecked = true;
    }
    if (now.results > stops) {
      stops = now.results;
      const { station, status } = await page.evaluate(() => window.bartsim.run.results.at(-1));
      if (status !== 'ok') console.log(`${station}: ${status}, the doors stayed shut`);
      if (status === 'ok' && SHOT_STATIONS.includes(station) && !shots.includes(station)) {
        shots.push(station);
        const key = station.split(' ')[0].toLowerCase();
        await page.waitForTimeout(300);
        await page.screenshot({ path: `${outDir}semi_stop_${key}_cab.png` });
        await page.keyboard.press(KEYS.view);
        await page.waitForTimeout(1500);
        await page.screenshot({ path: `${outDir}semi_stop_${key}_outside.png` });
        await page.keyboard.press(KEYS.view);
      }
    } else if (now.canCloseDoors && now.phaseTime <= 0) {
      await press('close', true);
    }
    await page.waitForTimeout(100);
  }
  await page.waitForSelector('#results:not([hidden])', { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${outDir}semi_02_results.png` });

  const end = await page.evaluate(() => ({ log: window.semiLog, results: window.bartsim.run.results, clock: window.bartsim.run.clock, operation: window.bartsim.run.operation }));
  writeFileSync(`${outDir}semi_run.csv`, ['clock_s,s_m,v_m_s,phase,doors,throttle', ...end.log.map((row) => row.join(','))].join('\n'));
  writeFileSync(`${outDir}semi_log.json`, JSON.stringify({ realTime, frames, presses, results: end.results, clock: end.clock, operation: end.operation, errors }, null, 1));
  for (const r of end.results) console.log(`${r.station}: ${r.status}, ${r.errorM.toFixed(2)} m, leg ${r.legS.toFixed(1)} s (timetable ${r.scheduledS})`);
  const counts = presses.reduce((c, p) => ({ ...c, [`${p.action}${p.allowedBefore ? '' : ' (refused)'}`]: (c[`${p.action}${p.allowedBefore ? '' : ' (refused)'}`] ?? 0) + 1 }), {});
  const handleTaken = end.log.some((row) => row[5] !== 'auto');
  console.log(`handle ever taken: ${handleTaken}`);
  console.log(`run ${end.clock.toFixed(0)} s in ${end.operation}, key presses ${JSON.stringify(counts)}, ${errors.length} page errors`);
  for (const e of errors.slice(0, 10)) console.log(`  error: ${e}`);
} finally {
  await browser.close();
}
