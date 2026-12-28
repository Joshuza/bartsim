// Browser check for the views: frame sequences through the tunnel portals and into a station
// in the cab, Outside and Trackside, Outside orbited and zoomed out of a tunnel, and the frame time of each view.
//
// The train is held at each position in turn (its s is pinned from the page), so the frames
// show exactly the same places on every run, whatever the driving code is doing.
//
//   npx vite --port 5185 --strictPort                 (in another terminal)
//   node scripts/view-screens.mjs [port] [--only name]   (--only free_camera: the orbit shots and frame times)
//                                                      frames go to ../data/sim_screens/view_fixes/<name>/
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const args = process.argv.slice(2);
const port = args.find((a) => /^\d+$/.test(a)) ?? '5185';
const only = args.includes('--only') ? args[args.indexOf('--only') + 1] : null;
const outRoot = new URL('../../data/sim_screens/view_fixes/', import.meta.url).pathname;
const SETTLE_MS = 6000; // models near the start load and are prepared
const FRAME_SAMPLE_MS = 3000;

// name, first and last arclength, step in metres, and the view.
const RUNS = [
  { name: 'glen_portal_cab', from: 1400, to: 1560, step: 4, view: 'cab' },
  { name: 'glen_portal_free', from: 1380, to: 1600, step: 5, view: 'outside' },
  { name: 'glen_portal_passenger', from: 1380, to: 1600, step: 5, view: 'passenger' },
  { name: 'glen_portal_trackside', from: 1380, to: 1600, step: 5, view: 'trackside' },
  { name: 'balboa_portal_cab', from: 700, to: 800, step: 4, view: 'cab' },
  { name: 'balboa_portal_free', from: 680, to: 860, step: 5, view: 'outside' },
  { name: 'glen_park_arrival_trackside', from: 2000, to: 2363, step: 9, view: 'trackside' },
  { name: 'glen_park_arrival_free', from: 2050, to: 2363, step: 9, view: 'outside' },
  { name: 'glen_park_leaving_free', from: 2363, to: 2500, step: 5, view: 'outside' },
  { name: 'station_to_bore_cab', from: 2330, to: 2420, step: 4, view: 'cab' },
].filter((run) => !only || run.name === only);

const browser = await chromium.launch({
  channel: 'chromium',
  // No vsync and no frame cap, so the frame time is the work, as in scripts/perf.mjs.
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'],
});
const log = [];

/** A page with the sim standing at s, HUD hidden, the train's position held by the script. */
async function openAt(s) {
  const context = await browser.newContext({ viewport: { width: 960, height: 540 }, deviceScaleFactor: 1 });
  await context.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true, hudLevel: 'off' })));
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (e) => log.push(`[pageerror] ${e.message}`));
  page.on('console', (m) => m.type() === 'error' && log.push(`[console] ${m.text()}`));
  await page.goto(`http://localhost:${port}/?s=${s}`);
  await page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 180000 }); // before that the keys do nothing
  await page.evaluate(() => {
    const { train } = window.bartsim.run;
    window.heldS = train.s;
    Object.defineProperty(train, 's', { get: () => window.heldS, set() {} });
    Object.defineProperty(train, 'v', { get: () => 0, set() {} });
  });
  return page;
}

const twoFrames = (page) => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

/** Mean and 95th percentile frame time in ms over a few seconds. */
const frameTimes = (page) =>
  page.evaluate(async (ms) => {
    const times = [];
    let last = await new Promise(requestAnimationFrame);
    const t0 = last;
    while (last - t0 < ms) {
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    return { meanMs: +(times.reduce((a, b) => a + b, 0) / times.length).toFixed(2), p95Ms: +times[Math.floor(times.length * 0.95)].toFixed(2) };
  }, FRAME_SAMPLE_MS);

const showView = (page, view) => page.evaluate((name) => window.bartsim.cameras.show(name), view);

const drag = async (page, dx, dy) => {
  await page.mouse.move(480, 270);
  await page.mouse.down();
  for (let i = 1; i <= 10; i++) await page.mouse.move(480 + (dx * i) / 10, 270 + (dy * i) / 10);
  await page.mouse.up();
};
const zoomOut = async (page, notches) => {
  await page.mouse.move(480, 270);
  for (let i = 0; i < notches; i++) await page.mouse.wheel(0, 300);
};

/** Run a job again (up to three times) when the page reloads under it. */
async function retried(what, job) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await job();
    } catch (error) {
      if (attempt === 3) throw error;
      console.log(`${what}: ${error.message.split('\n')[0]}; trying again`);
    }
  }
}

const results = {};
try {
  for (const run of RUNS) {
    const dir = `${outRoot}${run.name}/`;
    mkdirSync(dir, { recursive: true });
    results[run.name] = await retried(run.name, async () => {
      const page = await openAt(run.from);
      try {
        await showView(page, run.view);
        await page.waitForTimeout(SETTLE_MS);
        const view = await page.evaluate(() => window.bartsim.cameras.current);
        if (view !== run.view) throw new Error(`the view is ${view}`);
        let frame = 0;
        for (let s = run.from; s <= run.to; s += run.step) {
          // Vite reloads the page when anyone saves a file in sim/src; the held position is then gone.
          if (!(await page.evaluate((x) => window.heldS !== undefined && ((window.heldS = x), true), s))) throw new Error('the page reloaded');
          await twoFrames(page);
          await page.screenshot({ path: `${dir}${String(frame++).padStart(3, '0')}_s${Math.round(s)}.jpg`, quality: 75 });
        }
        if ((await page.evaluate(() => window.bartsim.cameras.current)) !== view) throw new Error('the view changed during the run');
        return { frames: frame, view };
      } finally {
        await page.context().close();
      }
    });
    console.log(run.name, results[run.name]);
  }

  if (!only || only === 'free_camera') results.frameTimes = await retried('orbit and frame times', orbitAndTiming);
} finally {
  writeFileSync(`${outRoot}results${only ? `_${only}` : ''}.json`, JSON.stringify({ results, log }, null, 2));
  await browser.close();
}
console.log(log.length ? log.join('\n') : 'no page errors');

/**
 * The free camera in the open air, then in the bore: dragged sideways (it stays inside), zoomed
 * out of the tunnel from above (it shows the tunnels from outside), then the frame time of each view.
 */
async function orbitAndTiming() {
  const dir = `${outRoot}free_camera/`;
  mkdirSync(dir, { recursive: true });
  const shots = [
    [1100, 'open_start', async () => {}],
    [1100, 'open_orbit', (page) => drag(page, 300, 0)],
    [1100, 'open_zoomed_out', (page) => zoomOut(page, 8)],
    [1800, 'tunnel_start', async () => {}],
    [1800, 'tunnel_dragged_sideways', (page) => drag(page, 300, 0)],
    [1800, 'tunnel_zoomed_out_above', async (page) => (await drag(page, 0, 250), zoomOut(page, 8))],
    [1800, 'tunnel_far_out', (page) => zoomOut(page, 5)],
    [2300, 'station_start', async () => {}],
    [2300, 'station_zoomed_out_above', async (page) => (await drag(page, 0, 250), zoomOut(page, 8))],
  ];
  const timing = {};
  let page = null;
  try {
    for (const [s, name, act] of shots) {
      if ((await page?.evaluate(() => window.heldS)) !== s) {
        await page?.context().close();
        page = await openAt(s);
        await page.keyboard.press('KeyV');
        await page.waitForTimeout(SETTLE_MS);
      }
      await act(page);
      await page.waitForTimeout(700);
      if (!(await page.evaluate(() => window.heldS !== undefined))) throw new Error('the page reloaded');
      await page.screenshot({ path: `${dir}${name}.jpg`, quality: 75 });
    }
    // Frame time in each view, in the open air and in a tunnel.
    for (const s of [1100, 1800]) {
      await page.evaluate((x) => (window.heldS = x), s);
      for (const view of ['cab', 'outside', 'passenger', 'trackside']) {
        await showView(page, view);
        await page.waitForTimeout(1500);
        timing[`s${s}_${view}`] = await frameTimes(page);
      }
    }
    console.log(timing);
    return timing;
  } finally {
    await page?.context().close();
  }
}
