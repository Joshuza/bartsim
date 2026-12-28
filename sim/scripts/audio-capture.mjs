// Browser check for the sound and the colour grade. Since nobody listens during
// the check, it records what the sim actually plays and saves it for spectrograms.
//
//   npx vite --port 5181 --strictPort                         (in another terminal)
//   node scripts/audio-capture.mjs      writes to ../data/sim_screens/audio/ (SIM_URL=... for another server)
//   python3 scripts/spectrograms.py     turns the recordings into spectrogram PNGs
//
// One Chromium session:
//   1. grade before/after screenshots at Montgomery St, in the tunnel, on open
//      track and of the train from outside (?grade=0 against the default)
//   2. recordings of the sim's master output (tapped with a MediaStreamDestination)
//      at standstill, accelerating, at speed in a bore, on the tightest curve,
//      braking into Montgomery St through the stop, doors and dwell, and a train
//      on the other track passing the standing train in the open cut. Alongside
//      each, the train, cab and platform groups are recorded on their own
//      (NAME.train.wav and so on), so each layer can be checked apart from the mix.
//      Each recording is saved with a log of the cues that fired during it.
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright';
import { MPH, TRAIN } from '../src/config.js';
import { recordSound } from './record-sound.mjs';
import { simAddress } from './sim-address.mjs';

const outDir = new URL('../../data/sim_screens/audio/', import.meta.url).pathname;
const BASE = await simAddress();
const SETTLE_MS = 6000; // models load and draw

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium', // new headless mode, so WebGL runs on the real GPU
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 810 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
const consoleLines = [];
page.on('console', (m) => consoleLines.push(`[${m.type()}] ${m.text()}`));
page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));

async function open(query) {
  await page.goto(`${BASE}?${query}&mode=manual`); // the script works the handle itself
  await page.waitForFunction(() => window.bartsim, null, { timeout: 30000 });
  await page.waitForTimeout(SETTLE_MS);
}

// 1. The grade, off and on, at the same spots.
for (const [name, s, outside] of [['montgomery_station', 9640, false], ['tunnel', 9400, false], ['open_track', 1100, false], ['train_outside', 1100, true]]) {
  for (const [label, grade] of [['before', 'grade=0&'], ['after', '']]) {
    await open(`${grade}s=${s}`);
    if (outside) await page.keyboard.press('KeyV');
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${outDir}grade_${name}_${label}.png` });
    console.log(`screenshot grade_${name}_${label}.png`);
  }
}

// 2. Sound. Load once, press a key so the browser lets the audio start, and tap the output.
async function place(s, setup) {
  await page.evaluate(
    ({ s, setup, MPH }) => {
      const { run, track } = window.bartsim;
      run.train.s = s;
      run.target = Math.max(1, track.stations.findIndex((st) => track.stopPoint(st) > s));
      run.phase = 'running';
      run.legClock = 100;
      run.underwayS = 100; // past the after-departure announcements, which belong to a real departure
      Object.assign(window.bartsim.sound.cues, { underwayS: 100, target: run.target });
      window.bartsim.sound.cues.said.add(`next:${run.target}`); // so "Arriving at" may still come
      run.train.v = setup.mph === 'limit' ? track.limitAt(s) : setup.mph * MPH;
      run.train.handle = setup.handle;
      run.train.effort = setup.handle / 5;
      run.train.penalty = false;
      run.train.emergency = false;
      window.__autoStop = setup.autoStop ?? false;
    },
    { s, setup, MPH },
  );
}

const record = (name, seconds) => recordSound(page, outDir, name, seconds);

await open('s=5180');
await page.keyboard.press('KeyC'); // a key press lets the browser start the audio
await page.waitForFunction(() => window.bartsim.sound.engine?.running, null, { timeout: 30000 });

// Drives the train to a stop on the mark when window.__autoStop is set (same rule as the tests).
await page.evaluate((brakeService) => {
  setInterval(() => {
    if (!window.__autoStop) return;
    const { run, track } = window.bartsim;
    const { train } = run;
    if (run.phase !== 'running') return;
    const mark = track.stopPoint(track.stations[run.target]);
    const brakeDistance = train.v ** 2 / (2 * brakeService) + train.v * 1.6; // full service brake, plus a reaction margin
    if (train.s + brakeDistance >= mark - 1) train.handle = train.v > 1 ? -5 : -1;
    else train.handle = 0;
    if (train.v === 0 && train.s < mark - 3) train.handle = 1;
  }, 50);
}, TRAIN.brakeService);

await place(5180, { mph: 0, handle: -5 });
await record('01_standstill_bore', 4);
await place(5180, { mph: 0, handle: 5 });
await record('02_accelerating_bore', 10);
await place(6500, { mph: 45, handle: 0 });
await record('03_at_speed_bore', 6);
await place(4330, { mph: 33, handle: 0 });
await record('04_tight_curve_s4450', 9);
await place(9420, { mph: 'limit', handle: 0, autoStop: true });
await record('05_braking_into_montgomery_doors_dwell', 66);

// A southbound train passing the player's train, standing in the open near Balboa Park
// (the other track alongside). Waits for one to be 6 to 12 s from meeting, then records.
await place(1100, { mph: 0, handle: -5 });
const meeting = await page.waitForFunction(
  () => {
    const train = window.bartsim.otherTrains?.nearby.find((t) => t.closingMps > 1);
    const etaS = train ? train.gapM / train.closingMps : Infinity;
    return etaS > 6 && etaS < 12 ? { id: train.id, etaS } : null;
  },
  null,
  { timeout: 6 * 60 * 1000, polling: 250 },
).then((handle) => handle.jsonValue()).catch(() => null);
if (meeting) {
  console.log(`a southbound train meets ours in ${meeting.etaS.toFixed(1)} s`);
  await record('06_train_passing', 25);
} else console.log('no southbound train came within 6 minutes; the passing scenario was skipped');

console.log(`--- browser console (${consoleLines.length} lines) ---`);
console.log(consoleLines.join('\n') || '(nothing)');
await browser.close();
