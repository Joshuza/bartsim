// Records a whole stretch of a run in semi-automatic operation, the way a player hears it,
// so scripts/sound-run-report.py can check the sound without listening: every announcement
// and door sound in order, nothing too loud or too quiet, nothing repeating audibly.
//
//   npx vite --port 5181 --strictPort       (in another terminal; or SIM_URL=... for another server)
//   node scripts/sound-run-check.mjs [legs]
//   python3 scripts/sound-run-report.py
//
// From Glen Park (the first trip offered until) the train drives itself (semi-automatic, BART's normal service); this script
// is the operator: it opens the doors once the train stands on the mark, closes them when the
// dwell is up, and the train leaves by itself. It records LEGS legs (default 3, to Civic Center and through
// its dwell) in one-minute pieces with scripts/record-sound.mjs, written to
// ../data/sim_screens/audio_run/run_NN.wav (+ .train, .cab, .platform and .json), logs the
// trains on the other track near the player every second to trains.json, and every sound event
// (this train's and the other track's) to events.json.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { recordSound } from './record-sound.mjs';
import { simAddress } from './sim-address.mjs';

const TRAIN = process.env.TRAIN ?? 'fotf'; // TRAIN=legacy records the legacy train, into audio_run_legacy
const outDir = new URL(`../../data/sim_screens/audio_run${TRAIN === 'fotf' ? '' : `_${TRAIN}`}/`, import.meta.url).pathname;
const BASE = await simAddress();
const LEGS = Number(process.argv[2]) || 3;
const PIECE_S = 60;
const MAX_PIECES = 12; // a leg and its stop take about two and a half minutes

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
try {
  const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
  await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
  const consoleLines = [];
  page.on('pageerror', (e) => consoleLines.push(`[pageerror] ${e.message}`));
  await page.goto(`${BASE}?play=1&mode=semi&line=red&direction=north&from=Glen%20Park&train=${TRAIN}`); // play=1 skips the title screen
  await page.waitForFunction(() => window.bartsim?.sound?.engine, null, { timeout: 60000 });
  await page.keyboard.press('KeyC'); // a key press lets the browser start the audio
  await page.waitForFunction(() => window.bartsim.sound.engine.running, null, { timeout: 30000 });

  const state = () =>
    page.evaluate(() => {
      const { run, otherTrains } = window.bartsim;
      return {
        target: run.target, phase: run.phase, held: run.held, doors: run.doors, phaseTime: run.phaseTime, v: run.train.v,
        canOpenDoors: run.canOpenDoors, canCloseDoors: run.canCloseDoors,
        nearby: (otherTrains?.nearby ?? []).map((t) => ({ id: t.id, gapM: Math.round(t.gapM), standing: t.standing, station: t.stationName, next: t.nextStop?.name, mph: +(t.speedMps / 0.44704).toFixed(1) })),
      };
    });
  const startTarget = (await state()).target;
  // Every cue event and every other-track station event, timed from here (the first piece's
  // start), logged in the page so none falls between two recordings.
  await page.evaluate(() => {
    const { engine } = window.bartsim.sound;
    const start = performance.now();
    window.__runEvents = [];
    const update = engine.update.bind(engine);
    engine.update = (cues, ...rest) => {
      const t = +((performance.now() - start) / 1000).toFixed(2);
      update(cues, ...rest);
      for (const e of cues.events) window.__runEvents.push({ t, type: e.type, station: e.station?.name });
      for (const e of engine.oppositeEvents ?? []) window.__runEvents.push({ t, type: e.type, train: e.train.id, destination: e.train.destination, cars: e.train.cars });
    };
  });
  const trains = [];
  const t0 = Date.now();
  let recording = true;

  // The operator, running beside the recordings.
  const operator = (async () => {
    while (recording) {
      const s = await state();
      trains.push({ t: +((Date.now() - t0) / 1000).toFixed(1), nearby: s.nearby });
      if (s.canOpenDoors) await page.keyboard.press('KeyO');
      else if (s.canCloseDoors && s.phaseTime <= 0) await page.keyboard.press('KeyX');
      await page.waitForTimeout(1000);
    }
  })();

  for (let piece = 1; piece <= MAX_PIECES; piece++) {
    await recordSound(page, outDir, `run_${String(piece).padStart(2, '0')}`, PIECE_S, 250);
    const s = await state();
    // Done once the train has stopped LEGS times and left the last of them (its dwell recorded).
    if ((s.target - startTarget >= LEGS && s.phase === 'running' && s.v > 0) || s.phase === 'finished') break;
  }
  recording = false;
  await operator;
  writeFileSync(`${outDir}trains.json`, `${JSON.stringify(trains)}\n`);
  writeFileSync(`${outDir}events.json`, `${JSON.stringify(await page.evaluate(() => window.__runEvents), null, 1)}\n`);
  console.log(consoleLines.join('\n') || 'no page errors');
} finally {
  await browser.close();
}
