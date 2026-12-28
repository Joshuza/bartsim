// Browser check for the touch controls and small screens. On an emulated phone (390 x 844,
// touch, portrait and landscape) it opens the title, starts a run with taps, and drives
// from Glen Park to the 24th St Mission stopping mark in manual operation, with touch drags on
// the lever and taps on the HUD's door buttons alone. It then tries the
// operation selector and the view button, a look drag and its drift back to centre,
// the emergency gate (a pull short of it must not brake, a full pull must), the pause
// menu and the results. It also checks that a tablet shows the controls with the
// desktop render defaults, and that a desktop window shows no touch controls.
// The script reads the sim's state (window.bartsim) to decide when to move the lever,
// the way a driver reads the speedometer, but every control input is a touch event.
//
//   npx vite --port 5189 --strictPort      (in another terminal)
//   SIM_URL=http://localhost:5189/ node scripts/touch-screens.mjs
//
// Screenshots go to ../data/sim_screens/touch/ (gitignored).
import { passFirstQuestion } from './pick-trip.mjs';
import { mkdirSync } from 'node:fs';
import { chromium, devices } from 'playwright';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const outDir = new URL('../../data/sim_screens/touch/', import.meta.url).pathname;
const MPH = 0.44704;
const FULL_BRAKE = 3.0 * MPH; // m/s², the Fleet of the Future's full service brake (config.js TRAIN)
const PORTRAIT = { width: 390, height: 844 };
const LANDSCAPE = { width: 844, height: 390 };

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const { defaultBrowserType, ...iphone } = devices['iPhone 13'];
const consoleLines = [];
const failures = [];
const check = (what, ok, detail = '') => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`);
  if (!ok) failures.push(what);
};

async function openPage(options) {
  const context = await browser.newContext(options);
  await context.addInitScript(() => localStorage.setItem('bartsim.phone', 'play')); // past the page that asks for a computer
  const page = await context.newPage();
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  page.on('console', (m) => m.type() !== 'debug' && consoleLines.push(`[${m.type()}] ${m.text()}`));
  page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));
  const cdp = await context.newCDPSession(page);
  const shot = async (name) => {
    await page.screenshot({ path: `${outDir}${name}.png` });
    console.log(`screenshot ${outDir}${name}.png`);
  };
  return { page, cdp, shot };
}

/** Is the open screen's content taller than the window, and can it be scrolled to its end? */
async function scrollsFully(page, selector) {
  return page.evaluate((sel) => {
    const screen = document.querySelector(sel);
    const before = screen.scrollTop;
    screen.scrollTop = screen.scrollHeight;
    const reached = Math.abs(screen.scrollTop + screen.clientHeight - screen.scrollHeight) < 2;
    const top = screen.firstElementChild.getBoundingClientRect().top;
    screen.scrollTop = before;
    const topVisible = screen.firstElementChild.getBoundingClientRect().top >= -1;
    return { overflows: screen.scrollHeight > screen.clientHeight + 1, reached, topVisible, wide: screen.scrollWidth > screen.clientWidth + 1, top };
  }, selector);
}

// --- Phone ----------------------------------------------------------------------
const phone = await openPage({ ...iphone, viewport: PORTRAIT, screen: PORTRAIT });
const { page, cdp, shot } = phone;
await page.goto(BASE);
await page.evaluate(() => localStorage.clear());
await page.reload();
await passFirstQuestion(page);
await page.waitForTimeout(1200);
await shot('01_title_portrait');
let fit = await scrollsFully(page, '#title');
check('title scrolls to its end in portrait, top not cut off', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
check('pointer is coarse on the phone', await page.evaluate(() => matchMedia('(pointer: coarse)').matches));

await page.tap('#title [data-open="settings"]');
await page.waitForTimeout(300);
await shot('02_settings_portrait');
fit = await scrollsFully(page, '#settings');
check('settings scroll to their end', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
const perf = await page.evaluate(() => ['renderScale', 'drawDistanceM'].map((key) => document.querySelector(`#settings [data-setting="${key}"]`).closest('label').querySelector('output').textContent));
check('phone starts at a lower render scale and model distance', perf[0] !== '100%' && perf[1] !== '600 m', perf.join(', '));
await page.tap('#settings [data-back]');
await page.tap('#title [data-open="credits"]');
await page.waitForTimeout(300);
fit = await scrollsFully(page, '#credits');
check('credits scroll to their end', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
await shot('03_credits_portrait');
await page.tap('#credits [data-back]');

await page.setViewportSize(LANDSCAPE);
await page.waitForTimeout(300);
await shot('04_title_landscape');
fit = await scrollsFully(page, '#title');
check('title scrolls to its end in landscape', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
await page.setViewportSize(PORTRAIT);

await page.tap('#title [data-open="play"]');
await page.waitForSelector('#trip[data-state="ready"]');
await page.waitForTimeout(600);
const glenPark = await page.locator('.play-name[data-code="M70"]').boundingBox(); // on the map, which takes the touch: a name takes none
await page.touchscreen.tap(glenPark.x + glenPark.width / 2, glenPark.y + glenPark.height / 2); // a first tap shows it
await page.waitForTimeout(600);
await page.tap('#trip-take'); // and Start here takes it
await page.waitForTimeout(600);
await page.tap('#trip-ways button[value="north"]');
await page.tap('#drive-button');
await page.waitForFunction(() => window.bartsim && !document.getElementById('hud').hidden, null, { timeout: 180000 });
await page.waitForTimeout(2500);
check('touch controls show', await page.evaluate(() => !document.getElementById('touch').hidden));
await shot('06_hud_portrait_balboa_park');

/** A one-finger drag, sent as raw touch events through the DevTools protocol. */
async function touchDrag(x0, y0, x1, y1, steps = 8) {
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y: y0 }] });
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x0 + (x1 - x0) * t, y: y0 + (y1 - y0) * t }] });
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
}
/** Move the lever by a number of notch slots: positive toward brake, negative toward power. */
async function lever(slots) {
  const box = await page.locator('#touch-lever').boundingBox();
  const knob = await page.locator('.lever-knob').boundingBox();
  const slotPx = box.height / 13; // 11 notches, the gate and emergency (ui/lever.js)
  const x = box.x + box.width * 0.6;
  const y = knob.y + knob.height / 2;
  await touchDrag(x, y, x, y + slots * slotPx);
}
const state = () =>
  page.evaluate(() => {
    const { run, track } = window.bartsim;
    const station = track.stations[run.target];
    return {
      v: run.train.v,
      handle: run.train.handle,
      emergency: run.train.emergency,
      phase: run.phase,
      mode: run.mode,
      operation: run.operation,
      atMark: run.atMark,
      toMark: track.stopPoint(station) - run.train.s,
      target: station.name,
      results: run.results.length,
    };
  });

/** Close the doors if they are open by tapping the HUD's button; the train leaves once they are shut. At the first station it waits for the lever instead. */
async function closeAndLeave() {
  if (await page.evaluate(() => window.bartsim.run.held)) return;
  if (await page.evaluate(() => window.bartsim.run.canCloseDoors)) await page.tap('#doors-close');
  await page.waitForFunction(() => window.bartsim.run.phase === 'running', null, { timeout: 60000 });
}

/** Tap a mode on the switch in the instruments. */
const drive = (operation) => page.tap(`#drive-mode [data-operation=${operation}]`);

// Drive to 24th St Mission in landscape, as suggested, in manual: the selector, then leave Glen Park.
await page.setViewportSize(LANDSCAPE);
await drive('manual');
check('the switch goes to manual', (await state()).operation === 'manual');
await closeAndLeave();
let s = await state();
const FIRST_STOP = '24th Street / Mission';
check('the run starts toward 24th St Mission', s.target === FIRST_STOP, s.target);
await lever(-10); // Brake 5 to Power 5
s = await state();
check('dragging the lever up ten notches gives Power 5', s.handle === 5, `handle ${s.handle}`);
// TOUCH_FRAME_MS=150 makes every frame of the drive take that long, about 6 a second, to try the stop on a page as slow as
// a loaded Mac's. Slowing the CPU instead left the page at 58 frames a second.
const FRAME_MS = Number(process.env.TOUCH_FRAME_MS) || 0;
if (FRAME_MS) {
  await page.evaluate((ms) => {
    window.slowFrames = true;
    const burn = () => {
      const until = performance.now() + ms;
      while (performance.now() < until);
      if (window.slowFrames) requestAnimationFrame(burn);
    };
    requestAnimationFrame(burn);
  }, FRAME_MS);
}
const AIM_SHORT_M = 6; // the service brake aims this far short of the mark, so the train stops short, never past it
const JERK_S = 0.5; // full service brake builds up at the jerk limit in about 0.6 s (config.js), half of it lost
const ON_MARK_M = 0.5; // close enough: inside the ±3 ft of config.js STOP with room to spare
const HANDLE_SLOTS_ABOVE_COAST = 5; // config.js HANDLE_NOTCHES: Coast sits five slots below Power 5
const POWER_1 =(3.2 * MPH) / 5; // m/s², Power 1 from a stand: a fifth of the 3.2 mph/s of config.js PERFORMANCE
// The train's state as the stop needs it, read in the page; the brake it needs, judged where the train will be once a
// drag has landed; and a count of the frames drawn from here on.
await page.evaluate(({ aim, full }) => {
  window.stopState = () => {
    const { run, track } = window.bartsim;
    const station = track.stations[run.target];
    return { v: run.train.v, handle: run.train.handle, toMark: track.stopPoint(station) - run.train.s, clock: run.clock, target: station.name };
  };
  /** The deceleration that stops short of the mark if the lever moves `lag` game seconds from now. */
  window.stopNeed = (lag) => {
    const { v, toMark } = window.stopState();
    return (v * v) / (2 * Math.max(toMark - aim - v * lag, 0.3));
  };
  window.brakeNotch = (lag) => -Math.min(5, Math.max(1, Math.ceil((window.stopNeed(lag) / full) * 5 * 1.15)));
  window.stopFrames = { count: 0, since: performance.now(), last: performance.now(), frameMs: 0 };
  const count = (now) => {
    const f = window.stopFrames;
    f.count++;
    f.frameMs = now - f.last;
    f.last = now;
    requestAnimationFrame(count);
  };
  requestAnimationFrame(count);
  // What the lever hears of each drag, read after the game's own handlers, so a drag that falls short shows where it was lost.
  window.leverEvents = [];
  const lever = document.getElementById('touch-lever');
  for (const type of ['pointerdown', 'pointermove', 'pointerup', 'pointercancel', 'lostpointercapture']) {
    lever.addEventListener(type, (event) =>
      window.leverEvents.push(`${type} y${Math.round(event.clientY)} h${window.bartsim.run.train.handle} at ${Math.round(performance.now())} ms`),
    );
  }
}, { aim: AIM_SHORT_M, full: FULL_BRAKE });
const stopState = () => page.evaluate(() => window.stopState());
const said = (s) => `${(s.v / MPH).toFixed(1)} mph, ${s.toMark.toFixed(1)} m to the ${s.target} mark, handle ${s.handle}`;
/**
 * Wait for the train, not the clock: the test runs in the page at every frame, so the lever moves a frame or two
 * after the moment, however few frames a second the page draws. The 200 ms polls before let Power 1 run on for seconds.
 */
const until = (test, arg) => page.waitForFunction(test, arg, { polling: 'raf', timeout: 240000 });

/**
 * Move the lever to a notch by touch, and keep the longest a drag has taken to land, in game seconds: on a slow page a
 * drag takes several frames to send, and the drive judges the brake from where the train will be once it lands.
 * A drag that falls short is logged with what the lever heard of it and dragged once more; more than one such drag on the
 * stop fails the check, since a rider on a slow phone gets no second try.
 */
let lag = 1.0; // a first guess, raised by every slower drag
let leverRetries = 0;
const leverBox = await page.locator('#touch-lever').boundingBox(); // the lever stays put through the drive
/**
 * A finger's drag of the lever by a number of slots from the notch it is in. A finger's touches reach the browser as they
 * happen, however busy the page is, so the events go out together; lever() above waits for the page to answer each one,
 * which on a 6 frames a second page made every drag land about 7 s late.
 */
async function fingerDrag(handle, slots) {
  const slotPx = leverBox.height / 13; // 11 notches, the gate and emergency (ui/lever.js)
  const x = leverBox.x + leverBox.width * 0.6;
  const y = leverBox.y + (HANDLE_SLOTS_ABOVE_COAST - handle + 0.5) * slotPx; // on the knob: slot 0 is Power 5 (lever.js slotOfHandle)
  const touch = (type, dy) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: dy === null ? [] : [{ x, y: y + dy }] });
  const steps = [touch('touchStart', 0)];
  for (let i = 1; i <= 8; i++) steps.push(touch('touchMove', (slots * slotPx * i) / 8));
  steps.push(touch('touchEnd', null));
  await Promise.all(steps);
}
let shownDrag = false; // the lever's events are logged for the first drag of the drive, to show how long one takes
async function setNotch(want) {
  for (;;) {
    const start = await stopState();
    if (start.handle === want) return;
    const sentAt = await page.evaluate(() => ((window.leverEvents.length = 0), Math.round(performance.now())));
    await fingerDrag(start.handle, start.handle - want);
    // the game clock of the frame the notch landed on, read in that frame
    const landed = await page
      .waitForFunction((w) => window.bartsim.run.train.handle === w && { clock: window.bartsim.run.clock }, want, { polling: 'raf', timeout: 5000 })
      .then((found) => found.jsonValue(), () => null);
    const reached = landed ? want : (await stopState()).handle;
    if (landed) {
      lag = Math.max(lag, landed.clock - start.clock + JERK_S);
      if (!shownDrag) {
        shownDrag = true;
        const events = await page.evaluate(() => window.leverEvents.join(', '));
        console.log(`       first drag, ${start.handle} to ${want}, sent at ${sentAt} ms, landed ${(landed.clock - start.clock).toFixed(2)} game s later; the lever heard: ${events}`);
      }
      return;
    }
    const { events, frameMs } = await page.evaluate(() => ({ events: window.leverEvents.join(', '), frameMs: window.stopFrames.frameMs }));
    leverRetries++;
    console.log(`       lever retry ${leverRetries}: notch ${want} wanted from ${start.handle}, ${reached} reached, frame ${frameMs.toFixed(0)} ms; the lever heard: ${events || 'nothing'}`);
    if (leverRetries > 1) throw new Error(`the lever needed ${leverRetries} retries on one stop`);
  }
}
/** Fail at once if the train ran past the mark: the run then aims at the next station, and the drive would creep there. */
let aimedAt = null;
async function onCourse() {
  const s = await stopState();
  aimedAt ??= s.target;
  if (s.target !== aimedAt || s.toMark < -ON_MARK_M) throw new Error(`the train ran past the ${aimedAt} mark: ${said(s)}, drags landing ${lag.toFixed(1)} s late`);
  return s;
}

// Up to about 30 mph and on at that, until the brake is needed to stop short of the mark. The picture comes first, so
// the seconds it takes on a slow page fall before the brake is judged.
const braking = ({ lag, full }) => window.stopNeed(lag) >= 0.6 * full;
await until(({ cruise, lag, full }) => window.stopState().v >= cruise || window.stopNeed(lag) >= 0.6 * full, { cruise: 30 * MPH, lag, full: FULL_BRAKE });
s = await onCourse();
if (s.v >= 30 * MPH) await setNotch(0); // coasting
await shot('07_hud_landscape_approaching_glen_park');
await until(braking, { lag, full: FULL_BRAKE });

// The service brake, its notch moved whenever the deceleration needed changes it, until the train stands.
for (;;) {
  s = await onCourse();
  if (s.v === 0) break;
  const want = await page.evaluate((lag) => window.brakeNotch(lag), lag);
  if (FRAME_MS) console.log(`       brake ${want}: ${said(s)}, drags landing ${lag.toFixed(1)} s late`);
  await setNotch(want);
  await until(({ lag, notch }) => window.stopState().v === 0 || window.brakeNotch(lag) !== notch, { lag, notch: want });
}

// Short of the mark: creep on at Power 1 and brake when the stopping distance, with the drag's delay, reaches it.
for (let creep = 0; creep < 12; creep++) {
  s = await onCourse();
  if (s.toMark <= ON_MARK_M) break;
  console.log(`       creep ${creep + 1}: ${said(s)}, drags landing ${lag.toFixed(1)} s late`);
  await setNotch(1);
  await until(({ lag, full, margin, power1 }) => {
    const s = window.stopState();
    const v = s.v + power1 * lag; // Power 1 goes on pulling until the brake's drag lands
    return s.toMark - margin <= ((s.v + v) / 2) * lag + (v * v) / (2 * full);
  }, { lag, full: FULL_BRAKE, margin: ON_MARK_M / 2, power1: POWER_1 });
  await setNotch(-5);
  await until(() => window.stopState().v === 0);
}

// On the mark: open the doors once, while they are shut, and wait for the stop to be counted.
s = await state();
if (s.atMark && (await page.evaluate(() => window.bartsim.run.doors)) === 'closed') {
  await page.tap('#doors-open');
  await page.waitForFunction(() => window.bartsim.run.results.length > 0, null, { timeout: 60000 });
}
const fps = await page.evaluate(() => window.stopFrames.count / ((performance.now() - window.stopFrames.since) / 1000));
console.log(`       stopped ${s.toMark.toFixed(2)} m from the mark, the page at ${fps.toFixed(1)} frames a second over the drive${FRAME_MS ? `, each frame made ${FRAME_MS} ms long` : ''}, drags landing ${lag.toFixed(1)} s late, ${leverRetries} lever retries`);
if (FRAME_MS) await page.evaluate(() => (window.slowFrames = false));
s = await state();
const stop = await page.evaluate(() => window.bartsim.run.results[0]);
check('stopped at 24th St Mission by touch alone', stop?.station === FIRST_STOP && stop.status === 'ok', JSON.stringify(stop));
await page.waitForTimeout(1500);
await shot('08_hud_landscape_stopped_glen_park');
await page.setViewportSize(PORTRAIT);
await page.waitForTimeout(600);
await shot('09_hud_portrait_stopped_glen_park');
await page.setViewportSize(LANDSCAPE);

// Buttons.
await drive('auto');
check('the switch goes to automatic operation', (await state()).operation === 'auto');
await page.waitForTimeout(300);
await shot('10_hud_landscape_automatic');
await drive('manual');
check('and back to manual', (await state()).operation === 'manual');
await page.selectOption('#bar-view', 'outside'); // the View dropdown
await page.waitForTimeout(800);
check('the view button shows the outside view', await page.evaluate(() => window.bartsim.cameras.mode === 'outside'));
await shot('11_outside_view_landscape');
await page.selectOption('#bar-view', 'cab');
await page.waitForTimeout(500); // the cab camera takes over on the next frame

// Look around, and the drift back to straight ahead.
const heading = () => page.evaluate(() => window.bartsim.cameras.camera.matrixWorld.elements.slice(8, 11));
const angle = (a, b) => (Math.acos(Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2])) * 180) / Math.PI;
const ahead = await heading();
await touchDrag(300, 200, 520, 230, 12);
await page.waitForTimeout(100);
const turned = angle(ahead, await heading());
await shot('12_look_drag_landscape');
await page.waitForTimeout(4000);
const back = angle(ahead, await heading());
check('a drag on the view turns it, and it drifts back', turned > 20 && back < 3, `turned ${turned.toFixed(1)}°, after 4 s ${back.toFixed(1)}°`);

// The emergency gate: power away, then pull to just short of the end, then all the way.
await closeAndLeave();
await lever(-10);
await page.waitForTimeout(4000);
await lever(10 + 1.6); // Power 5 down through Brake 5 and most of the way through the gate
s = await state();
check('a pull short of the gate end is Brake 5, not emergency', s.handle === -5 && !s.emergency, `handle ${s.handle}, emergency ${s.emergency}`);
await lever(-6); // back up to Power 1
await page.waitForTimeout(1500);
const knobBefore = await page.locator('.lever-knob').boundingBox();
await lever(6 + 2.3); // Power 1 through to the emergency end
s = await state();
check('a full pull through the gate applies the emergency brake', s.emergency, `v ${s.v.toFixed(1)} m/s, emergency ${s.emergency}`);
await page.waitForTimeout(400);
await shot('13_emergency_landscape');
console.log('knob moved from y', Math.round(knobBefore.y), 'to', Math.round((await page.locator('.lever-knob').boundingBox()).y));

// Pause.
await page.tap('#bar-menu');
await page.waitForTimeout(400);
check('the pause button pauses', await page.evaluate(() => !document.getElementById('pause').hidden));
await shot('14_pause_landscape');
fit = await scrollsFully(page, '#pause');
check('the pause menu fits or scrolls in landscape', fit.reached && fit.topVisible, JSON.stringify(fit));
await page.setViewportSize(PORTRAIT);
await page.waitForTimeout(300);
await shot('15_pause_portrait');
await page.tap('#pause [data-open="controls"]');
await page.waitForTimeout(300);
fit = await scrollsFully(page, '#controls');
check('controls scroll to their end', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
await shot('16_controls_portrait');
await page.tap('#controls [data-back]');
await page.tap('#resume-button');

// The results, from the one stop made: end the run here.
// The results come after 4 s of the run's frames, not of wall time, so a loaded Mac drawing a frame or two a second
// needs far longer than 10 s. On a miss, say how fast the page drew and whether the run's clock moved.
await page.evaluate(() => {
  window.framesDrawn = 0;
  window.framesFrom = [performance.now(), window.bartsim.run.clock];
  const count = () => (window.framesDrawn++, requestAnimationFrame(count));
  requestAnimationFrame(count);
  window.bartsim.run.phase = 'finished';
});
try {
  await page.waitForSelector('#results:not([hidden])', { timeout: 60000 });
} catch (error) {
  const pace = await page.evaluate(() => {
    const [since, clock] = window.framesFrom;
    const seconds = (performance.now() - since) / 1000;
    return `${(window.framesDrawn / seconds).toFixed(1)} frames a second over ${seconds.toFixed(0)} s, run clock ${clock.toFixed(1)} to ${window.bartsim.run.clock.toFixed(1)} s`;
  });
  throw new Error(`no results within 60 s of the end: ${pace}`, { cause: error });
}
await page.waitForTimeout(400);
await shot('17_results_portrait');
fit = await scrollsFully(page, '#results');
check('results scroll to their end in portrait', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
await page.setViewportSize(LANDSCAPE);
await page.waitForTimeout(300);
await shot('18_results_landscape');
fit = await scrollsFully(page, '#results');
check('results scroll to their end in landscape', fit.reached && fit.topVisible && !fit.wide, JSON.stringify(fit));
await page.context().close();

// --- Tablet ---------------------------------------------------------------------
const { defaultBrowserType: _t, ...ipad } = devices['iPad (gen 7) landscape'];
const tablet = await openPage(ipad);
await tablet.page.goto(`${BASE}?play=1`);
await tablet.page.evaluate(() => localStorage.clear());
await tablet.page.reload();
await tablet.page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 180000 }); // the train stands ready
await tablet.page.waitForTimeout(1500);
check('tablet shows the touch controls', await tablet.page.evaluate(() => !document.getElementById('touch').hidden));
const tabletRender = await tablet.page.evaluate(() => JSON.parse(localStorage.getItem('bartsim.settings') ?? '{}').renderScale ?? 'unsaved');
check('tablet keeps the full render scale', tabletRender === 'unsaved' || tabletRender === 1, String(tabletRender));
await tablet.shot('19_tablet_hud_landscape');
await tablet.page.context().close();

// --- Desktop --------------------------------------------------------------------
const desktop = await openPage({ viewport: { width: 1440, height: 810 } });
await desktop.page.goto(`${BASE}?play=1`);
await desktop.page.waitForFunction(() => window.bartsim && document.getElementById('loading').hidden, null, { timeout: 180000 }); // the train stands ready
await desktop.page.waitForTimeout(1500);
check('desktop shows no touch controls', await desktop.page.evaluate(() => document.getElementById('touch').hidden && !document.documentElement.classList.contains('touch')));
await desktop.shot('20_desktop_hud_unchanged');
await desktop.page.context().close();

check('no page errors', !consoleLines.some((line) => line.startsWith('[pageerror]')));
console.log(`--- browser console (${consoleLines.length} lines) ---`);
console.log(consoleLines.join('\n') || '(nothing)');
console.log(failures.length ? `${failures.length} checks failed: ${failures.join('; ')}` : 'all checks passed');
await browser.close();
process.exitCode = failures.length ? 1 : 0;
