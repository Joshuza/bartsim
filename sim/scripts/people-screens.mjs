// Browser check for the passengers on the platforms (src/people.js): the cab view at the same
// places as film frames at Glen Park, Montgomery St and Embarcadero, put beside those frames;
// an arrival at Montgomery St under automatic operation with people arriving, queueing, boarding
// and stepping off (cab and outside views); and frame times standing at Montgomery St and Embarcadero with the
// doors open, people on and off.
//
//   npx vite --port 5190 --strictPort                          (in another terminal)
//   node scripts/people-screens.mjs [port] [film|arrival|perf|late|missed]
// Screenshots go to ../data/sim_screens/people/, with frame times in people_perf.json.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const port = process.argv[2] ?? '5190';
const only = process.argv[3]; // 'film', 'arrival' or 'perf' runs one part; 'late' and 'missed' run only on request
const BASE = `http://localhost:${port}/`;
const outDir = new URL('../../data/sim_screens/people/', import.meta.url).pathname;
const alignment = JSON.parse(readFileSync(new URL('../../assets/sf/film_alignment.json', import.meta.url)));
const FRAME_SAMPLE_MS = 4000;
// Film frames with people in view (docs/footage-map.md), named after their station.
const FILM_VIEWS = [
  ['glen_park', 30143],
  ['montgomery', 44273],
  ['montgomery', 44386],
  ['embarcadero', 46252],
  ['embarcadero', 46345],
];

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'],
});
const log = [];

async function open(query) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 810 }, deviceScaleFactor: 1 });
  await context.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true })));
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('console', (m) => ['error', 'warning'].includes(m.type()) && log.push(`[${m.type()}] ${m.text()}`));
  page.on('pageerror', (e) => log.push(`[pageerror] ${e.message}`));
  await page.goto(`${BASE}?${query}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 180000 });
  await page.evaluate(() => (document.getElementById('hud').hidden = true));
  return page;
}

/** Wait until the people near the train have been placed (their count stops changing). */
async function settle(page) {
  let last = -1;
  for (let i = 0; i < 40; i++) {
    await page.waitForTimeout(1000);
    const count = await page.evaluate(() => window.bartsim?.people?.count ?? -1);
    if (count === last && count >= 0 && i > 4) return count;
    last = count;
  }
  return last;
}

function frameTimes(page) {
  return page.evaluate(async (ms) => {
    const times = [];
    let last = await new Promise(requestAnimationFrame);
    const t0 = last;
    while (last - t0 < ms) {
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    const { renderer } = window.bartsim;
    return {
      meanMs: +(times.reduce((a, b) => a + b, 0) / times.length).toFixed(2),
      p95Ms: +times[Math.floor(times.length * 0.95)].toFixed(2),
      drawCalls: renderer.info.render.calls,
      triangles: renderer.info.render.triangles,
      people: window.bartsim?.people?.count ?? 0,
    };
  }, FRAME_SAMPLE_MS);
}

// 1. The cab where the film's camera was, standing (manual, handle at coast), to set beside the film frames.
for (const [name, frame] of only && only !== 'film' ? [] : FILM_VIEWS) {
  const s = alignment.arclength_m[frame - alignment.first_frame] + 0.84; // the train's front is 0.84 m ahead of the eye (config.js CAR.eye)
  const page = await open(`s=${s.toFixed(1)}&mode=manual&time=19:00`); // 19:00, the film's hour (src/peoplePlacement.js FILM_HOUR)
  const count = await settle(page);
  await page.screenshot({ path: `${outDir}film_${name}_${frame}.png` });
  log.push(`film view ${name} ${frame}: s ${s.toFixed(1)}, ${count} people`);
  await page.context().close();
}

// 2. An arrival at Montgomery St under automatic operation: people coming down the
// escalator, lining up at the doors, getting off first, then boarding, seen from the cab and from
// the free camera over the near platform beside the train. Counts of what everyone is doing, by side.
const STATES = ['arriving', 'waiting', 'queueing', 'queued', 'alighting', 'boarding', 'running', 'missed'];
async function states(page, label) {
  const where = await page.evaluate(() => window.bartsim?.people?.where() ?? []);
  const here = where.filter((p) => p.station === 'Montgomery Street');
  const side = (s) => STATES.map((k) => [k, here.filter((p) => p.side === s && p.state === k).length]).filter(([, n]) => n).map(([k, n]) => `${n} ${k}`).join(', ');
  const sliding = here.filter((p) => p.state !== 'waiting' && p.state !== 'queued' && p.clip && !/walk|run|idle/.test(p.clip));
  log.push(`${label}: near ${side('near')}; far ${side('far')}${sliding.length ? `; ${sliding.length} moving without a walking clip` : ''}`);
}
if (!only || only === 'arrival') {
  const page = await open('s=9500&mode=auto&time=19:00');
  await settle(page);
  await states(page, 'approaching');
  await page.waitForFunction(() => window.bartsim?.run?.train.s > 9640, null, { timeout: 120000 });
  await page.screenshot({ path: `${outDir}arrive_montgomery_cab.png` });
  await page.waitForFunction(() => window.bartsim?.run?.doors === 'open', null, { timeout: 120000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${outDir}doors_open_montgomery_cab.png` });
  await states(page, 'doors open 2.5 s, cab');
  await page.keyboard.press('v');
  // the free camera at head height over the near platform, 40 m behind the cab, looking along the train's doors
  await page.evaluate(() => {
    const { track, cameras, run } = window.bartsim;
    const s = run.train.s - 40;
    const [x, y, z] = track.at(s);
    const [x2, , z2] = track.at(s + 1);
    const left = { x: z2 - z, z: -(x2 - x) };
    cameras.orbitFrom({ x: x + left.x * 3.3, y: y + 1.07 + 1.9, z: z + left.z * 3.3 });
  });
  let since = 2.5;
  for (const t of [4, 6, 9, 13, 18, 24]) {
    await page.waitForTimeout((t - since) * 1000);
    since = t;
    await states(page, `doors open ${t} s (${await page.evaluate(() => window.bartsim?.run?.doors)})`);
    await page.screenshot({ path: `${outDir}doors_open_montgomery_${t}s.png` });
  }
  for (let i = 0; i < 6; i++) {
    await page.waitForTimeout(5000);
    await states(page, `later +${5 * (i + 1)} s (${await page.evaluate(() => window.bartsim?.run?.doors)})`);
  }
  await page.screenshot({ path: `${outDir}after_montgomery.png` });
  await page.context().close();
}

// 2b. Late runners: an automatic run from before Powell St to Embarcadero at 17:30, sampled every
// second. The first runners seen are photographed from the free camera beside them.
if (only === 'late') {
  const page = await open('s=8700&mode=auto&time=17:30');
  await settle(page);
  let shots = 0;
  const seen = new Map(); // what became of each runner: running, then boarding (made it) or missed
  for (let i = 0; i < 480; i++) {
    await page.waitForTimeout(1000);
    if (await page.evaluate(() => window.bartsim?.run?.phase === 'finished')) break;
    const where = await page.evaluate(() => window.bartsim?.people?.where() ?? []);
    const runners = where.filter((q) => q.late);
    for (const p of runners) seen.set(`${p.station} ${p.side} side`, p.state);
    const runner = runners.find((q) => q.u < 1.5);
    if (!runner || shots >= 8) continue;
    await page.evaluate(({ s, l, u }) => {
      const { track, cameras } = window.bartsim;
      const [x, y, z] = track.at(s - 6);
      const [x2, , z2] = track.at(s - 5);
      const left = { x: z2 - z, z: -(x2 - x) };
      cameras.orbitFrom({ x: x + left.x * (l + 1.5), y: y + u + 1.8, z: z + left.z * (l + 1.5) });
    }, runner);
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${outDir}late_${shots++}_${runner.state}.png` });
    log.push(`late runner: ${runner.station} ${runner.side} side, ${runner.state}, player's doors ${await page.evaluate(() => window.bartsim?.run?.doors)}`);
  }
  log.push(...[...seen].map(([k, v]) => `runner at ${k}: last seen ${v}`));
  await page.context().close();
}

// 2c. The operator shutting the doors on a runner: semi-automatic, standing at Civic Center, the
// doors opened and, as soon as somebody runs for them, shut. Repeated until one has been seen.
if (only === 'missed') {
  const page = await open('s=7800&mode=semi&time=17:30');
  await settle(page);
  const lateOnes = () => page.evaluate(() => (window.bartsim?.people?.where() ?? []).filter((q) => q.late)).catch(() => []);
  await page.waitForFunction(() => window.bartsim?.run?.atMark, null, { timeout: 180000 });
  for (let cycle = 0; cycle < 10; cycle++) {
    await page.waitForFunction(() => window.bartsim?.run?.doors === 'closed', null, { timeout: 60000 });
    await page.keyboard.press('KeyO');
    let runner = null;
    for (let i = 0; i < 20 && !runner; i++) {
      await page.waitForTimeout(1000);
      runner = (await lateOnes()).find((q) => q.state === 'running');
    }
    await page.keyboard.press('KeyX');
    if (!runner) continue;
    const states = [];
    for (let i = 0; i < 20; i++) {
      await page.waitForTimeout(1000);
      const now = await lateOnes();
      states.push(now.map((q) => q.state).join('+') || 'gone');
      const missed = now.find((q) => q.state === 'missed');
      if (missed && !states.includes('shot')) {
        await page.evaluate(({ s, l, u }) => {
          const { track, cameras } = window.bartsim;
          const [x, y, z] = track.at(s - 6);
          const [x2, , z2] = track.at(s - 5);
          const left = { x: z2 - z, z: -(x2 - x) };
          cameras.orbitFrom({ x: x + left.x * (l + 1.5), y: y + u + 1.8, z: z + left.z * (l + 1.5) });
        }, missed);
        await page.waitForTimeout(300);
        await page.screenshot({ path: `${outDir}missed_runner.png` });
        states.push('shot');
      }
    }
    log.push(`doors shut on a runner (cycle ${cycle}): ${states.join(', ')}`);
    break;
  }
  await page.context().close();
}

// 3. Frame times standing mid-platform with the crowd ahead in view, people on and off. (At the
// stopping mark the crowd is behind the cab, and Embarcadero's stop ends the run.)
const perf = {};
for (const [name, s] of only && only !== 'perf' ? [] : [['montgomery', 9663.1], ['embarcadero', 10229.9]]) {
  for (const people of [1, 0]) {
    const page = await open(`s=${s}&mode=manual&time=17:30&people=${people}`); // 17:30, the busiest hour: the most people
    await settle(page);
    perf[`${name}_people_${people ? 'on' : 'off'}`] = await frameTimes(page);
    if (people) await page.screenshot({ path: `${outDir}perf_${name}_cab.png` });
    await page.context().close();
  }
}
if (Object.keys(perf).length) writeFileSync(`${outDir}people_perf.json`, JSON.stringify(perf, null, 1));
writeFileSync(`${outDir}log.txt`, log.join('\n'));
console.log(JSON.stringify(perf, null, 1));
console.log(log.filter((l) => !l.includes('GPU stall')).slice(0, 40).join('\n'));
await browser.close();
