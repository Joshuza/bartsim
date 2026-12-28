// Whole-line smoke test: drive a line in automatic at high speed, both ways, and list every page
// error (with its stack), every file that did not load, and any long stop in the drive.
// Exits with 1 if it found anything.
//
//   SIM_URL=http://localhost:5185/ node scripts/line-smoke.mjs [line] [north|south] [from s] [to s]
//
// BROWSER_LOCK=data/.browser2.lock lets a second run go on beside the first.
// The line is driven in legs of LEG_M, a fresh page each, at SPEED times real time, with people,
// other trains and sound on. Without from and to it is the whole Red Line. Each leg takes the browser lock only for itself, so other checks get
// their turn. Writes data/perf/smoke_<line>_<direction>.json.
import { spawnSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

// The whole Red Line each way, from just behind the first stop to the last platform (metres along that way's own track).
const WHOLE = { north: ['-18500', '41500'], south: ['400', '60500'] };
const [line = 'red', direction = 'north', from = WHOLE[direction]?.[0], to = WHOLE[direction]?.[1]] = process.argv.slice(2);
function stop(message) {
  console.error(message);
  process.exit(1);
}
if (line.startsWith('-') || !WHOLE[direction]) stop('usage: node scripts/line-smoke.mjs [line] [north|south] [from s] [to s]');
if (!(Number(from) < Number(to))) stop(`nothing to drive from s ${from} to s ${to}`);
const base = await simAddress();
const root = new URL('../../', import.meta.url).pathname;
const LEG_M = 6000;
const SPEED = 8;
const LEG_TIMEOUT_MS = 240000;

async function leg(s0, s1) {
  const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required', '--mute-audio'] });
  const found = [];
  try {
    const page = await browser.newPage({ viewport: { width: 960, height: 600 } });
    await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
    const at = () => page.evaluate(() => Math.round(window.bartsim?.run.train.s ?? NaN)).catch(() => null);
    page.on('pageerror', async (e) => found.push({ kind: 'error', s: await at(), message: e.message, stack: e.stack?.split('\n').slice(0, 8) }));
    page.on('console', async (m) => m.type() === 'error' && !/vite|websocket/i.test(m.text()) && found.push({ kind: 'console', s: await at(), message: m.text().slice(0, 300), url: m.location().url }));
    page.on('response', async (r) => r.status() >= 400 && found.push({ kind: 'missing', s: await at(), message: `${r.status()} ${r.url()}` }));
    await page.goto(`${base}?line=${line}&direction=${direction}&s=${s0}&mode=auto&speed=${SPEED}`);
    await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
    const began = Date.now();
    const ended = (s) => ({ from: s0, reached: Math.round(s), seconds: Math.round((Date.now() - began) / 1000), found });
    let s = s0;
    let lastMoved = Date.now();
    while (s < s1 && Date.now() - began < LEG_TIMEOUT_MS) {
      await page.waitForTimeout(1000);
      const now = await page.evaluate(() => ({ s: window.bartsim.run.train.s, phase: window.bartsim.run.phase }));
      if (now.s !== s) lastMoved = Date.now();
      s = now.s;
      if (now.phase === 'finished') return ended(s);
      if (Date.now() - lastMoved > 40000) {
        found.push({ kind: 'stuck', s: Math.round(s), message: `no movement for 40 s in phase ${now.phase}` });
        return ended(s);
      }
    }
    // A slow computer runs out of time short of the end, and the rest was not checked.
    if (s < s1) found.push({ kind: 'cut short', s: Math.round(s), message: `${Math.round(s1 - s)} m not driven in ${LEG_TIMEOUT_MS / 1000} s` });
    return ended(s);
  } catch (error) {
    return { from: s0, found: [...found, { kind: 'check failed', message: String(error).slice(0, 300) }] };
  } finally {
    await browser.close();
  }
}

if (process.env.ONE_LEG) {
  console.log(JSON.stringify(await leg(Number(from), Number(to))));
} else {
  const legs = [];
  for (let s = Number(from); s < Number(to); s += LEG_M) {
    const end = Math.min(s + LEG_M + 300, Number(to));
    const { stdout, stderr } = spawnSync('lockf', ['-k', `${root}${process.env.BROWSER_LOCK ?? 'data/.browser.lock'}`, process.execPath, import.meta.filename, line, direction, s, end], { env: { ...process.env, ONE_LEG: '1' }, encoding: 'utf8' });
    const result = JSON.parse(stdout.trim().split('\n').at(-1) || JSON.stringify({ from: s, found: [{ kind: 'check failed', message: stderr.slice(0, 300) }] }));
    legs.push(result);
    console.log(`${result.from} to ${result.reached} in ${result.seconds} s: ${result.found.length ? '' : 'clean'}`);
    for (const f of result.found) console.log('  ', f.kind, f.s ?? '', f.message, f.stack?.slice(1, 4).join(' ') ?? '');
    writeFileSync(`${root}data/perf/smoke_${line}_${direction}.json`, JSON.stringify(legs, null, 1));
  }
  if (legs.some((l) => l.found.length)) process.exitCode = 1;
}
