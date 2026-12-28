// Drive a short trip in the browser and check every announcement and chime
// against BART's own order of events.
//
//   npx vite --port 5181 --strictPort                                   (in another terminal)
//   node scripts/announcement-log.mjs             SIM_URL=http://localhost:5175/ to use another server
//   MODE=auto node scripts/announcement-log.mjs   the sim's own automatic train operation drives (the T key)
//
// By default a simple autopilot works the handle, as a player would, on the Red line from
// Downtown Berkeley to Richmond, four times faster than real time, and stops each
// train on its mark. With MODE=auto the sim drives itself instead. Every sound event
// (door chime, doors, each announcement, with its station) is logged with the
// run clock, and the log is checked leg by leg (announcement-order.mjs):
//   departure: doors shut -> (first leg: welcome) -> "The next station is B", always before "Arriving at B"
//   approach:  "Arriving at B" and the platform's "now approaching", both naming B
//   at B:      doors open -> "Now boarding at B" -> platform "now boarding"
//              -> "The doors are closing" -> chime -> doors shut
//   last stop: doors open -> "end of line"
// The whole line, both ways, is checked by scripts/red-line-check.mjs.
// Writes ../data/sim_screens/audio/announcement_log.json and prints any mismatch.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { MPH, TRAIN } from '../src/config.js';
import { orderFaults } from './announcement-order.mjs';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const outDir = new URL('../../data/sim_screens/audio/', import.meta.url).pathname;
const TIME_SCALE = 4;
const SETTLE_MS = 6000;
const AUTO = process.env.MODE === 'auto';
const MAX_REAL_MS = 8 * 60 * 1000;
const URL_OF_TRIP = `${BASE}?line=red&direction=north&from=Downtown%20Berkeley&speed=${TIME_SCALE}&mode=${AUTO ? 'auto' : 'manual'}`;

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
// Vite may reload the page once or twice right after the first visit (it re-bundles
// when files change), so let it settle, then open the run fresh so the log starts at
// the very beginning.
await page.goto(URL_OF_TRIP);
await page.waitForTimeout(SETTLE_MS);
await page.goto(URL_OF_TRIP);
await page.waitForFunction(() => window.bartsim, null, { timeout: 30000 });
await page.keyboard.press('KeyC'); // a key press lets the browser start the audio
await page.waitForFunction(() => window.bartsim.sound.engine?.running, null, { timeout: 30000 });

const log = await page.evaluate(
  ({ maxMs, auto, MPH, brakeService }) =>
    new Promise((resolve) => {
      const { run, track, sound } = window.bartsim;
      const events = [];
      const original = sound.engine.update.bind(sound.engine);
      sound.engine.update = (cues, ...rest) => {
        for (const e of cues.events) {
          events.push({ clock: +run.clock.toFixed(1), type: e.type, station: e.station?.name ?? null, s: Math.round(run.train.s), mph: +(run.train.v / MPH).toFixed(1) });
        }
        original(cues, ...rest);
      };
      // Autopilot: hold the film's speed, brake to stop on the mark (the rule used in test/sim.test.js).
      const started = performance.now();
      const drive = () => {
        const { train } = run;
        if (run.phase === 'running' && !auto) {
          const mark = track.stopPoint(track.stations[run.target]);
          const brakeDistance = train.v ** 2 / (2 * brakeService) + train.v * 1.2; // full service brake, plus a reaction margin
          const cruise = Math.min(track.limitAt(train.s), track.nextLowerLimit(train.s)?.limit ?? Infinity);
          if (train.s + brakeDistance >= mark - 0.5) train.handle = train.v > 1 ? -5 : -1;
          else train.handle = train.v < cruise - 1 ? 5 : 0;
          if (train.v === 0 && train.s < mark - 2) train.handle = 1;
        }
        // In manual the operator works the doors and the train leaves once they are shut (sim/src/operation.js, keys in ui/input.js).
        const key = (code) => window.dispatchEvent(new KeyboardEvent('keydown', { code }));
        if (!auto && run.held) key('KeyW');
        if (!auto && run.canOpenDoors) key('KeyO');
        if (!auto && run.canCloseDoors && run.phaseTime <= 0) key('KeyX');
        if (run.phase === 'finished' || performance.now() - started > maxMs) {
          setTimeout(() => resolve({ events, finished: run.phase === 'finished', stations: track.stations.map((s) => s.name), results: run.results, mode: run.mode, missing: [...sound.engine.missing] }), 1500);
          return;
        }
        requestAnimationFrame(drive);
      };
      drive();
    }),
  { maxMs: MAX_REAL_MS, auto: AUTO, MPH, brakeService: TRAIN.brakeService },
);
await browser.close();

const problems = orderFaults(log.events, log.stations);
if (!log.finished) problems.push('the trip did not reach the end of the line in time');
for (const r of log.results) {
  if (r.status !== 'ok') problems.push(`${r.station}: the train did not stop on the mark (${r.status})`);
}

writeFileSync(`${outDir}announcement_log${AUTO ? '_auto' : ''}.json`, `${JSON.stringify({ ...log, problems }, null, 1)}\n`);
for (const e of log.events) console.log(`${String(e.clock).padStart(7)} s  ${e.type.padEnd(22)} ${e.station ?? ''}`);
console.log(`driven by ${AUTO ? 'automatic train operation' : 'the handle'}; mode at the end: ${log.mode}`);
console.log(`stops: ${log.results.map((r) => `${r.station} ${r.status} ${r.errorM.toFixed(1)} m`).join(', ')}`);
console.log(`lines with no recording (skipped): ${log.missing.length}`);
console.log(problems.length ? `PROBLEMS:\n  ${problems.join('\n  ')}` : 'the sequence matches BART at every stop');
