// Takes the picture of each Red Line station that the Play screen shows (src/ui/stationPicture.js): a frame of the game with a train in, people waiting and no panels, from a spot chosen for that
// station in station-spots.mjs.
// Run it again whenever a station's model changes.
//   node scripts/station-pictures.mjs take [R10 ...]   into ../assets/ui/stations/<code>.avif
//   node scripts/station-pictures.mjs try [R10 ...]    every spot listed for a station, as a sheet to choose from
//                                                      in ../data/station_pictures/
// Codes are BART's, as on the map (R10 is Ashby); none means all 24. It serves the game itself, or uses the one at
// SIM_URL. About ten stations take seven minutes.
//
// The page's clock is turned by hand (reel-page.js), so every frame is drawn however busy the Mac is.
import { mkdirSync, statSync } from 'node:fs';
import { chromium } from 'playwright';
import sharp from 'sharp';
import { createServer } from 'vite';
import { handClock, takeCamera } from './reel-page.js';
import { SPOTS, TRIAL_SPOTS } from './station-spots.mjs';

const [command, ...asked] = process.argv.slice(2);
const codes = [...new Set(asked)];
const BUILT = process.env.PICTURES_DIR ?? new URL('../../assets/ui/', import.meta.url).pathname;
const SHEETS = process.env.SHEETS_DIR ?? new URL('../../data/station_pictures/', import.meta.url).pathname;
const [WIDTH, HEIGHT] = [1920, 1080];
const KEPT_WIDTH = 1280;
const RATIO = 2; // drawn twice the size and scaled down, for smooth edges
const TIMES = { north: '17:30', south: '07:30' }; // the peak each way, when its side of the platforms is fullest
const LOAD_LIMIT_MS = 120_000;
const SETTLE_FRAMES = 90; // three seconds: the crowd comes out a few people a frame
const AVIF_QUALITY = 50;

if (!['take', 'try'].includes(command)) throw new Error('Say take or try, then the stations, if not all');
const unknown = codes.filter((code) => !SPOTS[code]);
if (unknown.length) throw new Error(`No station ${unknown.join(', ')}; the codes are ${Object.keys(SPOTS).join(' ')}`);

const trialSpots = (code) => TRIAL_SPOTS[code] ?? TRIAL_SPOTS.any;
/** The train a station's picture is taken from, as 'north 17:30 fotf'. For a trial its first spot says which. */
function trainsOf(code) {
  const { direction = 'north', time = TIMES[direction] } = command === 'take' ? SPOTS[code] : Object.values(trialSpots(code))[0];
  return [`${direction} ${time} fotf`];
}
// each is the game opened anew; a spot that names its own hour (Balboa Park at noon) adds its own
const TRAINS = [...new Set((codes.length ? codes : Object.keys(SPOTS)).flatMap(trainsOf))];

/** The game on a free port of its own, not reloading when a file changes. */
async function serveGame() {
  const server = await createServer({ root: new URL('..', import.meta.url).pathname, cacheDir: 'node_modules/.vite-pictures', server: { port: 5209, strictPort: false, hmr: false, watch: null }, logLevel: 'error' });
  await server.listen();
  return { url: `http://localhost:${server.httpServer.address().port}/`, close: () => server.close() };
}

/** Open the game at the start of the line, its clock held and the camera ours. */
async function openGame(browser, game, direction, time, train) {
  const page = await (await browser.newContext({ viewport: { width: WIDTH, height: HEIGHT }, deviceScaleFactor: RATIO })).newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('pageerror', (error) => console.log(`page error: ${error.message}`));
  await page.addInitScript(() => localStorage.setItem('bartsim.settings', JSON.stringify({ renderQuality: 'high', frameRate: 'screen', muted: true, seenIntro: true })));
  await page.addInitScript(handClock);
  await page.goto(`${game}?line=red&direction=${direction}&from=${direction === 'north' ? 'Millbrae' : 'Richmond'}&play=1&mode=manual&time=${time}&train=${train}`);
  await page.waitForFunction(() => window.bartsim && !document.querySelector('.screen:not([hidden])') && getComputedStyle(document.getElementById('curtain')).opacity === '0', null, { timeout: LOAD_LIMIT_MS });
  await page.evaluate(() => window.reel.holdClock());
  await page.evaluate(takeCamera, true);
  return page;
}

const stationsOf = (page) =>
  page.evaluate(() => {
    const { track } = window.bartsim;
    return track.stations.map((st) => ({ code: st.gtfs_stop_id.split('-')[0], name: st.name, side: st.platform_side ?? 'left', centre: st.s_center, mark: track.stopPoint(st) }));
  });

/** Stand the train with its front at s, and wait until every model for that place is in and the crowd is out. */
const standAt = (page, s, frames) =>
  page.evaluate(async ({ s, frames, limitMs }) => {
    const { run, models, landmarks } = window.bartsim;
    const step = async (ms) => {
      Object.assign(run.train, { s, v: 0 });
      window.reel.step(ms);
      await new Promise((done) => setTimeout(done));
    };
    const coming = () => {
      const last = new Map(models.timeline.map(({ url, event }) => [url, event]));
      return [...last].filter(([, event]) => event === 'request').length;
    };
    const started = Date.now();
    for (let known = -1; known !== models.timeline.length && Date.now() - started < limitMs;) { // until a whole pass brings nothing new
      known = models.timeline.length;
      for (let calm = 0; calm < 25 && Date.now() - started < limitMs; calm = coming() ? 0 : calm + 1) {
        await step(1);
        await new Promise((done) => setTimeout(done, 40));
      }
      await landmarks.settled();
      for (let i = 0; i < frames; i++) await step(1000 / 30);
    }
  }, { s, frames, limitMs: LOAD_LIMIT_MS });

/** One frame from a spot, straight from the canvas. The spot is measured from the platform's middle, along and to its side. */
async function frameFrom(page, station, { at, look, fov }) {
  const toSide = ([ahead, across, up]) => [ahead, station.side === 'right' ? -across : across, up];
  const pose = { at: toSide(at), look: toSide(look), fov, rides: false };
  const data = await page.evaluate(async ({ pose, origin }) => {
    Object.assign(window.reel, { pose, origin });
    for (let i = 0; i < 3; i++) window.reel.step(1); // what is hidden or shown by the view follows a frame later
    const blob = await new Promise((done) => document.getElementById('view').toBlob(done, 'image/png'));
    const url = await new Promise((done) => Object.assign(new FileReader(), { onload: (event) => done(event.target.result) }).readAsDataURL(blob));
    return url.slice(url.indexOf(',') + 1);
  }, { pose, origin: station.centre });
  return sharp(Buffer.from(data, 'base64')).resize(WIDTH, HEIGHT, { kernel: 'lanczos3' });
}

async function photograph(page, station, spot) {
  await standAt(page, station.mark + (spot.train ?? 0), spot.settle ?? SETTLE_FRAMES);
  return frameFrom(page, station, spot);
}

/** The spots tried for a station on one sheet, two across, each with its name in the corner. */
async function contactSheet(page, station) {
  const spots = Object.entries(trialSpots(station.code));
  const tiles = [];
  for (const [name, spot] of spots) {
    const label = Buffer.from(`<svg width="640" height="360"><rect width="${name.length * 11 + 16}" height="26" fill="#111"/><text x="8" y="19" font-family="Helvetica" font-size="17" fill="#fff">${name}</text></svg>`);
    const picture = await (await photograph(page, station, spot)).png().toBuffer(); // resized before the label goes on
    tiles.push(await sharp(picture).resize(640, 360).composite([{ input: label }]).png().toBuffer());
  }
  const path = `${SHEETS}${station.code}.jpg`;
  await sharp({ create: { width: 1280, height: 360 * Math.ceil(tiles.length / 2), channels: 3, background: '#000' } })
    .composite(tiles.map((input, k) => ({ input, left: (k % 2) * 640, top: Math.floor(k / 2) * 360 })))
    .jpeg({ quality: 85 })
    .toFile(path);
  return path;
}

async function keep(page, station) {
  const frame = await photograph(page, station, SPOTS[station.code]);
  const path = `${BUILT}stations/${station.code}.avif`;
  await sharp(await frame.png().toBuffer()).resize(KEPT_WIDTH).avif({ quality: AVIF_QUALITY, effort: 6 }).toFile(path);
  return path;
}

for (const folder of command === 'try' ? [SHEETS] : [`${BUILT}stations`]) mkdirSync(folder, { recursive: true });
const game = process.env.SIM_URL ? { url: process.env.SIM_URL, close() {} } : await serveGame();
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio'] });
try {
  for (const train of TRAINS) {
    const wanted = ({ code }) => (!codes.length || codes.includes(code)) && trainsOf(code).includes(train);
    const page = await openGame(browser, game.url, ...train.split(' '));
    for (const station of (await stationsOf(page)).filter(wanted)) {
      const path = await (command === 'try' ? contactSheet : keep)(page, station);
      console.log(`${station.code} ${station.name}: ${path}, ${(statSync(path).size / 1000).toFixed(0)} kB`);
    }
    await page.context().close();
  }
} finally {
  await browser.close();
  await game.close();
}
