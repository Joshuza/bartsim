// How loud the announcements are against the ride, measured in the running sim.
//
//   node scripts/speech-mix.mjs [label]        SIM_URL=http://localhost:5189/ for another server
//
// Holds the train at a few speeds in a bored tunnel and, at each, has the engine say one
// in-train line ("The next station is ...") as the sim would. The ride is the mix for two
// seconds before the line, dipped by however much the train's sound is ducked under the voice.
// The voice's level over that ride is how far it stands out, in dB.
// Then, standing at a platform with the doors open, the same for the platform's voice.
// Writes ../data/sim_screens/audio/speech_mix_<label>.json and prints a table.
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { AUDIO, MPH } from '../src/config.js';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const LABEL = process.argv[2] ?? 'now';
const outDir = new URL('../../data/sim_screens/audio/', import.meta.url).pathname;
const TUNNEL_S = 9000; // a bored tunnel on Market Street, short of Montgomery Street
const SPEEDS_MPH = [0, 25, 45, 65];
const STATION = 'Montgomery Street';

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--mute-audio', '--enable-gpu', '--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
await page.goto(`${BASE}?s=${TUNNEL_S}&mode=manual`);
await page.waitForFunction(() => window.bartsim?.sound, null, { timeout: 60000 });
await page.keyboard.press('KeyC'); // a key press lets the browser start the audio
await page.waitForFunction(() => window.bartsim.sound.engine?.running, null, { timeout: 60000 });
await page.waitForTimeout(4000);

/** Hold the train in place, say one line, and measure the voice against the ride. */
async function measure(setup) {
  return page.evaluate(async ({ setup, MPH }) => {
    const { run, track, sound } = window.bartsim;
    const engine = sound.engine;
    const hold = () => {
      run.train.s = setup.s;
      run.train.v = setup.mph * MPH;
      run.train.handle = 0;
      run.train.effort = 0;
      if (setup.dwell) Object.assign(run, { phase: 'dwell', doors: 'open', phaseTime: 1 });
      else Object.assign(run, { phase: 'running', doors: 'closed', legClock: 100, underwayS: 100 });
    };
    hold();
    const holder = setInterval(hold, 20);
    await new Promise((r) => setTimeout(r, 3000)); // the layers glide to the new speed

    // Tap the mix (what the speakers get) and the voice's own group, sample by sample.
    const voiceBus = engine.buses[setup.where];
    const taps = [engine.output, voiceBus, engine.buses.train].map((node) => {
      const processor = engine.context.createScriptProcessor(4096, 2, 1);
      const chunks = [];
      processor.onaudioprocess = (e) => {
        const [l, r] = [e.inputBuffer.getChannelData(0), e.inputBuffer.getChannelData(1)];
        chunks.push(Float32Array.from(l, (x, i) => (x + r[i]) / 2));
      };
      const sink = engine.context.createGain();
      sink.gain.value = 0;
      node.connect(processor).connect(sink).connect(engine.context.destination);
      return { node, processor, chunks };
    });
    await new Promise((r) => setTimeout(r, 2000)); // the ride on its own
    const before = taps.map((t) => t.chunks.length);
    engine.announce(setup.type, track.stations.find((st) => st.name === setup.station));
    await new Promise((r) => setTimeout(r, setup.seconds * 1000));
    clearInterval(holder);
    for (const t of taps) t.node.disconnect(t.processor);

    const power = (chunks) => {
      const frames = [];
      const frame = Math.round(engine.context.sampleRate * 0.05); // 50 ms
      const all = chunks.flatMap((c) => Array.from(c));
      for (let i = 0; i + frame <= all.length; i += frame) {
        let sum = 0;
        for (let j = i; j < i + frame; j++) sum += all[j] ** 2;
        frames.push(sum / frame);
      }
      return frames;
    };
    const [mixT, voiceT, trainT] = taps;
    const ride = power(mixT.chunks.slice(0, before[0]));
    const mix = power(mixT.chunks.slice(before[0]));
    const voice = power(voiceT.chunks.slice(before[1]));
    const train = power(trainT.chunks);
    const trainBefore = train.slice(0, ride.length);
    const trainDuring = train.slice(ride.length);
    // The voice speaks where its own group is within 20 dB of its loudest moment.
    const loudest = Math.max(...voice);
    const speaking = voice.map((v, i) => (v > loudest / 100 ? i : -1)).filter((i) => i >= 0 && i < mix.length);
    const mean = (list) => list.reduce((a, b) => a + b, 0) / Math.max(list.length, 1);
    const db = (x) => 10 * Math.log10(Math.max(x, 1e-12));
    // The ride while the voice speaks: the ride just before, dipped as much as the train's own
    // group dipped (the ducking, which also takes its reverb down).
    const duck = mean(speaking.map((i) => trainDuring[i] ?? 0)) / mean(trainBefore);
    const rideP = mean(ride) * (setup.where === 'cab' ? duck : 1);
    // The cab's voice reaches the speakers dry, through the master volume only, so its own
    // group is what is heard. The platform's voice goes on through its station reverb, so it is
    // the mix while it speaks less the ride.
    const heardP = setup.where === 'cab' ? mean(speaking.map((i) => voice[i])) * setup.volume ** 2 : mean(speaking.map((i) => mix[i])) - rideP;
    return {
      rideDbfs: +db(rideP).toFixed(1),
      speechDbfs: +db(heardP).toFixed(1),
      speechOverRideDb: +(db(heardP) - db(rideP)).toFixed(1),
      duckDb: +db(duck).toFixed(1),
      speakingS: +(speaking.length * 0.05).toFixed(2),
      missing: [...engine.missing],
    };
  }, { setup: { ...setup, volume: AUDIO.volume }, MPH });
}

const rows = [];
for (const mph of SPEEDS_MPH) {
  const r = await measure({ s: TUNNEL_S, mph, where: 'cab', type: 'train_next_station', station: STATION, seconds: 4 });
  rows.push({ what: `in-train line at ${mph} mph, bored tunnel`, ...r });
}
const stopS = await page.evaluate((name) => {
  const { track } = window.bartsim;
  return track.stopPoint(track.stations.find((st) => st.name === name));
}, STATION);
const r = await measure({ s: stopS, mph: 0, dwell: true, where: 'platform', type: 'platform_now_boarding', station: STATION, seconds: 6 });
rows.push({ what: `platform line, standing at ${STATION} with the doors open`, ...r });

writeFileSync(`${outDir}speech_mix_${LABEL}.json`, `${JSON.stringify({ url: BASE, rows }, null, 1)}\n`);
console.log(`speech against ride (${LABEL}, ${BASE})`);
for (const row of rows) console.log(`  ${row.what.padEnd(58)} speech ${row.speechDbfs} dBFS, ride ${row.rideDbfs} dBFS, speech over ride ${row.speechOverRideDb} dB`);
await browser.close();
