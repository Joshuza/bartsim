// Browser check for the game's screens and HUD: title, settings, loading (on a throttled
// connection so its progress shows), a first drive, the HUD in a tunnel, running in to a
// station, standing with the doors open and closing them so the train leaves (with the HUD's own
// buttons), the map at several places and zooms, the HUD hidden, pause, controls, credits
// and results, at desktop sizes and on an emulated phone held both ways. Every shot with the HUD in
// it is also measured (hud-measure.mjs): panels apart, nothing off the window, no text cut off.
// Prints what it checked and the browser console, and exits 1 if a check failed or the page threw.
//
//   npx vite --port 5174 --strictPort      (in another terminal)
//   SIM_URL=http://localhost:5174/ node scripts/ui-screens.mjs [menus|driving|maps|phone ...]
//
// The four parts are separate so that a run can stay short; with none named, all of them run.
//
// Screenshots go to ../data/sim_screens/ui_v2/ (gitignored).
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { measureHud } from './hud-measure.mjs';
import { passFirstQuestion, pickTrip } from './pick-trip.mjs';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const outDir = process.env.OUT ?? new URL('../../data/sim_screens/ui_v2/', import.meta.url).pathname; // OUT=folder/ to keep a set apart
const SETTLE_MS = 5000; // models draw after loading
const THROTTLE_BYTES_PER_S = 12 * 1024 * 1024; // slow enough that the loading screen is on for a few seconds
const MPH = 0.44704;
const parts = process.argv.slice(2);

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const consoleLines = [];
const checks = [];
const check = (what, ok, detail = '') => {
  const line = `${ok ? 'ok  ' : 'FAIL'} ${what}${ok || !detail ? '' : `: ${detail}`}`;
  checks.push({ ok, line });
  console.log(line);
};

async function newPage(options) {
  const context = await browser.newContext(options);
  // A save in the source while the walk runs would reload the page from under it: vite's reload socket goes nowhere.
  await context.addInitScript(() => {
    const RealSocket = window.WebSocket;
    window.WebSocket = function (url, protocols) {
      if (String(protocols).includes('vite')) return Object.assign(new EventTarget(), { readyState: 0, send() {}, close() {} });
      return new RealSocket(url, protocols);
    };
  });
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('console', (m) => consoleLines.push(`[${m.type()}] ${m.text()}`));
  page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));
  page.on('response', (r) => r.status() >= 400 && consoleLines.push(`[http ${r.status()}] ${r.url()}`));
  return { context, page };
}

function shooter(page) {
  return async (name) => {
    await page.screenshot({ path: `${outDir}${name}.png` });
    console.log(`screenshot ${outDir}${name}.png`);
    const driving = await page.evaluate(() => Boolean(window.bartsim) && !document.getElementById('hud').hidden && !document.querySelector('.screen:not([hidden])'));
    if (!driving) return;
    const { problems } = await measureHud(page);
    check(`${name}: the HUD's panels are clear of each other and hold their text`, problems.length === 0, problems.join('; '));
  };
}

/** Save one setting for the next page load. */
const saveSetting = (page, key, value) =>
  page.evaluate(([k, v]) => localStorage.setItem('bartsim.settings', JSON.stringify({ ...JSON.parse(localStorage.getItem('bartsim.settings') ?? '{}'), [k]: v })), [key, value]);

/** A fresh page for a part of the check that starts in the cab, past the first drive's shorter HUD. */
async function drivingPage(options) {
  const made = await newPage(options);
  await made.page.goto(BASE);
  await saveSetting(made.page, 'seenIntro', true);
  return made;
}

/** Open the sim at arclength s, moving at mph with the handle at a notch, and let it settle. */
async function at(page, s, mph, { handle = 0, query = '' } = {}) {
  await page.goto(`${BASE}?s=${s}${query}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await page.evaluate(
    ([v, h]) => {
      const { run } = window.bartsim;
      run.phase = 'running';
      run.message = ''; // the start-of-run message does not apply after a jump along the line
      run.train.v = v;
      run.train.handle = h;
      run.train.effort = h / 5;
    },
    [mph * MPH, handle],
  );
  await page.waitForTimeout(SETTLE_MS);
}

/** Open the sim standing still a few centimetres short of the next station's mark. */
async function onTheMark(page, s) {
  await page.goto(`${BASE}?s=${s}`);
  await page.waitForFunction(() => window.bartsim, null, { timeout: 120000 });
  await page.evaluate(() => {
    const { run, track } = window.bartsim;
    run.phase = 'running';
    run.message = '';
    run.train.s = track.stopPoint(track.stations[run.target]) - 0.4;
    run.train.v = 0;
  });
  await page.waitForTimeout(SETTLE_MS);
  // Semi-automatic creeps the last few inches onto the mark, which can outlast the settle.
  await page.waitForFunction(() => window.bartsim.run.atMark, null, { timeout: 20000 }).catch(() => null);
}

const runState = (page) =>
  page.evaluate(() => {
    const { run } = window.bartsim;
    return { phase: run.phase, doors: run.doors, operation: run.operation, mode: run.mode, atMark: run.atMark };
  });

const DESKTOP = { viewport: { width: 1440, height: 810 } };

// --- The title, loading and the first drive ------------------------------------------------
async function menus() {
  const { context, page } = await newPage(DESKTOP);
  const shot = shooter(page);

  // A first visit: no saved settings, so the first-run hints will show.
  await page.goto(BASE);
  await page.waitForSelector('#title:not([hidden])');
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await passFirstQuestion(page);
  await page.waitForTimeout(1500); // the film starts
  await shot('01_title');
  await page.click('#title [data-open="settings"]');
  await page.waitForTimeout(300);
  await shot('02_settings');
  await page.keyboard.press('Escape');
  check('Esc goes back from settings to the title', await page.evaluate(() => !document.getElementById('title').hidden));

  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 20, downloadThroughput: THROTTLE_BYTES_PER_S, uploadThroughput: -1 });
  await page.click('#title [data-open="play"]');
  await page.waitForTimeout(600);
  await shot('02b_play');
  await pickTrip(page, { from: 'Glen Park' }); // the places below are on its way north (the first trip offered until
  await page.click('#drive-button');
  await page.waitForSelector('#quality input:focus'); // a first visit asks for the graphics quality and who drives last
  await page.waitForTimeout(600); // its picture
  await shot('02c_quality');
  await page.click('#quality .first-start');
  await page.waitForTimeout(2500);
  await shot('03_loading');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  // A first drive has three prompts (hud.js begin), and the line map is there from the start.
  await page.waitForSelector('#hud:not([hidden])', { timeout: 120000 });
  check('the line map is on from the start', await page.isVisible('#route-map'));
  await page.waitForTimeout(2500);
  await shot('05_hud_start_glen_park');
  check('the run starts semi-automatic', (await runState(page)).operation === 'semi');
  await context.close();
}

// --- Driving and the doors -----------------------------------------------------------------
async function driving() {
  const { context, page } = await drivingPage(DESKTOP);
  const shot = shooter(page);

  // In the tunnel between stations, with speed limits on so the command shows.
  await at(page, 7300, 45, { query: '&limits=1' });
  await shot('06_hud_tunnel_s7300_line_map');
  await at(page, 9350, 30);
  await shot('07_hud_running_in_montgomery_map_ahead');
  await at(page, 9700, 10, { handle: -3 });
  await shot('08_hud_stop_gauge');

  // Standing on the mark: open the doors with the HUD's button, then close them; the train leaves by itself.
  await onTheMark(page, 9500);
  check('stopped on the mark, the Open button is enabled', !(await page.isDisabled('#doors-open')));
  await shot('09_hud_on_the_mark');
  await page.click('#doors-open');
  const opened = await page.waitForFunction(() => window.bartsim.run.doors === 'open', null, { timeout: 15000 }).catch(() => null);
  check('the Open button opened the doors', opened !== null);
  await page.waitForTimeout(500);
  await shot('10_hud_doors_open');
  await page.click('#doors-close');
  await page.waitForTimeout(1500);
  await shot('11_hud_doors_closing');
  const left = await page.waitForFunction(() => window.bartsim.run.phase === 'running', null, { timeout: 30000 }).catch(() => null);
  check('the train left by itself once the doors were shut', left !== null);
  await page.waitForTimeout(2500);
  await shot('12_hud_after_leaving');

  // The switch in the instruments has the three modes.
  for (const operation of ['manual', 'semi', 'auto']) {
    await page.click(`#drive-mode [data-operation=${operation}]`);
    await page.waitForTimeout(200);
    check(`the switch goes to ${operation}`, (await runState(page)).operation === operation);
  }
  await context.close();
}

// --- The maps, the views, the HUD's levels and the screens over them -----------------------
async function maps() {
  const { context, page } = await drivingPage(DESKTOP);
  const shot = shooter(page);

  // The detailed track ahead, which is a setting, off by default, and its zoom buttons.
  await saveSetting(page, 'trackAheadPanel', true);
  await at(page, 4500, 25, { handle: -2 }); // the panel opens in the last 600 m to a stop
  await shot('14_track_ahead_running_in_24th');
  await page.click('#track-ahead [data-zoom="out"]');
  await page.click('#track-ahead [data-zoom="out"]');
  await page.waitForTimeout(300);
  await shot('15_track_ahead_zoomed_out');
  await page.click('#track-ahead [data-zoom="auto"]');
  await saveSetting(page, 'trackAheadPanel', false);

  // The line map, on from the start, and B to put it away.
  await at(page, 1500, 50);
  await page.waitForTimeout(300);
  await shot('13_line_map');
  await page.keyboard.press('KeyB');
  // The HUD shows the change on its next frame, so the check waits for one (it raced the frame and failed now and then).
  const mapAway = await page.waitForFunction(() => document.getElementById('hud').dataset.map === 'off', null, { timeout: 2000 }).catch(() => null);
  check('B puts the line map away', mapAway !== null);

  // The four views: picked from the View dropdown, which says which is on.
  for (const [view, name] of [['outside', 'Outside'], ['passenger', 'Passenger'], ['trackside', 'Trackside'], ['cab', 'Cab'], ['outside', 'Outside'], ['passenger', 'Passenger']]) {
    await page.selectOption('#bar-view', view);
    await page.waitForTimeout(600);
    check(`the View dropdown goes to ${name}`, await page.evaluate((v) => window.bartsim.cameras.current === v && document.getElementById('bar-view').value === v, view));
  }
  await shot('24_passenger');

  await at(page, 8700, 30, { query: '&time=17:30' });
  await saveSetting(page, 'showLineMap', true);
  await page.waitForTimeout(300);
  await shot('16_map_powell_evening_peak');

  // H steps the HUD through Full, Off and None.
  for (const [level, panels, buttons] of [['off', false, true], ['none', false, false], ['full', true, true]]) {
    await page.keyboard.press('KeyH');
    await page.waitForTimeout(200);
    await shot(`17_hud_${level}`);
    const seen = await page.evaluate(() => ['hud', 'hud-bar'].map((id) => !document.getElementById(id).hidden));
    check(`H goes to ${level}`, seen[0] === panels && seen[1] === buttons);
  }

  await page.click('#bar-menu');
  await page.waitForTimeout(400);
  await shot('18_pause');
  await page.click('#pause [data-open="controls"]');
  await page.waitForTimeout(300);
  await shot('19_controls');
  await page.keyboard.press('Escape');
  await page.click('#pause [data-open="credits"]');
  await page.waitForTimeout(800);
  await shot('20_credits');
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');

  // Results, from a made-up finished run.
  await page.evaluate(() => {
    const { run, track } = window.bartsim;
    const names = track.stations.slice(1).map((s) => s.name);
    run.results = names.map((station, i) => ({
      station,
      status: i === 3 ? 'overshot' : 'ok',
      errorM: [0.4, -1.2, 0.1, 4.8, -0.6, 2.1, 0][i] ?? 0,
      legS: [118, 152, 101, 140, 66, 63, 58][i] ?? 60,
      scheduledS: [120, 180, 120, 120, 60, 60, 60][i] ?? 60,
      arrivedS: [124, 300, 425, 590, 680, 768, 790][i] ?? 790,
      mode: i > 4 ? 'auto' : 'manual',
    }));
    run.clock = 790;
    run.phase = 'finished';
  });
  await page.waitForSelector('#results:not([hidden])', { timeout: 15000 });
  await page.waitForTimeout(400);
  await shot('21_results');

  // The West Oakland route: the map turns toward the bay after Embarcadero.
  await at(page, 10900, 60, { query: '&route=west-oakland' });
  await page.keyboard.press('KeyB'); // the line map back (its on/off is in Settings and on B)
  await page.waitForTimeout(300);
  await shot('23_map_transbay_tube');

  // A smaller, squarer window: the HUD should still keep off the console.
  await page.setViewportSize({ width: 1024, height: 768 });
  await at(page, 9600, 14, { handle: -2 });
  await shot('22_hud_1024x768_montgomery');
  await context.close();
}

// --- A phone, both ways --------------------------------------------------------------------
async function phone() {
  const phone = { isMobile: true, hasTouch: true, deviceScaleFactor: 3 };
  const { context, page } = await newPage({ ...phone, viewport: { width: 844, height: 390 } });
  await context.addInitScript(() => localStorage.setItem('bartsim.phone', 'play')); // past the page that asks for a computer
  const shot = shooter(page);
  await page.goto(BASE);
  await page.evaluate(() => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true })));
  await page.reload();
  await page.waitForSelector('#title:not([hidden])');
  await page.waitForTimeout(1000);
  await shot('30_phone_landscape_title');
  await at(page, 7300, 45);
  await shot('31_phone_landscape_hud_tunnel');
  await onTheMark(page, 9500);
  await page.tap('#doors-open');
  const tapped = await page.waitForFunction(() => window.bartsim.run.doors === 'open', null, { timeout: 15000 }).catch(() => null);
  check('on a phone, tapping Open opened the doors', tapped !== null);
  await shot('32_phone_landscape_doors_open');

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(800);
  await shot('33_phone_portrait_doors_open');
  await at(page, 9350, 30);
  await shot('34_phone_portrait_running_in');
  await page.tap('#bar-menu');
  await page.waitForTimeout(400);
  await shot('35_phone_portrait_pause');
  await page.goto(BASE);
  await page.waitForSelector('#title:not([hidden])');
  await page.waitForTimeout(800);
  await shot('36_phone_portrait_title');
  await context.close();
}

try {
  const all = { menus, driving, maps, phone };
  for (const part of parts) if (!all[part]) throw new Error(`there is no part "${part}"; the parts are ${Object.keys(all).join(', ')}`);
  for (const [name, run] of Object.entries(all)) if (!parts.length || parts.includes(name)) await run();
} catch (error) {
  check('the walk ran to the end', false, error.message.split('\n')[0]);
} finally {
  await browser.close();
}

const thrown = consoleLines.filter((line) => line.startsWith('[pageerror]'));
console.log(`--- checks ---\n${checks.map((c) => c.line).join('\n')}`);
console.log(`--- browser console (${consoleLines.length} lines) ---`);
console.log(consoleLines.join('\n') || '(nothing)');
process.exit(thrown.length || checks.some((c) => !c.ok) ? 1 : 0);
