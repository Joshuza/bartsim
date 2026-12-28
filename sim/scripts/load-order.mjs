// What the page downloads, and when, as a first visitor on an ordinary connection sees it.
//   node scripts/load-order.mjs [folder ...] [--rounds=3] [--files] [--serve]    builds made with base /bartsim/; default ../data/site
// Each folder is served the way GitHub Pages serves the site: every file gzipped and kept ten
// minutes by the browser, each model as its optimized copy. A file a build does not hold comes
// from ../assets, so a bare build of the code can be measured without copying the models.
//
// Several folders are visited in turn each round, so a busy computer slows them alike.
// Three visitors, each with an empty cache, on 20 Mbit/s with 40 ms of delay:
//   quick    presses Play and Drive as soon as they answer
//   first    looks at the menu for three seconds and at Play for three, then drives
//   browsing looks at the menu until everything loaded ahead is in, then drives
// For each: when the menu answers a key, when the train can be driven, the bytes and requests up
// to each, how the loading bar moved, and every file that was downloaded more than once.
import { existsSync, readFileSync, statSync } from 'node:fs';
import http from 'node:http';
import { join, resolve } from 'node:path';
import { gzipSync } from 'node:zlib';
import { chromium } from 'playwright';
import { BASE } from './site-address.mjs';
import { modelFile, siteIndex } from './site-index.mjs';
import { passFirstQuestion, pickTrip, pressDrive } from './pick-trip.mjs';

const ASSETS = resolve('../assets');
const PORT = Number(process.env.PORT ?? 5208);
const LINE = { offline: false, downloadThroughput: 20e6 / 8, uploadThroughput: 5e6 / 8, latency: 40 };
const QUIET_MS = 2500; // nothing new asked for or finished this long: loading ahead is over
const LIMIT_MS = 150_000;
const LOOKING_MS = 3000;
const TYPES = { html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', woff2: 'font/woff2', jpg: 'image/jpeg', webp: 'image/webp', avif: 'image/avif', glb: 'model/gltf-binary', mp4: 'video/mp4' };

const readJson = (path) => JSON.parse(readFileSync(join(ASSETS, path), 'utf8'));
const optimized = readJson('optimized.json').files;
const { models } = readJson('sf/models.json');
const landmarks = readJson('landmarks/landmarks.json').landmarks.flatMap(({ near, far }) => [near, far]);
const urls = [...models.map((m) => m.url), 'train/fotf_d_car.glb', 'train/fotf_e_car.glb', 'people/people.glb', 'sf/road_vehicles.glb', ...landmarks];
const index = JSON.stringify(siteIndex(ASSETS, optimized, urls));

/** The bytes the site would send for a path, or null. */
function siteFile(folder, path) {
  if (existsSync(join(folder, path)) && statSync(join(folder, path)).isFile()) return readFileSync(join(folder, path));
  if (path === 'optimized.json') return Buffer.from(index);
  if (!existsSync(join(ASSETS, path))) return null;
  return readFileSync(join(ASSETS, path.endsWith('.glb') ? modelFile(ASSETS, path, optimized[path]).from : path));
}

const isFilm = (path) => path.endsWith('.mp4'); // packed already
const packs = {}; // each folder's files, gzipped once for as long as they stay the same
/** When a file last changed: one replaced while the server runs (a recording takes half an hour) is read again. */
const changedAt = (folder, path) => [folder, ASSETS].map((from) => statSync(join(from, path), { throwIfNoEntry: false })?.mtimeMs ?? 0).join();
function serve(folder) {
  const packed = (packs[folder] ??= new Map());
  const server = http.createServer((request, response) => {
    const path = decodeURIComponent(request.url.split('?')[0]).replace(BASE, '') || 'index.html';
    const changed = changedAt(folder, path);
    if (packed.get(path)?.changed !== changed) {
      const bytes = siteFile(folder, path);
      packed.set(path, { changed, body: bytes && (isFilm(path) ? bytes : gzipSync(bytes, { level: 5 })) });
    }
    const { body } = packed.get(path);
    if (!body) return response.writeHead(404).end();
    response.writeHead(200, { 'content-type': TYPES[path.split('.').pop()] ?? 'application/octet-stream', ...(!isFilm(path) && { 'content-encoding': 'gzip' }), 'content-length': body.length, 'cache-control': 'max-age=600' });
    return response.end(request.method === 'HEAD' ? undefined : body);
  });
  return new Promise((done) => server.listen(PORT, () => done(server)));
}

/** Everything the page and its workers download, with the moment each file was in. */
async function watchNetwork(page) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', LINE);
  const open = new Map();
  const files = [];
  cdp.on('Network.requestWillBeSent', ({ requestId, request }) => open.set(requestId, { url: request.url.replace(/^https?:\/\/[^/]+/, '').replace(BASE, ''), method: request.method, bytes: 0, cached: false }));
  cdp.on('Network.requestServedFromCache', ({ requestId }) => open.get(requestId) && (open.get(requestId).cached = true));
  cdp.on('Network.responseReceived', ({ requestId, response }) => open.get(requestId) && response.fromDiskCache && (open.get(requestId).cached = true));
  cdp.on('Network.dataReceived', ({ requestId, encodedDataLength }) => open.get(requestId) && (open.get(requestId).bytes += encodedDataLength));
  const end = ({ requestId }) => {
    const file = open.get(requestId);
    open.delete(requestId);
    if (file && !/^(data|blob):/.test(file.url)) files.push({ ...file, at: Date.now() });
  };
  cdp.on('Network.loadingFinished', end);
  cdp.on('Network.loadingFailed', end);
  return { files, underWay: () => [...open.values()].filter((f) => !/^(data|blob):/.test(f.url)).length };
}

/** Bytes and requests up to a moment. */
function soFar(files, from, at = Date.now()) {
  const sent = files.filter((f) => f.at <= at && !f.cached);
  return { s: ((at - from) / 1000).toFixed(1), MB: (sent.reduce((sum, f) => sum + f.bytes, 0) / 1e6).toFixed(2), requests: sent.length };
}

/** Press Down until the menu moves to its second entry: from then on it answers. */
async function menuAnswers(page) {
  await page.waitForFunction(() => {
    const title = document.getElementById('title');
    if (!title || title.hidden || document.activeElement?.closest?.('#title') !== title) return false;
    return Number(getComputedStyle(document.getElementById('curtain')).opacity) < 0.5; // the menu can be read
  }, null, { timeout: LIMIT_MS, polling: 50 });
  const focused = () => page.evaluate(() => document.activeElement.textContent.trim());
  const first = await focused();
  while ((await focused()) === first) await page.keyboard.press('ArrowDown');
}

async function visit(browser, kind) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text().slice(0, 200)));
  const net = await watchNetwork(page);
  const started = Date.now();
  await page.goto(`http://localhost:${PORT}${BASE}`, { waitUntil: 'commit', timeout: LIMIT_MS });
  await passFirstQuestion(page, { timeout: LIMIT_MS });
  await menuAnswers(page);
  const steps = { 'menu answers': soFar(net.files, started) };
  if (kind === 'browsing') {
    for (let since = Date.now(), seen = -1; Date.now() - since < QUIET_MS; await page.waitForTimeout(100)) {
      const now = net.files.length + net.underWay() / 1000;
      if (now !== seen || net.underWay()) [since, seen] = [Date.now(), now];
    }
    steps['loaded ahead'] = soFar(net.files, started, Math.max(...net.files.map((f) => f.at)));
  }
  if (kind === 'first') await page.waitForTimeout(LOOKING_MS);
  await page.click('#title [data-open="play"]');
  if (kind === 'first') await page.waitForTimeout(LOOKING_MS);
  await page.waitForFunction(() => document.getElementById('trip').dataset.state === 'ready', null, { timeout: LIMIT_MS, polling: 50 });
  await pickTrip(page);
  const pressed = Date.now();
  await pressDrive(page);
  steps['Drive pressed'] = soFar(net.files, started, pressed);
  const bar = [];
  for (;;) {
    const [percent, label, driving] = await page.evaluate(() => [document.getElementById('loading-percent').textContent, document.getElementById('loading-now').textContent, Boolean(window.bartsim) && !document.querySelector('.screen:not([hidden])')]);
    if (bar.at(-1)?.percent !== percent) bar.push({ percent, label, s: ((Date.now() - pressed) / 1000).toFixed(1) });
    if (driving) break;
    if (Date.now() - pressed > LIMIT_MS) throw new Error(`no drive after ${LIMIT_MS / 1000} s: the loading bar stands at ${percent}, ${label}`);
    await page.waitForTimeout(50);
  }
  steps.driving = { ...soFar(net.files, started), 'after Drive': ((Date.now() - pressed) / 1000).toFixed(1) };
  const counts = new Map();
  for (const f of net.files) if (f.method === 'GET' && !f.cached && f.bytes) counts.set(f.url, (counts.get(f.url) ?? 0) + 1);
  await context.close();
  return { steps, bar, twice: [...counts].filter(([, n]) => n > 1).map(([url, n]) => `${url} x${n}`), files: net.files, errors };
}

/** The middle one of several numbers. */
const median = (values) => values.map(Number).sort((a, b) => a - b)[Math.floor(values.length / 2)];

/** One row per step: the middle value of every round. */
function summary(visits) {
  const steps = Object.keys(visits[0].steps);
  const middle = (step) => Object.fromEntries(Object.keys(visits[0].steps[step]).map((key) => [key, median(visits.map((v) => v.steps[step][key]))]));
  return Object.fromEntries(steps.map((step) => [step, middle(step)]));
}

const args = process.argv.slice(2);
const rounds = Number(args.find((a) => a.startsWith('--rounds='))?.split('=')[1] ?? 1);
const given = args.filter((a) => !a.startsWith('--'));
const folders = given.length ? given : ['../data/site'];
if (args.includes('--serve')) {
  await serve(resolve(folders[0])); // for the other check scripts: SIM_URL=http://localhost:5208/bartsim/
  await new Promise(() => {});
}
const results = new Map();
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
for (let round = 0; round < rounds; round++) {
  for (const kind of ['quick', 'first', 'browsing']) {
    for (const folder of folders) {
      const server = await serve(resolve(folder));
      const key = `${folder}, ${kind}`;
      const seen = await visit(browser, kind);
      results.set(key, [...(results.get(key) ?? []), seen]);
      console.log(`round ${round + 1}, ${key}:`, JSON.stringify(seen.steps)); // kept if the run is cut short
      server.closeAllConnections();
      server.close();
    }
  }
}
await browser.close();
for (const [key, visits] of results) {
  const { bar, files } = visits[0];
  console.log(`\n== ${key}, the middle of ${visits.length}`);
  console.table(summary(visits));
  console.log('bar:', bar.filter((_, i) => i % Math.ceil(bar.length / 12) === 0 || i === bar.length - 1).map((b) => `${b.percent} at ${b.s} s`).join(', '));
  console.log('last on the bar:', bar.slice(-4).map((b) => `${b.label} ${b.percent} at ${b.s} s`).join(', '));
  console.log('downloaded twice:', [...new Set(visits.flatMap((v) => v.twice))].join(', ') || 'nothing');
  const errors = [...new Set(visits.flatMap((v) => v.errors))];
  if (errors.length) console.log('errors:', errors.slice(0, 6).join('\n        '));
  if (args.includes('--files')) for (const f of files.filter((x) => !x.cached).sort((a, b) => b.bytes - a.bytes).slice(0, 25)) console.log(`   ${(f.bytes / 1e6).toFixed(2)} MB ${f.url}`);
}
