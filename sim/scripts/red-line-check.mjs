// The whole Red Line, checked with one command, against the dev server or a built site. Prints
// PASS, or every fault it found, and exits with 1 if there was any.
//
//   SIM_URL=https://example.org/bartsim/ node scripts/red-line-check.mjs        all of it, about 50 min
//   node scripts/red-line-check.mjs 2 5                                         only trips 2 and 5
//   node scripts/red-line-check.mjs --fresh                                     forget the trips already clean
//   TRAIN=legacy node scripts/red-line-check.mjs                                with the legacy train (src/trains.js)
//
// Stopped half way, or after a fix, the same command carries on: trips found clean on the same build
// are not driven again (a dev server has no builds, so there every trip is driven). RUN_WITH=<command> runs each trip through a command of your own in place of
// the browser job queue.
//
// First the rules alone, in node (test/redLine.test.js: every mode, both ways, from every station).
// Then six whole trips in the browser, terminal to terminal, each on one page that is never
// reloaded (see TRIPS). They share one browser profile, so the second trip meets what the first
// left behind, as a player's browser does. Each starts at the title screen with its own buttons
// and runs at SPEED times real time with people, other trains and sound on (muted). On the way the
// view changes at every station and the game is paused and resumed. At the end the results
// screen's buttons are pressed: Drive again, then Main menu in the pause menu. Last come short drives from every
// station both ways, quitting to the title after each.
//
// A fault is: a page error, a file that did not load, a stop off its mark, doors open away from the platform, a penalty or emergency
// brake, a train standing where it should not, a missing or misplaced announcement, broken text on
// the HUD, memory that keeps growing, or a screen that does not come. Each trip takes a browser
// slot in the job queue for itself, under 5 minutes, so other checks get their turn. Pictures of faults and of each
// results screen go to data/sim_screens/red_line_check/.
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { orderFaults } from './announcement-order.mjs';
import { offeredTrip, openFirstStep, pickLastTrip, pickTrip, pressDrive } from './pick-trip.mjs';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const SPEED = 20;
const TRAIN = process.env.TRAIN ?? 'fotf';
const TRIPS = [
  { direction: 'north', operation: 'auto', query: '?fbclid=shared' }, // as from a link shared on Facebook
  { direction: 'south', operation: 'semi', reloadAt: 6 },
  { direction: 'north', operation: 'manual', limits: true },
  { direction: 'south', operation: 'auto' },
  { direction: 'north', operation: 'semi' },
  { direction: 'south', operation: 'manual', limits: true },
  // Short drives from each station in turn, quitting to the title after each, all in one tab.
  ...['north', 'south'].flatMap((direction) => [[1, 6], [7, 12], [13, 18], [19, 22]].map((starts) => ({ direction, starts }))),
];
const nameOf = (trip) => (trip.starts ? `${trip.direction}, starting from stations ${trip.starts.join(' to ')}` : `${trip.direction} ${trip.operation}`);
const TERMINAL = { north: 'Millbrae', south: 'Richmond' };
const PAUSE_AT = new Set([3, 11, 18]); // the stops the game is paused after
const TRIP_LIMIT_MS = 265000;
const LOCK_LIMIT_MS = 295000;
const STEP_LIMIT_MS = 90000; // for a page to load
const ON_MARK_M = { auto: 0.3, semi: 0.3, manual: 0.92 }; // manual: the doors' own tolerance (config.js STOP.toleranceM)
const HEAP_GROWTH = 1.5; // the heap at the end of the trip against a quarter of the way, after a collection
const root = fileURLToPath(new URL('../../', import.meta.url));
const shots = `${root}data/sim_screens/red_line_check${TRAIN === 'fotf' ? '' : `_${TRAIN}`}/`;

// --- In the page ---------------------------------------------------------------------------

/** Watches every frame and plays the operator. Runs in the page before the sim's own code. */
function watchAndDrive() {
  const CHECK = (window.CHECK = { faults: [], sounds: [], doors: [], operation: null, speed: 1, firstView: 0, frames: 0 });
  const fault = (kind, detail) => {
    const { run } = window.bartsim;
    if (CHECK.faults.filter((f) => f.kind === kind).length < 8) CHECK.faults.push({ kind, s: Math.round(run.train.s), detail });
  };
  const key = (code) => {
    for (const type of ['keydown', 'keyup']) window.dispatchEvent(new KeyboardEvent(type, { code }));
  };
  CHECK.key = key;
  const VIEWS = ['outside', 'passenger', 'trackside', 'cab'];
  const MPH = 0.44704;

  function workDoors(run) {
    if (run.canOpenDoors) key('KeyO');
    else if (run.canCloseDoors && run.phaseTime <= 9) key('KeyX');
  }

  // A driver on the handle: holds the speed command, slows for the next lower one, stops on the mark.
  function wantedNotch(run, track) {
    const { train } = run;
    const left = track.stopPoint(track.stations[run.target]) - train.s;
    const need = train.v ** 2 / (2 * Math.max(left - 0.3, 0.2));
    const next = track.nextLowerLimit(train.s);
    const command = run.speedCommandMph * MPH;
    const slowing = next && train.v > next.limit && train.v ** 2 - next.limit ** 2 > 2 * Math.max(1, next.s0 - train.s - train.v * 1.5);
    if (train.penalty) return 0; // it releases only with the handle at Coast; the penalty itself is a fault (below)
    if (left <= 0.6) return -5;
    if (need > 0.95) return need > 1.15 ? -5 : -4;
    if (slowing || train.v > command + 0.45) return -3;
    if (left < 12) return train.v < 1.2 ? 1 : train.v > 2 ? -1 : 0;
    if (need > 0.75) return Math.min(0, train.handle);
    return train.v < command - 1.3 ? 5 : train.v < command - 0.4 ? 1 : 0;
  }
  // The driver looks at every step of the run's clock. Once a frame is too seldom: at 20 times speed a frame of
  // 0.7 s leaves the train alone for 14 s, and the safety brake then came for the check's own driver.
  function sitDown(b) {
    const { run, track } = b;
    let { clock } = run;
    Object.defineProperty(run, 'clock', {
      configurable: true,
      enumerable: true,
      get: () => clock,
      set(now) {
        clock = now;
        if (run.operation !== 'manual' || run.phase !== 'running' || !track.stations[run.target]) return;
        for (let want = wantedNotch(run, track), i = 0; i < 10 && want !== run.train.handle; i += 1) key(want > run.train.handle ? 'KeyW' : 'KeyS');
      },
    });
  }
  let seated = null; // the run the driver sits in
  function drive(b) {
    const { run, track } = b;
    if (seated !== run) sitDown(b);
    seated = run;
    // Near the mark a person answers in fractions of a second, which a frame at full speed-up is not.
    const left = track.stations[run.target] ? track.stopPoint(track.stations[run.target]) - run.train.s : Infinity;
    b.timeScale = run.phase === 'running' && left < 60 ? Math.min(CHECK.speed, left < 20 ? 4 : 8) : CHECK.speed;
  }

  /** Whether a leaf is on the player's train: near the line under it. A leaf stands 1.6 m out, the next track's nearest one 2.7 m. */
  function onOurTrack({ run, track }, leaf) {
    const [x, , z] = leaf.getWorldPosition(leaf.position.clone()).toArray();
    for (let s = run.train.s; s > run.train.s - 220; s -= 1) {
      const p = track.at(s);
      if (Math.hypot(p[0] - x, p[2] - z) < 2.2) return true;
    }
    return false;
  }
  /** How far each door leaf stands from where it rests, by the side of the train it is on; the leaves are first seen shut. */
  const rest = new Map();
  function leaves(b) {
    const out = { left: 0, right: 0, seen: 0 };
    b.scene.traverse((leaf) => {
      const side = /^door_(left|right)_\d[ab]$/.exec(leaf.name)?.[1];
      if (!side) return;
      const at = leaf.position;
      if (!rest.has(leaf.uuid)) return void rest.set(leaf.uuid, at.clone());
      if (!onOurTrack(b, leaf)) return; // a train at the other platform opens its own side
      out.seen += 1;
      // The last car faces back, so its left is the train's right: compare where each car's own left points.
      const [car, rig] = [leaf.parent.matrixWorld.elements, b.cameras.rig.matrixWorld.elements];
      const turned = car[0] * rig[0] + car[1] * rig[1] + car[2] * rig[2] < 0;
      const on = turned ? { left: 'right', right: 'left' }[side] : side;
      out[on] = Math.max(out[on], at.distanceTo(rest.get(leaf.uuid)));
    });
    return out;
  }
  let openedAt = null; // on the run's clock
  function checkDoors(b) {
    const { run, track } = b;
    if (run.phase === 'running' && run.doors === 'closed' && run.train.v > 5 && !rest.size) leaves(b);
    if (run.doors !== 'open') openedAt = null;
    else openedAt ??= run.clock;
    if (!rest.size || run.doors !== 'open' || CHECK.doors.length >= run.results.length || run.clock - openedAt < 2) return; // 2 s: a frame covers a third of one
    const station = track.stations[run.target - 1];
    const { left, right, seen } = leaves(b);
    // After the operator has changed ends the same platform is on the other hand (src/doors.js platformSideAt).
    const turned = station.reverse && run.train.s > station.reverse.fold_s;
    const platform = turned ? { left: 'right', right: 'left' }[station.platform_side] ?? station.platform_side : station.platform_side;
    if (!seen) fault('doors', `${station.name}: no door leaves of the train found`);
    CHECK.doors.push({ station: station.name, side: platform, left: Number(left.toFixed(2)), right: Number(right.toFixed(2)), seen });
    for (const side of ['left', 'right']) {
      const wanted = platform === side || platform === 'both';
      const moved = { left, right }[side];
      if (wanted ? moved < 0.5 : moved > 0.01) fault('doors', `${station.name}, platform on the ${platform}: the ${side} leaves stand ${moved.toFixed(2)} m from shut`);
    }
  }

  let wasTarget = 0;
  let standing = 0;
  let wasClock = 0;
  let wrapped = false;
  let brake = false;
  function frame() {
    requestAnimationFrame(frame);
    const b = window.bartsim;
    if (!b || !CHECK.operation) return;
    CHECK.frames += 1;
    const { run, track, sound } = b;
    if (sound.engine && !wrapped) {
      wrapped = true;
      const update = sound.engine.update.bind(sound.engine);
      sound.engine.update = (cues, ...rest) => {
        for (const e of cues.events) CHECK.sounds.push({ type: e.type, station: e.station?.name ?? null });
        update(cues, ...rest);
      };
    }
    if (document.querySelector('.screen:not([hidden])')) return; // paused, or the results
    if (run.operation !== 'auto') workDoors(run);
    if (run.operation === 'manual') drive(b);
    else b.timeScale = CHECK.speed;

    if (run.target !== wasTarget) {
      if (wasTarget) b.cameras.choose(VIEWS[(run.target + CHECK.firstView) % VIEWS.length]);
      wasTarget = run.target;
    }
    checkDoors(b);
    const braked = run.train.penalty || run.train.emergency;
    if (braked && !brake) fault('penalty or emergency brake', `${Math.round(run.train.v / MPH)} mph, command ${run.speedCommandMph}`);
    brake = braked;
    const stood = run.phase === 'running' && run.train.v === 0 && !run.atMark;
    standing = stood ? standing + run.clock - wasClock : 0;
    if (standing > 15) {
      fault('train standing', `before ${track.stations[run.target]?.name}, ${run.ato.state}`);
      standing = -Infinity;
    }
    wasClock = run.clock;
    const words = ['speed', 'limit', 'next-distance', 'next-time', 'delay', 'next-name', 'message'].map((id) => document.getElementById(id)?.textContent ?? '').join(' | ');
    if (/NaN|undefined|Infinity|null/.test(words)) fault('broken text on the HUD', words);
  }
  requestAnimationFrame(frame);
}

/**
 * Seconds the computer has slept since this process started: the date moves on during a sleep and
 * performance.now() does not. A closed lid looks just like a page that froze.
 */
const startedAt = Date.now() - performance.now();
const sleptS = () => Math.round((Date.now() - performance.now() - startedAt) / 1000);

// --- One trip ------------------------------------------------------------------------------

/** From the main menu to its Play screen, once the trip's stations are in. */
async function openPlay(page) {
  await page.click('#title [data-open="play"]', { timeout: STEP_LIMIT_MS });
  await page.waitForSelector('#play:not([hidden]) #trip[data-state=ready]', { timeout: STEP_LIMIT_MS });
}

/** Pick the whole line in a direction: from its first station. */
const pickWholeLine = (page, direction) => pickTrip(page, { from: TERMINAL[direction], way: direction });

const driving = (page) => page.waitForFunction(() => window.bartsim && !document.querySelector('.screen:not([hidden])'), null, { timeout: STEP_LIMIT_MS });

async function startDriving(page, trip, speed = SPEED) {
  await pressDrive(page);
  await driving(page);
  await page.evaluate(async ([operation, speed, firstView]) => {
    // The sim takes keys only once the view has faded in, a moment after the last screen closes.
    while (bartsim.run.clock === 0) await new Promise(requestAnimationFrame);
    for (let i = 0; i < 3 && bartsim.run.operation !== operation; i += 1) CHECK.key('KeyT');
    if (bartsim.run.operation !== operation) throw new Error(`the T key gave ${bartsim.run.operation}, not ${operation}`);
    Object.assign(CHECK, { operation, speed, firstView });
  }, [trip.operation, speed, Math.max(TRIPS.indexOf(trip), 0)]); // each trip changes ends at SFO in another view
}

async function heapMB(page, session) {
  await session.send('HeapProfiler.collectGarbage');
  return page.evaluate(() => Math.round(performance.memory.usedJSHeapSize / 1e6));
}

const stateOf = (page) => page.evaluate(() => ({ target: bartsim.run.target, stops: bartsim.track.stations.length - 1, results: !document.getElementById('results').hidden }));

/** Escape, the pause menu, then Resume: the clock must stand still meanwhile and go on after. */
async function pauseAndResume(page, fault) {
  await page.keyboard.press('Escape');
  await page.waitForSelector('#pause:not([hidden])', { timeout: 5000 });
  const clocks = await page.evaluate(async () => {
    const before = bartsim.run.clock;
    await new Promise((done) => setTimeout(done, 1200));
    return [before, bartsim.run.clock, bartsim.sound.engine?.context.state];
  });
  if (clocks[1] !== clocks[0]) fault('the run went on while paused', clocks.join(' to '));
  if (clocks[2] === 'running') fault('the sound went on while paused', '');
  await page.click('#resume-button');
  await driving(page);
  await page.waitForFunction((clock) => bartsim.run.clock > clock, clocks[1], { timeout: 5000 });
}

async function wholeTrip(page, session, trip, fault, started) {
  const paused = new Set();
  const heap = [];
  for (;;) {
    await page.waitForTimeout(700);
    const { target, stops, results } = await stateOf(page);
    if (results) break;
    if (Date.now() - started > TRIP_LIMIT_MS) {
      const { frames, clock } = await page.evaluate(() => ({ frames: CHECK.frames, clock: bartsim.run.clock }));
      const seconds = (Date.now() - started) / 1000;
      throw new Error(`the trip did not end in time: at stop ${target} of ${stops} after ${Math.round(seconds)} s, ${(frames / seconds).toFixed(0)} frames a second, the clock ${(clock / seconds).toFixed(1)} times real time (${SPEED} asked). A busy computer does this; run the trip again.`);
    }
    if (!heap.length && target > stops / 4) heap.push(await heapMB(page, session));
    if (PAUSE_AT.has(target) && !paused.has(target)) {
      paused.add(target);
      await pauseAndResume(page, fault);
    }
  }
  heap.push(await heapMB(page, session));
  if (heap.length === 2 && heap[1] > heap[0] * HEAP_GROWTH) fault('memory grew', `${heap[0]} to ${heap[1]} MB`);
  return heap;
}

/** What the finished run recorded: every stop, every announcement and every fault the page saw. */
async function readTrip(page, trip, fault) {
  const seen = await page.evaluate(() => ({
    results: bartsim.run.results.map(({ station, status, errorM }) => ({ station, status, errorM })),
    stations: bartsim.track.stations.map((st) => st.name),
    sounds: CHECK.sounds,
    doors: CHECK.doors,
    faults: CHECK.faults,
    missing: [...(bartsim.sound.engine?.missing ?? [])],
    soundOn: Boolean(bartsim.sound.engine?.running),
    rows: document.querySelectorAll('#results-rows tr').length,
    arrived: document.getElementById('results-label').textContent,
    minutes: bartsim.run.clock / 60,
    driver: document.getElementById('results-driver').textContent,
  }));
  const driver = { auto: 'Driven by the train', semi: 'Driven by the train. You closed the doors.', manual: 'Driven by you' }[trip.operation];
  if (seen.driver !== driver) fault('results screen', `says "${seen.driver}" after a trip in ${trip.operation}`);
  for (const r of seen.results) if (r.status !== 'ok' || Math.abs(r.errorM) > ON_MARK_M[trip.operation]) fault('stop off the mark', `${r.station}: ${r.status}, ${r.errorM.toFixed(2)} m`);
  if (seen.results.length !== seen.stations.length - 1) fault('stops missing', `${seen.results.length} of ${seen.stations.length - 1}`);
  if (seen.rows !== seen.stations.length - 1) fault('results screen', `${seen.rows} rows`);
  if (seen.doors.length < seen.stations.length - 2) fault('doors', `seen at ${seen.doors.length} of ${seen.stations.length - 1} stops`);
  if (!seen.arrived.startsWith('Arrived at')) fault('results screen', seen.arrived);
  if (!seen.soundOn) fault('the sound did not start', '');
  for (const line of seen.missing) fault('no recording', line);
  for (const why of orderFaults(seen.sounds, seen.stations, { closingSaid: TRAIN !== 'legacy' })) fault('announcements', why);
  for (const f of seen.faults) fault(f.kind, f.detail, f.s);
  return seen;
}

/** What a player can do after the trip: drive it again, and quit from there to the title. */
async function afterTheTrip(page, trip, fault) {
  await page.click('#again-button');
  await page.waitForFunction(() => !window.bartsim, null, { timeout: 15000 }).catch(() => {});
  await driving(page);
  const again = await page.evaluate(() => bartsim.track.stations[0].name);
  if (again !== TERMINAL[trip.direction]) fault('Drive again', `starts at ${again}`);
  await page.waitForFunction(() => bartsim.run.clock > 1, null, { timeout: 10000 });
  await page.keyboard.press('Escape');
  await page.click('#quit-button');
  await openPlay(page);
  const offered = await offeredTrip(page);
  if (!offered?.startsWith(`${TERMINAL[trip.direction]} to `)) fault('back at the title', `offers ${offered}`);
}

/** Drive away from each station of the direction in turn, and quit to the title again. */
async function startEverywhere(page, trip, fault) {
  const onward = trip.direction === 'north' ? 'ArrowUp' : 'ArrowDown'; // along the line, whichever way the map draws it
  await pickWholeLine(page, trip.direction);
  await openFirstStep(page);
  await page.focus('#trip-from');
  for (let i = 0; i < trip.starts[0]; i += 1) await page.keyboard.press(onward);
  let drives = 0;
  for (let n = trip.starts[0]; n <= trip.starts[1]; n += 1) {
    const from = await page.textContent('#trip-from');
    await pickTrip(page, { way: trip.direction }); // the station the arrows have reached
    await startDriving(page, { operation: 'semi' }, 8);
    const left = await page.waitForFunction(() => bartsim.run.clock > 40, null, { timeout: 20000 }).catch(() => null);
    const seen = await page.evaluate(() => ({ moving: bartsim.run.train.v, first: bartsim.track.stations[0].name, next: bartsim.track.stations[1].name, sounds: CHECK.sounds.map((e) => e.type), missing: [...(bartsim.sound.engine?.missing ?? [])], faults: CHECK.faults }));
    if (!left || !(seen.moving > 2)) fault('did not set off', from);
    if (!seen.sounds.includes('train_next_station')) fault('announcements', `nothing said after ${from}`);
    for (const line of seen.missing) fault('no recording', line);
    for (const f of seen.faults) fault(f.kind, `from ${from}: ${f.detail}`, f.s);
    await page.screenshot({ path: `${shots}start_${trip.direction}_${String(n).padStart(2, '0')}.jpg`, type: 'jpeg', quality: 70 });
    await page.keyboard.press('Escape');
    await page.click('#quit-button');
    await openPlay(page);
    const offered = await offeredTrip(page);
    if (!offered?.startsWith(`${from} to `)) fault('back at the title', `offers ${offered}, not one from ${from}`);
    else await pickLastTrip(page);
    await openFirstStep(page);
    drives += 1;
    if (n < trip.starts[1]) {
      await page.focus('#trip-from');
      await page.keyboard.press(onward);
    }
  }
  return drives;
}

async function runTrip(trip, profile) {
  const faults = [];
  const fault = (kind, detail = '', s = null) => faults.push({ kind, detail, s });
  const started = Date.now();
  const context = await chromium.launchPersistentContext(profile, {
    channel: 'chromium',
    viewport: { width: 1280, height: 720 },
    args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required', '--mute-audio', '--enable-precise-memory-info'],
  });
  let heap = [];
  let seen = null;
  try {
    const page = context.pages()[0] ?? (await context.newPage());
    await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
    const at = () => page.evaluate(() => Math.round(window.bartsim?.run.train.s ?? NaN)).catch(() => null);
    page.on('pageerror', async (e) => fault('page error', `${e.message} ${e.stack?.split('\n')[1]?.trim() ?? ''}`, await at()));
    page.on('console', async (m) => m.type() === 'error' && !/vite|websocket|Failed to load resource/i.test(m.text()) && fault('console error', m.text().slice(0, 300), await at()));
    page.on('response', async (r) => r.status() >= 400 && fault('file missing', `${r.status()} ${r.url()}`, await at()));
    page.on('crash', () => fault('the page crashed'));
    await page.addInitScript(watchAndDrive);
    // Not a first visit, so the drive starts without the prompts.
    await page.addInitScript((train) => localStorage.setItem('bartsim.settings', JSON.stringify({ seenIntro: true, ...JSON.parse(localStorage.getItem('bartsim.settings') ?? '{}'), train })), TRAIN);
    const session = await context.newCDPSession(page);
    const limits = Boolean(trip.limits);
    await page.goto(trip.query ? `${BASE}${trip.query}` : BASE);
    await openPlay(page);
    if (trip.starts) {
      const stops = await startEverywhere(page, trip, fault);
      return { faults, heap, stops, minutes: 0, seconds: Math.round((Date.now() - started) / 1000) };
    }
    await pickWholeLine(page, trip.direction);
    await page.evaluate((on) => {
      const box = document.querySelector('[data-setting=limits]');
      if (box.checked !== on) box.click();
    }, limits);
    await startDriving(page, trip);
    if (trip.reloadAt) {
      await page.waitForFunction((n) => bartsim.run.target >= n, trip.reloadAt, { timeout: TRIP_LIMIT_MS / 2 });
      await page.reload();
      await openPlay(page);
      const offered = await offeredTrip(page);
      if (!offered?.startsWith(`${TERMINAL[trip.direction]} to `)) fault('reload halfway', `the title offers ${offered}`);
      await pickWholeLine(page, trip.direction);
      await startDriving(page, trip);
    }
    heap = await wholeTrip(page, session, trip, fault, trip.reloadAt ? Date.now() : started);
    seen = await readTrip(page, trip, fault);
    await page.screenshot({ path: `${shots}${trip.direction}_${trip.operation}.jpg`, type: 'jpeg', quality: 75 });
    await afterTheTrip(page, trip, fault);
  } catch (error) {
    fault('check stopped', String(error.message ?? error).split('\n')[0]);
    await context.pages()[0]?.screenshot({ path: `${shots}${nameOf(trip).replace(/\W+/g, '_')}_stopped.jpg`, type: 'jpeg', quality: 75 }).catch(() => {});
  } finally {
    await context.close();
  }
  if (sleptS() > 5) fault('the computer slept', `for ${sleptS()} s during this trip, so its other faults mean nothing: run it again`);
  return { faults, heap, stops: seen?.results.length ?? 0, minutes: seen?.minutes ?? 0, seconds: Math.round((Date.now() - started) / 1000) };
}

// --- The whole check -----------------------------------------------------------------------

const TRIP_MARK = 'TRIP ';
const TRIES = 2; // a trip that could not be run to the end is run once more
const STOP_LIMIT_MS = 5000; // how long a trip may take to close its browser when the check is stopped
const progressFile = `${shots}progress.json`;

/**
 * What tells one build from the next: its page, which names its hashed scripts, and its model list.
 * A dev server's page stays the same whatever changes in the code, so there every check is a new one.
 */
async function buildId() {
  const hash = createHash('sha1').update(BASE);
  for (const file of ['', 'optimized.json', 'sf/models.json']) {
    const response = await fetch(new URL(file, BASE));
    if (!response.ok) throw new Error(`${response.url} answered ${response.status}: is SIM_URL right?`);
    const text = await response.text();
    if (text.includes('/@vite/client')) return `dev server, ${new Date().toISOString()}`;
    hash.update(text);
  }
  return hash.digest('hex').slice(0, 12);
}

/** The trips already found clean on this build, so a check that was stopped carries on where it was. */
function readProgress(build) {
  const saved = existsSync(progressFile) ? JSON.parse(readFileSync(progressFile, 'utf8')) : null;
  return saved?.build === build ? saved : { build, clean: {} };
}

let tripRunning = null;

/** Ends a trip with everything it started: it leads a process group of its own, so a minus before its number means all of it. */
function endTrip(trip, signal) {
  try {
    process.kill(-trip.pid, signal);
  } catch (error) {
    if (error.code !== 'ESRCH') throw error; // it has ended by itself
  }
}

/** The browser's profile is 0.4 to 0.7 GB. It must go as well when the check is stopped from outside (a lane's time limit, Ctrl-C). */
function cleanUpWhenStopped(profile) {
  const leave = (status) => {
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); // the browser may still be writing its last files
    process.exit(status);
  };
  for (const [signal, status] of [['SIGINT', 130], ['SIGTERM', 143]]) {
    process.once(signal, () => {
      if (!tripRunning) leave(status);
      tripRunning.once('exit', () => leave(status));
      endTrip(tripRunning, 'SIGTERM');
      setTimeout(() => endTrip(tripRunning, 'SIGKILL'), STOP_LIMIT_MS);
    });
  }
}

/** One trip in a process of its own, which holds a browser slot and lets it go however it ends. */
async function tripAlone(n, profile) {
  const command = [process.execPath, fileURLToPath(import.meta.url), '--trip', String(n), profile];
  // The browser job queue waits for free memory before it starts a trip. RUN_WITH replaces it.
  const [first, ...rest] = process.env.RUN_WITH ? [process.env.RUN_WITH, ...command] : command;
  // Not spawnSync: that would keep this process from hearing a signal until the trip is over.
  const child = spawn(first, rest, { detached: true, stdio: ['ignore', 'pipe', 'pipe'] });
  tripRunning = child;
  const said = { stdout: '', stderr: '' };
  for (const stream of ['stdout', 'stderr']) child[stream].setEncoding('utf8').on('data', (text) => { said[stream] += text; });
  const failed = await new Promise((resolve) => {
    child.once('error', resolve);
    child.once('close', () => resolve(null));
  });
  tripRunning = null;
  const line = said.stdout.split('\n').find((l) => l.startsWith(TRIP_MARK));
  if (line) return JSON.parse(line.slice(TRIP_MARK.length));
  return { faults: [{ kind: 'check stopped', detail: String(failed ?? said.stderr).slice(0, 300) }], heap: [], stops: 0, minutes: 0, seconds: 0 };
}

const cutShort = (result) => result.faults.some((f) => ['check stopped', 'the computer slept'].includes(f.kind));

async function checkAll(numbers, fresh) {
  const progress = fresh ? { build: await buildId(), clean: {} } : readProgress(await buildId());
  let faults = 0;
  const logic = spawnSync(process.execPath, ['--test', 'test/redLine.test.js'], { cwd: `${root}sim`, encoding: 'utf8' });
  console.log(`rules in node, every mode and every start: ${logic.status === 0 ? 'clean' : 'FAULTS'}`);
  if (logic.status !== 0) {
    faults += 1;
    console.log(logic.stdout.split('\n').filter((l) => /^not ok|error:/.test(l.trim())).join('\n'));
  }
  const profile = mkdtempSync(join(tmpdir(), 'red-line-check-'));
  cleanUpWhenStopped(profile);
  try {
    for (const n of numbers) {
      const trip = TRIPS[n - 1];
      if (progress.clean[n]) {
        console.log(`${n}. ${nameOf(trip)}: clean earlier on this build (${progress.clean[n]})`);
        continue;
      }
      let result = await tripAlone(n, profile);
      for (let i = 1; i < TRIES && cutShort(result); i += 1) {
        console.log(`${n}. ${nameOf(trip)}: again, as ${result.faults.filter((f) => ['check stopped', 'the computer slept'].includes(f.kind)).map((f) => f.detail).join('; ')}`);
        result = await tripAlone(n, profile);
      }
      const did = trip.starts ? `${result.stops} drives` : `${result.stops} stops in ${result.minutes.toFixed(1)} min of the sim's time, heap ${result.heap.join(' to ')} MB`;
      console.log(`${n}. ${nameOf(trip)}: ${did} (${result.seconds} s), ${result.faults.length ? `${result.faults.length} faults` : 'clean'}`);
      for (const f of result.faults) console.log(`   ${f.kind}${f.s == null ? '' : ` at s ${f.s}`}: ${f.detail}`);
      faults += result.faults.length;
      if (!result.faults.length) progress.clean[n] = new Date().toLocaleString();
      writeFileSync(progressFile, JSON.stringify(progress, null, 1));
    }
  } finally {
    rmSync(profile, { recursive: true, force: true });
  }
  console.log(faults ? `\nFAULTS: ${faults}. Run the command again to repeat only the trips that were not clean.` : '\nPASS');
  process.exit(faults ? 1 : 0);
}

const args = process.argv.slice(2);
mkdirSync(shots, { recursive: true });
if (args[0] === '--trip') {
  const trip = TRIPS[Number(args[1]) - 1];
  // However stuck the browser is, the lock goes back in time.
  const giveUp = new Promise((resolve) => setTimeout(resolve, LOCK_LIMIT_MS, { faults: [{ kind: 'check stopped', detail: `no end after ${LOCK_LIMIT_MS / 1000} s` }], heap: [], stops: 0, minutes: 0, seconds: LOCK_LIMIT_MS / 1000 }));
  console.log(TRIP_MARK + JSON.stringify(await Promise.race([runTrip(trip, args[2]), giveUp])));
  process.exit();
}
const asked = args.filter((arg) => arg !== '--fresh').map(Number);
if (asked.some((n) => !TRIPS[n - 1])) {
  console.error(`usage: node scripts/red-line-check.mjs [--fresh] [trips, 1 to ${TRIPS.length}]`);
  process.exit(1);
}
await checkAll(asked.length ? asked : TRIPS.map((_, i) => i + 1), args.includes('--fresh'));
