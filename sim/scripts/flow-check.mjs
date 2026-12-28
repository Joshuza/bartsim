// Browser check that the game's front end just works: it walks the way a player does, from
// the title through loading to driving, opens the pause menu and
// every screen on it, and quits back to the title. It runs that walk in several setups and
// fails if anything goes wrong on the way.
//
//   fresh     a new browser profile: nothing cached
//   cached    the same profile again: files come from the browser cache
//   slow      a new profile on Chrome's "Slow 4G" connection (the DevTools preset); see SLOW_WATCH_S
//   missing   one station model and one sound answer 404; the game must still start
//   broken    the track's centerline answers 404; the game must say so plainly
//   results   a finished run: the results screen and both of its buttons
//   settings  the tabs of Settings with the keys and with the mouse, and a change that stays after a reload
//
// What counts as a failure: any console error or failed request that the setup did not
// cause on purpose, a loading bar that stops moving or goes backwards, a black screen or a
// screen that never appears, the black fade running twice for one change, a screen that
// flickers back after leaving, text drawn before its font has loaded, and a button that
// changes nothing when pressed.
//
//   npx vite --port 5181 --strictPort      (in another terminal; or point SIM_URL at a build)
//   node scripts/flow-check.mjs [setup ...]
//
// Screenshots of each step go to ../data/sim_screens/flow/<setup>/ (gitignored). The exit
// code is 1 if anything failed.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { passFirstQuestion, pickTrip, pressDrive } from './pick-trip.mjs';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const SETUPS = process.argv.slice(2).length ? process.argv.slice(2) : ['fresh', 'cached', 'missing', 'broken', 'results', 'settings', 'slow'];
const outRoot = new URL('../../data/sim_screens/flow/', import.meta.url).pathname;
// Chrome DevTools' "Slow 4G" preset, as Puppeteer defines it (PredefinedNetworkConditions):
// 1.6 Mbit/s down and 750 kbit/s up at 90 %, and 150 ms of latency times 3.75.
const SLOW_4G = { offline: false, downloadThroughput: ((1.6e6 / 8) * 0.9), uploadThroughput: ((750e3 / 8) * 0.9), latency: 150 * 3.75 };
const CURTAIN_LIFT_MS = 6000; // the longest the first curtain may take to lift: the font wait and the fade
const STUCK_S = 25; // a loading bar whose percentage and status line both stay put this long is stuck
const LOAD_LIMIT_S = 240; // seconds to finish loading at full speed
// On Slow 4G the whole first load (about 110 MB) would take over ten minutes and hold the shared
// browser lock that long. The check watches the bar on Slow 4G for this long, then lifts the
// throttle and lets loading finish, so it still ends in a playable game.
const SLOW_WATCH_S = 240;
const WALK_LIMIT_S = 600; // a walk that takes longer than this (plus its loading time) has hung
const SETTLE_MS = 900; // longer than the slowest fade in src/ui/base.css
const MISSING = { model: /\/sf\/stations\/balboa_park\.glb/, sound: /\/audio\/gen_crowd_a\.m4a/ };

const failures = [];
const check = (setup, what, ok, detail = '') => {
  const line = `${ok ? 'ok  ' : 'FAIL'} [${setup}] ${what}${ok || !detail ? '' : `: ${detail}`}`;
  console.log(line);
  if (!ok) failures.push(line);
  return ok;
};

// Runs in the page before its own scripts: keeps a timeline of the black curtain and of which
// screens are showing, so the check can see double fades and flicker after the fact.
function recordTimeline() {
  window.__timeline = [];
  const note = () => {
    const curtain = document.getElementById('curtain');
    const screens = [...document.querySelectorAll('.screen:not([hidden]):not(.leaving)')].map((s) => s.id).join(',');
    const entry = { t: performance.now(), curtain: Boolean(curtain?.classList.contains('on')), screens, fonts: [...document.fonts].every((face) => face.status === 'loaded') ? 'loaded' : 'loading' };
    const last = window.__timeline.at(-1);
    if (!last || last.curtain !== entry.curtain || last.screens !== entry.screens) window.__timeline.push(entry);
  };
  new MutationObserver(note).observe(document, { subtree: true, attributes: true, attributeFilter: ['class', 'hidden'] });
}

/** Problems in a timeline: the curtain closing again within a second of lifting, a screen back within a second of leaving. */
function timelineProblems(timeline) {
  const problems = [];
  let lifted = -Infinity;
  for (let i = 1; i < timeline.length; i++) {
    const [a, b] = [timeline[i - 1], timeline[i]];
    if (!a.curtain && b.curtain && b.t - lifted < 1000) problems.push(`the black fade ran twice at ${Math.round(b.t)} ms`);
    if (a.curtain && !b.curtain) {
      lifted = b.t;
      if (b.fonts !== 'loaded') problems.push(`the curtain lifted before the fonts had loaded at ${Math.round(b.t)} ms`);
    }
    const gone = a.screens.split(',').filter((id) => id && !b.screens.split(',').includes(id));
    for (const id of gone) {
      const back = timeline.slice(i + 1).find((e) => e.screens.split(',').includes(id));
      if (back && back.t - b.t < 1000) problems.push(`#${id} came back ${Math.round(back.t - b.t)} ms after leaving`);
    }
  }
  return problems;
}

// The play copy's server runs without Vite's websocket, so its pages log
// that the websocket did not connect. That is the server, not the game.
const DEV_SERVER_NOISE = /WebSocket|\[vite\]|Vite server/;

async function openPage(context, setup, expectedErrors = []) {
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const errors = [];
  const expected = (text) => DEV_SERVER_NOISE.test(text) || expectedErrors.some((pattern) => pattern.test(text));
  page.on('console', (m) => m.type() === 'error' && !expected(m.text() + (m.location()?.url ?? '')) && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(`page error: ${e.stack?.split('\n').slice(0, 3).join(' ') ?? e.message}`));
  page.on('response', (r) => r.status() >= 400 && !expected(r.url()) && errors.push(`${r.status()} ${r.url()}`));
  page.on('requestfailed', (r) => !expected(r.url()) && !/ERR_ABORTED/.test(r.failure()?.errorText) && errors.push(`failed ${r.url()} ${r.failure()?.errorText}`));
  // Requests still on their way, to say what a stuck loading bar is waiting for.
  const inFlight = new Set();
  page.inFlight = inFlight;
  page.on('request', (r) => inFlight.add(r.url()));
  page.on('requestfinished', (r) => inFlight.delete(r.url()));
  page.on('requestfailed', (r) => inFlight.delete(r.url()));
  await page.addInitScript(recordTimeline);
  const outDir = `${outRoot}${setup}/`;
  mkdirSync(outDir, { recursive: true });
  let shots = 0;
  const shot = (name) => page.screenshot({ path: `${outDir}${String(++shots).padStart(2, '0')}_${name}.png` });
  return { page, errors, shot };
}

const topScreen = (page) => page.evaluate(() => [...document.querySelectorAll('.screen:not([hidden]):not(.leaving)')].map((s) => s.id).join(',') || 'none');
/** Whether the curtain lifts in time: it waits up to 4 s for the type (ui/transitions.js FONT_WAIT_MS), then fades for 0.8 s. */
const curtainLifts = (page) =>
  page
    .waitForFunction(() => Number(getComputedStyle(document.getElementById('curtain')).opacity) <= 0.01, null, { timeout: CURTAIN_LIFT_MS })
    .then(() => true, () => false);
const curtainShut = (page) => page.evaluate(() => Number(getComputedStyle(document.getElementById('curtain')).opacity) > 0.01);

/** Wait for a screen (or 'none') and for every fade to finish. */
async function waitForScreen(page, id, timeout = 15000) {
  console.log(`       waiting for ${id === 'none' ? 'no screen' : `#${id}`}`);
  if (id === 'title') await passFirstQuestion(page, { timeout });
  await page.waitForFunction(
    (want) => {
      const shown = [...document.querySelectorAll('.screen:not([hidden])')].map((s) => s.id);
      return want === 'none' ? shown.length === 0 : shown.length === 1 && shown[0] === want;
    },
    id,
    { timeout },
  );
  await page.waitForTimeout(SETTLE_MS);
}

/** What a button press can change: the screens, the URL, the curtain, the button's own text and state, the figure a stepper shows. */
const snapshot = (button) =>
  button.evaluate((b) => {
    const screens = [...document.querySelectorAll('.screen:not([hidden])')].map((s) => s.id).join(',');
    const figures = [...document.querySelectorAll('.screen:not([hidden]) output')].map((o) => o.textContent);
    return [screens, location.href, document.getElementById('curtain').className, b.textContent, b.getAttribute('aria-pressed'), ...figures].join('|');
  });

/**
 * Press every button on the screen showing and check that each one does something. Buttons
 * that leave the screen for good (Drive, Quit) are skipped and tested on their own; a button
 * that opens another screen is checked and then that screen's Back button brings it back.
 */
async function pressEveryButton(page, setup, screenId, skipIds = []) {
  const buttons = page.locator(`#${screenId} button:visible:not([data-back])`);
  const count = await buttons.count();
  for (let i = 0; i < count; i++) {
    const button = buttons.nth(i);
    const id = await button.getAttribute('id');
    if (skipIds.includes(id)) continue;
    const name = id ? `#${id}` : `"${(await button.textContent()).trim()}"`;
    const before = await snapshot(button);
    await button.click();
    await page.waitForTimeout(SETTLE_MS);
    const opened = await topScreen(page);
    check(setup, `${screenId}: ${name} does something`, opened !== screenId || before !== (await snapshot(button)));
    if (opened !== screenId) {
      await page.click(`#${opened} button[data-back]`);
      await waitForScreen(page, screenId);
    }
  }
}

/** The menus with the keys alone: the arrows get through Settings and down Controls, and Tab stays on the map. */
async function keysOnly(page, setup) {
  const settings = () => page.evaluate(() => [...document.querySelectorAll('#settings input')].map((field) => (field.type === 'range' ? field.value : field.checked)).join());
  await page.click('#title [data-open="settings"]');
  await waitForScreen(page, 'settings');
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight'); // it opens on the tabs
  check(setup, 'the right arrow goes from tab to tab in Settings', await page.isVisible('#settings [data-setting="hudScale"]'));
  const before = await settings();
  const last = () => page.evaluate(() => document.activeElement.dataset.setting === 'hudScale');
  for (let i = 0; i < 60 && !(await last()); i++) await page.keyboard.press('ArrowDown');
  check(setup, 'the down arrow reaches the last setting', await last());
  check(setup, 'and changes none on the way', before === (await settings()));
  await page.keyboard.press('Escape');
  await waitForScreen(page, 'title');

  await page.click('#title [data-open="controls"]');
  await waitForScreen(page, 'controls');
  for (let i = 0; i < 5; i++) await page.keyboard.press('ArrowDown');
  await page.waitForTimeout(SETTLE_MS);
  check(setup, 'the down arrow scrolls Controls', (await page.evaluate(() => document.querySelector('#controls .sign').scrollTop)) > 0);
  await page.keyboard.press('Escape');
  await waitForScreen(page, 'title');

  const focused = () => page.evaluate(() => document.activeElement.id || document.activeElement.textContent.trim());
  const focusBefore = await focused();
  await page.keyboard.press('KeyN');
  await page.waitForSelector('#network-map:not([hidden])');
  const left = [];
  for (const key of ['Tab', 'Tab', 'Tab', 'Tab', 'Tab', 'Shift+Tab']) {
    await page.keyboard.press(key);
    left.push(await page.evaluate(() => !document.activeElement.closest('#network-map')));
  }
  check(setup, 'Tab stays on the map', !left.includes(true));
  await page.keyboard.press('Escape');
  check(setup, 'Esc closes the map and the focus is back where it was', (await page.evaluate(() => document.getElementById('network-map').hidden)) && (await focused()) === focusBefore, await focused());
}

/** Follow the loading bar until loading ends: it must keep moving, never go back, and reach 100 %. */
async function followLoading(page, setup, unthrottle = null) {
  const started = Date.now();
  let last = { percent: -1, status: '' };
  let lastChange = Date.now();
  let backwards = false;
  for (;;) {
    const now = await page.evaluate(() => ({
      showing: !document.getElementById('loading').hidden,
      percent: parseInt(document.getElementById('loading-percent').textContent, 10),
      status: document.getElementById('loading-now').textContent,
    }));
    if (!now.showing) break;
    if (now.percent < last.percent) backwards = true;
    if (now.percent !== last.percent || now.status !== last.status) lastChange = Date.now();
    if (now.percent !== last.percent && setup === 'slow') console.log(`       ${now.percent}% ${now.status} (${Math.round((Date.now() - started) / 1000)} s)`);
    last = now;
    if ((Date.now() - lastChange) / 1000 > STUCK_S) {
      const waiting = [...page.inFlight].map((url) => url.replace(BASE, '/')).join(', ');
      return check(setup, 'loading bar keeps moving', false, `stuck at ${now.percent}% on "${now.status}", still loading: ${waiting || 'nothing'}`);
    }
    if (unthrottle && (Date.now() - started) / 1000 > SLOW_WATCH_S) {
      console.log(`       ${now.percent}% after ${SLOW_WATCH_S} s on Slow 4G; lifting the throttle`);
      await unthrottle();
      unthrottle = null;
      lastChange = Date.now();
    }
    if ((Date.now() - started) / 1000 > LOAD_LIMIT_S + (setup === 'slow' ? SLOW_WATCH_S : 0)) {
      return check(setup, 'loading finishes', false, `${now.percent}% after ${Math.round((Date.now() - started) / 1000)} s`);
    }
    await page.waitForTimeout(250);
  }
  check(setup, 'loading bar never goes back', !backwards);
  check(setup, 'loading reached 100% and "Ready"', last.percent === 100 && last.status === 'Ready', `${last.percent}% "${last.status}"`);
  console.log(`       loading took ${Math.round((Date.now() - started) / 1000)} s`);
  return true;
}

/** The cab view is in: no screen, curtain open, the renderer drawing triangles. */
async function checkDriving(page, setup) {
  await waitForScreen(page, 'none', 20000);
  check(setup, 'curtain open over the cab view', !(await curtainShut(page)));
  // The counts are cleared once a frame (ui/fpsMeter.js), so read them as they are cleared.
  const drawn = await page.evaluate(() => new Promise((done) => {
    const { info } = window.bartsim.renderer;
    const reset = info.reset;
    info.reset = () => {
      done(info.render.triangles);
      info.reset = reset;
      reset.call(info);
    };
    setTimeout(() => done(0), 5000); // no frame at all
  }));
  check(setup, 'the 3D view is drawing', drawn > 0, `${drawn} triangles`);
  // The train stands ready at the first platform and leaves on power.
  check(setup, 'the train waits for the player', await page.evaluate(() => window.bartsim.run.held));
  await page.keyboard.press('KeyW');
  await page.waitForFunction(() => window.bartsim.run.phase === 'running', null, { timeout: 5000 });
  await page.evaluate(() => document.querySelector('#drive-mode [data-operation=manual]').click()); // the handle is the player's
  for (let i = 0; i < 8; i++) await page.keyboard.press('KeyW');
  await page.waitForTimeout(3000);
  const v = await page.evaluate(() => window.bartsim.run.train.v);
  check(setup, 'the train moves on power', v > 0.2, `${v.toFixed(2)} m/s`);
}

/** The three steps of Play, with the mouse on the map and with the keys. It ends at the first step with Richmond picked. */
async function stepThroughPlay(page, setup) {
  // What the screen asks, and what is answered: "way: Ashby", "time: Ashby to Millbrae".
  const now = () =>
    page.evaluate(() => {
      const asks = document.getElementById('trip').dataset.asks;
      const trip = document.getElementById('trip');
      const start = trip.dataset.station === 'none' ? 'Pick a station' : document.getElementById('trip-from').textContent;
      return `${asks}: ${asks === 'time' ? trip.dataset.trip : start}`;
    });
  const click = async (code) => {
    const { x, y, width, height } = await page.locator(`.play-name[data-code="${code}"]`).boundingBox();
    await page.mouse.click(x + width / 2, y + height / 2);
    return now();
  };
  const is = (what, got, wanted) => check(setup, what, got === wanted, got);
  await page.waitForSelector('.play-name[data-code="R10"]');
  await page.waitForTimeout(800); // the map settles into its room
  const [ASHBY, BERKELEY, GLEN_PARK, RICHMOND] = ['R10', 'R20', 'M70', 'R60'];
  is('a click on the map picks the start and asks the way', await click(ASHBY), 'way: Ashby');
  is('a second one picks the way and asks the time', await click(BERKELEY), 'time: Ashby to Richmond');
  is('one on the other side turns the trip round', await click(GLEN_PARK), 'time: Ashby to Millbrae');
  const back = async () => (await page.keyboard.press('Escape'), now());
  is('Esc goes back to the way', await back(), 'way: Ashby');
  check(setup, 'with no way taken', !(await page.$('#trip-ways button[aria-pressed="true"]')));
  is('and then to the start, with none picked', await back(), 'start: Pick a station');
  await page.keyboard.press('ArrowDown');
  is('the arrows go on from the old start', await now(), 'start: MacArthur');
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('Enter');
  is('Enter takes it and asks the way again', await now(), 'way: Ashby');
  await back();
  is('Richmond has one way, so its step is passed over', await click(RICHMOND), 'time: Richmond to Millbrae');
  await page.click('#play .play-back');
  is('and passed over again by Back', await now(), 'start: Pick a station');
  await page.keyboard.press('Escape');
  check(setup, 'Esc on the first step leaves Play', await page.evaluate(() => document.getElementById('play').classList.contains('leaving') || document.getElementById('play').hidden));
  await page.click('#title [data-open="play"]');
  await page.waitForTimeout(1200);
  is('and Play opens again where it was', await now(), 'start: Pick a station');
}

/** The trip picker: whatever station the trip starts from, it runs to the end of the line. It is left starting at Balboa Park, whose model the `missing` setup takes away. */
async function pickTrips(page, setup) {
  check(setup, 'Play asks for the station first, with none picked, and for nothing else', (await page.getAttribute('#trip', 'data-station')) === 'none' && (await page.getAttribute('#trip', 'data-asks')) === 'start' && !(await page.isVisible('#trip-ways')) && !(await page.isVisible('#drive-button')));
  await stepThroughPlay(page, setup);
  const tripName = () => page.getAttribute('#trip', 'data-trip');
  await pickTrip(page, { from: 'Civic Center/UN Plaza' });
  check(setup, 'a later start runs on to the end of the line', (await tripName()) === 'Civic Center/UN Plaza to Richmond', await tripName());
  await pickTrip(page, { from: 'Balboa Park' });
  const facts = await page.textContent('#trip-ways button[aria-pressed="true"] span');
  check(setup, 'an earlier start does too, with its facts', (await tripName()) === 'Balboa Park to Richmond' && /^\d+ stops? · \d+ min$/.test(facts), `${await tripName()} ${facts}`);
}

/** Title -> drive -> loading -> driving -> pause and its screens -> quit -> title. */
async function walk(context, setup, { expectedErrors = [], throttle = null }) {
  const { page, errors, shot } = await openPage(context, setup, expectedErrors);
  let cdp = null;
  if (throttle) {
    cdp = await context.newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.emulateNetworkConditions', throttle);
  }
  // On Slow 4G the dev server's hundreds of separate modules take minutes to arrive, so wait for
  // the title itself instead of the page's load event.
  await page.goto(BASE, { waitUntil: throttle ? 'commit' : 'load', timeout: 60000 });
  await waitForScreen(page, 'title', throttle ? 600000 : 30000);
  check(setup, 'title shows with the curtain open', await curtainLifts(page));
  await shot('title');
  if (setup !== 'slow') await pressEveryButton(page, setup, 'title', ['last-trip-button']); // it opens the Play screen
  if (setup === 'fresh') await keysOnly(page, setup);
  await page.click('#title [data-open="play"]');
  await waitForScreen(page, 'play');
  await page.waitForSelector('#trip[data-state="ready"]', { timeout: throttle ? 600000 : 30000 });
  await shot('play');
  if (setup === 'slow') await pickTrip(page);
  else await pickTrips(page, setup);

  await pressDrive(page);
  await waitForScreen(page, 'loading');
  await shot('loading');
  const unthrottle = cdp && (() => cdp.send('Network.emulateNetworkConditions', { offline: false, downloadThroughput: -1, uploadThroughput: -1, latency: 0 }));
  if (!(await followLoading(page, setup, unthrottle))) return { page, errors };
  await checkDriving(page, setup);
  await shot('driving');

  await page.keyboard.press('Escape');
  await waitForScreen(page, 'pause');
  await shot('pause');
  if (setup !== 'slow') {
    await pressEveryButton(page, setup, 'pause', ['resume-button', 'restart-button', 'quit-button']);
    await page.click('#pause button[data-open="settings"]');
    await waitForScreen(page, 'settings');
    await shot('settings');
    for (const tab of await page.locator('.settings-tabs label').all()) {
      await tab.click();
      await pressEveryButton(page, setup, 'settings');
    }
    await page.keyboard.press('Escape'); // Esc goes back one step, to the pause menu
    await waitForScreen(page, 'pause');
  }
  await page.click('#resume-button');
  await waitForScreen(page, 'none');
  await page.click('#bar-menu');
  await waitForScreen(page, 'pause');
  await page.click('#quit-button');
  await page.waitForURL((url) => !url.search, { timeout: 10000 });
  await waitForScreen(page, 'title');
  check(setup, 'quit lands on the title with the curtain open', await curtainLifts(page));
  await shot('title_again');
  return { page, errors };
}

/**
 * The line's centerline is missing: Play says so plainly and has no Drive until Try again
 * loads it, and a URL that skips the title gets a plain message, not a black screen.
 */
async function broken(context, setup) {
  const CENTERLINE = /\/sf\/centerline_red[^/]*\.json/; // the default line, both ways
  const refuse = (route) => route.fulfill({ status: 404, body: 'not found' });
  await context.route(CENTERLINE, refuse);
  const { page, errors, shot } = await openPage(context, setup, [/centerline/, /play_schematic/, /could not start/, /404/, /did not load/]);
  await page.goto(BASE);
  await waitForScreen(page, 'title');
  await page.click('#title [data-open="play"]');
  await page.waitForSelector('#trip[data-state="failed"]', { timeout: 30000 });
  check(setup, 'Play says the stations did not load, with no Drive', !(await page.isVisible('#drive-button')) && (await page.getByText('The stations did not load').isVisible()));
  await shot('title_failed');
  await context.unroute(CENTERLINE, refuse);
  await page.click('#trip-retry');
  await page.waitForSelector('#trip[data-state="ready"]', { timeout: 30000 });
  await pickTrip(page);
  check(setup, 'Try again loads them, and a trip can be picked', await page.isVisible('#drive-button'));

  // The Play map missing: one more try, then a plain message where the map would be, with Try again
  // there. The panel works on without it: the keys step along the line, and Last trip drives.
  const MAP = /\/map\/play_schematic\.json/;
  await context.route(MAP, refuse);
  await page.goto(BASE);
  await waitForScreen(page, 'title');
  await page.click('#title [data-open="play"]');
  await page.waitForSelector('#play-map-failed:not([hidden])', { timeout: 30000 });
  const [said, panel] = [await page.locator('#play-map-failed').boundingBox(), await page.locator('#trip').boundingBox()];
  check(setup, 'Play says over the map that it did not load, with Try again there', (await page.getByText('The map did not load').isVisible()) && (await page.isVisible('#play-map-retry')) && said.x + said.width <= panel.x + 1);
  check(setup, 'and the panel works on, with Last trip, its hint leaving the map out', (await page.getAttribute('#trip', 'data-state')) === 'ready' && (await page.isVisible('#trip-again')) && (await page.innerText('#trip-hint')) === 'Move along the line with the arrow keys.');
  await shot('map_failed');
  await page.focus('#trip-from');
  await page.keyboard.press('ArrowRight');
  check(setup, 'the keys step along the line with no map', (await page.getAttribute('#trip', 'data-station')) !== 'none' && Boolean((await page.textContent('#trip-from')).trim()));
  await page.click('#trip-again');
  await page.click('#trip-train-next');
  check(setup, 'Last trip still drives with no map', await page.isVisible('#drive-button'));
  await context.unroute(MAP, refuse);
  await page.click('#play-map-retry');
  await page.waitForFunction(() => document.querySelectorAll('#play .play-name').length > 0, null, { timeout: 30000 });
  check(setup, 'Try again brings the map, and the message goes', (await page.isVisible('#play .play-name')) && !(await page.isVisible('#play-map-failed')));
  await shot('map_back');

  await context.route(CENTERLINE, refuse);
  await page.goto(`${BASE}?play=1`);
  await page.waitForSelector('#fatal:not([hidden])', { timeout: 30000 });
  await page.waitForTimeout(SETTLE_MS);
  const text = await page.textContent('#fatal');
  check(setup, 'a plain message says the simulator could not start', /could not start/.test(text), text);
  await shot('message');
  check(setup, 'the message offers a Try again button', await page.isVisible('#fatal button'));
  await context.unroute(CENTERLINE, refuse);
  await page.goto(BASE); // its Reload would load the whole run again; the title is enough here
  await waitForScreen(page, 'title');
  check(setup, 'the title comes back once the file is there', await curtainLifts(page));
  return { page, errors };
}

/** The tabs of Settings: every one opens with the keys and with the mouse, and a change stays, on another tab and after a reload. */
async function settingsTabs(context, setup) {
  const { page, errors, shot } = await openPage(context, setup);
  const TABS = ['driving', 'world', 'sound', 'look', 'performance'];
  const groupsShown = () => page.evaluate(() => [...document.querySelectorAll('#settings fieldset')].filter((group) => group.checkVisibility()).map((group) => group.dataset.tab).join());
  const pick = (tab) => page.click(`.settings-tabs label:has([value="${tab}"])`);
  const changed = () => page.evaluate(() => ({ labels: document.querySelector('[data-setting="trackLabels"]').checked, volume: document.querySelector('#volume').value }));
  const toTitle = async () => {
    await waitForScreen(page, 'title', 30000);
    await curtainLifts(page);
  };
  await page.goto(BASE);
  await toTitle();

  await page.focus('#title [data-open="settings"]');
  await page.keyboard.press('Enter');
  await waitForScreen(page, 'settings');
  const byKeys = [await groupsShown()];
  for (let i = 1; i < TABS.length; i++) {
    await page.keyboard.press('ArrowRight');
    byKeys.push(await groupsShown());
  }
  check(setup, 'the keys open Settings and every tab, one group at a time', byKeys.join(' ') === TABS.join(' '), byKeys.join(' '));
  await page.keyboard.press('Escape');
  await waitForScreen(page, 'title');

  await page.click('#title [data-open="settings"]');
  await waitForScreen(page, 'settings');
  const byMouse = [];
  for (const tab of TABS) {
    await pick(tab);
    byMouse.push(await groupsShown());
  }
  check(setup, 'the mouse opens every tab, one group at a time', byMouse.join(' ') === TABS.join(' '), byMouse.join(' '));

  const before = await changed();
  await pick('driving');
  await page.click('label:has([data-setting="trackLabels"])'); // one with the mouse
  await pick('sound');
  await page.focus('#volume');
  await page.keyboard.press('ArrowLeft'); // and one with the keys
  const set = await changed();
  check(setup, 'a setting changes with the mouse and with the keys', set.labels !== before.labels && set.volume !== before.volume, JSON.stringify({ before, set }));
  await pick('look');
  await pick('driving');
  check(setup, 'both are still set after other tabs', JSON.stringify(await changed()) === JSON.stringify(set), JSON.stringify(await changed()));
  await page.reload();
  await toTitle();
  await page.click('#title [data-open="settings"]');
  await waitForScreen(page, 'settings');
  check(setup, 'and after a reload', JSON.stringify(await changed()) === JSON.stringify(set), JSON.stringify(await changed()));
  await shot('settings_after_reload');
  return { page, errors };
}

/** End the run with a made-up log; a run that logged no stop shows no results. */
async function finish(page) {
  await page.evaluate(() => {
    const { run, track } = window.bartsim;
    run.results = track.stations.slice(1).map((s, i) => ({ station: s.name, status: 'ok', errorM: 0.3, legS: 100, scheduledS: 110, arrivedS: 110 * (i + 1), mode: 'semi' }));
    run.phase = 'finished';
  });
}

/** A finished run: the results screen comes up and both its buttons work. */
async function results(context, setup) {
  const { page, errors, shot } = await openPage(context, setup);
  await page.goto(`${BASE}?play=1`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await waitForScreen(page, 'none');
  await finish(page);
  await waitForScreen(page, 'results');
  await shot('results');
  await page.evaluate(() => (window.oldRun = true));
  await page.click('#again-button');
  await page.waitForFunction(() => !window.oldRun && window.bartsim, null, { timeout: 120000 });
  await waitForScreen(page, 'none');
  check(setup, '"Drive again" starts a new run', true);
  await finish(page);
  await waitForScreen(page, 'results');
  await page.click('#results-title-button');
  await page.waitForURL((url) => !url.search, { timeout: 10000 });
  await waitForScreen(page, 'title');
  check(setup, '"Main menu" on the results goes to the main menu', await curtainLifts(page));
  return { page, errors };
}

const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const VIEWPORT = { viewport: { width: 1600, height: 900 } };
let profile = null; // fresh and cached share one profile, so the second walk hits the cache
try {
  for (const setup of SETUPS) {
    console.log(`\n== ${setup}`);
    let context = profile;
    if (setup !== 'cached' || !context) context = await browser.newContext(VIEWPORT);
    if (setup === 'fresh') profile = context;
    if (setup === 'missing') {
      for (const pattern of Object.values(MISSING)) await context.route(pattern, (route) => route.fulfill({ status: 404, body: 'not found' }));
    }
    const limitMs = (WALK_LIMIT_S + LOAD_LIMIT_S + SLOW_WATCH_S) * 1000;
    const hung = new Promise((_, reject) => setTimeout(() => reject(new Error(`no progress for ${limitMs / 1000} s`)), limitMs).unref());
    const walked = await Promise.race([hung, setup === 'broken'
      ? broken(context, setup)
      : setup === 'results'
        ? results(context, setup)
        : setup === 'settings'
        ? settingsTabs(context, setup)
        : walk(context, setup, {
            throttle: setup === 'slow' ? SLOW_4G : null,
            expectedErrors: setup === 'missing' ? [...Object.values(MISSING), /did not load/, /404/] : [],
          })]
    ).catch(async (error) => {
      check(setup, 'the walk finished', false, error.message.split('\n')[0]);
      return null;
    });
    if (walked) {
      const timeline = await walked.page.evaluate(() => window.__timeline).catch(() => []);
      const problems = timelineProblems(timeline);
      check(setup, 'no double fades, flicker or unstyled text', problems.length === 0, problems.join('; '));
      check(setup, 'no console errors or failed requests', walked.errors.length === 0, walked.errors.slice(0, 5).join(' | '));
      await walked.page.close();
    }
    if (context !== profile) await context.close();
  }
} finally {
  await browser.close();
}
console.log(failures.length ? `\n${failures.length} failed:\n${failures.join('\n')}` : '\nall ok');
process.exitCode = failures.length ? 1 : 0;
