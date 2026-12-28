// Frame pacing check: does the drive look as smooth as the frame rate says?
//
// A steady frame rate is not enough. The picture judders when the train moves a different
// distance than the time between two shown frames calls for, even if no frame is late. This
// drives in automatic at real time and records, for every frame: the display's time for it,
// how long the page's own work took, and how far the camera moved. It reports late frames,
// the work per frame, and the judder: the spread of (distance moved / speed) around the
// display's own frame interval.
//
//   node scripts/frame-pacing.mjs [label]
//   SIM_URL=http://localhost:5185/ START=3000 SECONDS=60 SCALE=2 WIDTH=1512 HEIGHT=982
//   FREE=1     no vsync, so the interval is the true cost of a frame (a 120 Hz screen needs < 8.3 ms)
//   VIEW=free  an outside view (free, behind, side or trackside) instead of the cab
//   QUERY='&line=red&from=Glen Park'   extra URL parameters
//
// Writes data/perf/pacing_<label>.json.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const env = (name, fallback) => Number(process.env[name] ?? fallback);
const base = await simAddress();
const label = process.argv[2] ?? 'latest';
const free = process.env.FREE === '1';
const outDir = new URL('../../data/perf/', import.meta.url).pathname;
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', ...(free ? ['--disable-gpu-vsync', '--disable-frame-rate-limit'] : [])],
});
try {
  const page = await browser.newPage({ viewport: { width: env('WIDTH', 1512), height: env('HEIGHT', 982) }, deviceScaleFactor: env('SCALE', 2) });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => console.log(`[pageerror] ${e.message}`));
  await page.addInitScript((settings) => {
    localStorage.setItem('bartsim.settings', settings);
    // Wrap requestAnimationFrame before three.js takes it, to time the page's work in each frame.
    const raf = window.requestAnimationFrame.bind(window);
    window.frameLog = [];
    window.slow = [];
    window.requestAnimationFrame = (callback) =>
      raf((now) => {
        const began = performance.now();
        callback(now);
        const b = window.bartsim;
        if (b) window.frameLog.push([now, began, performance.now(), b.run.train.s, b.run.train.v, b.grade.pixelRatio, ...b.cameras.camera.matrixWorld.elements.slice(12, 15)]);
      });
    new PerformanceObserver((list) => {
      for (const e of list.getEntries())
        window.slow.push({ at: e.startTime, ms: e.duration, blocking: e.blockingDuration, scripts: e.scripts.map((x) => `${x.invoker} ${x.sourceFunctionName} ${x.duration.toFixed(0)}`) });
    }).observe({ type: 'long-animation-frame', buffered: false });
  }, process.env.SETTINGS ?? '{"frameRate":"screen"}');
  await page.goto(`${base}?s=${env('START', 3000)}&mode=auto${process.env.QUERY ?? ''}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  if (process.env.VIEW) await page.evaluate((angle) => window.bartsim.cameras.show(angle), process.env.VIEW);
  await page.waitForTimeout(env('SETTLE', 4) * 1000);
  await page.evaluate(() => ((window.frameLog.length = 0), (window.slow.length = 0)));
  await page.waitForTimeout(env('SECONDS', 60) * 1000);
  const { calls, slow } = await page.evaluate(() => ({ calls: window.frameLog, slow: window.slow }));
  // Several loops ask for frames (the render loop, the HUD, the gamepad): one entry a shown frame.
  const log = [];
  for (const c of calls) {
    const last = log.at(-1);
    if (last?.[0] === c[0]) log[log.length - 1] = [c[0], last[1], c[2], ...c.slice(3)];
    else log.push(c);
  }
  const cdp = await page.context().newCDPSession(page);
  const { gpu } = await (await browser.newBrowserCDPSession()).send('SystemInfo.getInfo').catch(() => ({ gpu: null }));
  await cdp.detach();

  const at = (list, p) => [...list].sort((a, b) => a - b)[Math.min(list.length - 1, Math.floor(list.length * p))];
  const spread = (list) => ({ p50: +at(list, 0.5).toFixed(2), p95: +at(list, 0.95).toFixed(2), p99: +at(list, 0.99).toFixed(2), max: +at(list, 1).toFixed(2) });
  const steps = log.slice(1).map((f, i) => {
    const prev = log[i];
    const dt = f[0] - prev[0];
    // Distance moved, as the time it stands for at that speed, against the display's interval.
    const moved = f[4] > 5 ? (Math.hypot(f[6] - prev[6], f[7] - prev[7], f[8] - prev[8]) / f[4]) * 1000 : null;
    return { at: f[0], s: f[3], dt, work: f[2] - f[1], judder: moved == null ? null : Math.abs(moved - dt), ratio: f[5] };
  });
  const judder = steps.filter((x) => x.judder != null).map((x) => x.judder);
  const result = {
    label, free, frames: steps.length, device: gpu?.devices?.[0]?.deviceString,
    intervalMs: spread(steps.map((x) => x.dt)),
    workMs: spread(steps.map((x) => x.work)),
    judderMs: judder.length ? spread(judder) : null,
    worstJudder: [...steps].filter((x) => x.judder != null).sort((a, b) => b.judder - a.judder).slice(0, 12).map((x) => ({ s: +x.s.toFixed(1), ms: +x.judder.toFixed(1) })),
    over20: steps.filter((x) => x.dt > 20).length,
    over33: steps.filter((x) => x.dt > 34).length,
    ratioChanges: steps.filter((x, i) => i && x.ratio !== steps[i - 1].ratio).map((x) => [Math.round(x.s), +x.ratio.toFixed(2)]),
    worst: [...steps].sort((a, b) => b.dt - a.dt).slice(0, 12).map((x) => ({ s: Math.round(x.s), dt: +x.dt.toFixed(1), work: +x.work.toFixed(1), at: Math.round(x.at) })),
    slow: slow.sort((a, b) => b.ms - a.ms).slice(0, 12),
  };
  writeFileSync(`${outDir}pacing_${label}.json`, JSON.stringify(result, null, 1));
  console.log(JSON.stringify(result, null, 1));
} finally {
  await browser.close();
}
