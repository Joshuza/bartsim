// Counts the pops in what the game's sound engine plays, without the 3D scene and without listening:
//   node scripts/pops.mjs [other layers.js]        (the server on 5181, or SIM_URL)
// It plays a made-up two-minute leg (standstill, power to 70 mph, cruise, brake, doors) through src/audio/engine.js
// into memory, faster than real time, and looks for jumps of a millisecond or two that stand far above the sound
// around them. Give it another layers.js (an older one) to count that one's. A leg is also played with long gaps
// between frames, as on a busy computer.
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { simAddress } from './sim-address.mjs';

const BASE = await simAddress();
const other = process.argv[2];
const OUT = process.env.OUT; // a folder for the sound as .f32 (48 kHz mono)
const ABOVE_DB = 14; // a pop stands this far above the 50 ms around it

/** In the page: the sound of the leg, frameMs apart. */
async function playLeg(frameMs) {
  const SECONDS = 120;
  const RATE = 48000;
  const context = new OfflineAudioContext(2, SECONDS * RATE, RATE);
  Object.defineProperty(context, 'state', { value: 'running' }); // the engine only plays into a running context
  context.resume = async () => {};
  window.AudioContext = function () { return context; };
  const { createAudio, loadAudioManifest } = await import('/src/audio/engine.js');
  const { createCues } = await import('/src/audio/cues.js');
  const engine = await createAudio(await loadAudioManifest());
  await engine.loadLater();
  await engine.start();
  const cues = createCues();
  const IN_THE_CAB = { inside: true, sealed: false, platform: 1, s: 0, movingMps: 0, train: 1, trainHz: 18000, cab: 1, distance: () => 0, side: () => 0 }; // audio/listener.js
  const clamp = (x) => Math.min(Math.max(x, 0), 1);
  const at = (t) => {
    const speedMph = t < 5 ? 0 : t < 35 ? (70 * (t - 5)) / 30 : t < 75 ? 70 : t < 102 ? 70 - (70 * (t - 75)) / 27 : 0;
    const braking = t >= 75 && t < 102;
    return {
      speedMph, power: t >= 5 && t < 35 ? 1 : t < 75 && t >= 35 ? 0.2 : 0,
      electricBrake: braking ? clamp(speedMph / 6) : 0, frictionBrake: braking && speedMph < 6 ? 1 : 0,
      squeal: clamp(1 - Math.abs(t - 55) / 6), space: t < 12 || t > 92 ? 'station' : t < 60 ? 'tunnel' : 'open',
    };
  };
  const due = [[2, { type: 'door_chime' }], [3, { type: 'doors_close', shutInS: 1.5 }], [102.1, { type: 'brakes_stopped' }], [104, { type: 'doors_open' }], [112, { type: 'door_chime' }]];
  let t = 0;
  const frame = () => {
    Object.assign(cues.levels, at(context.currentTime));
    cues.events.length = 0;
    while (due.length && due[0][0] <= context.currentTime) cues.events.push(due.shift()[1]);
    cues.levels.heardSpace = cues.levels.space;
    engine.update(cues, IN_THE_CAB, []);
  };
  frame();
  const step = frameMs / 1000;
  const next = () => {
    t += step;
    if (t >= SECONDS) return;
    context.suspend(t).then(() => { frame(); next(); OfflineAudioContext.prototype.resume.call(context); });
  };
  next();
  const sound = await context.startRendering();
  const [l, r] = [sound.getChannelData(0), sound.getChannelData(1)];
  const bytes = new Uint8Array(Float32Array.from(l, (v, i) => (v + r[i]) / 2).buffer);
  let text = '';
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(text);
}

/** Moments (s, dB over the sound around) where a jump stands out. */
function pops(x, rate = 48000) {
  const n = 48; // 1 ms
  const energy = new Float32Array(Math.floor(x.length / n));
  for (let k = 0; k < energy.length; k++) for (let i = Math.max(k * n, 3); i < (k + 1) * n; i++) energy[k] += (x[i] - 3 * x[i - 1] + 3 * x[i - 2] - x[i - 3]) ** 2;
  const found = [];
  for (let k = 30; k < energy.length - 30; k++) {
    const around = [...energy.subarray(k - 25, k - 2), ...energy.subarray(k + 3, k + 26)].sort((a, b) => a - b);
    const db = 10 * Math.log10((energy[k] + 1e-12) / (around[around.length >> 1] + 1e-12));
    const last = found.at(-1);
    if (db < ABOVE_DB) continue;
    if (last && (k * n) / rate - last.t < 0.03) last.db = Math.max(last.db, db);
    else found.push({ t: (k * n) / rate, db });
  }
  return found;
}

const browser = await chromium.launch({ args: ['--mute-audio'] });
try {
  for (const frameMs of [16, 150]) {
    const page = await browser.newPage();
    await page.routeWebSocket('**', () => {}); // no Vite reloads mid-run
    page.on('pageerror', (error) => console.log('page:', error.message));
    if (other) await page.route('**/src/audio/layers.js*', (route) => route.fulfill({ contentType: 'text/javascript', body: readFileSync(other, 'utf8') }));
    await page.route('**/blank', (route) => route.fulfill({ contentType: 'text/html', body: '<!doctype html>' }));
    await page.goto(`${BASE}blank`);
    const bytes = Buffer.from(await page.evaluate(playLeg, frameMs), 'base64');
    if (OUT) writeFileSync(`${OUT}/${other ? 'old' : 'new'}_${frameMs}.f32`, bytes);
    const found = pops(new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length)));
    console.log(`frames ${frameMs} ms apart: ${found.length} pops`, found.map(({ t, db }) => `${t.toFixed(2)}s +${db.toFixed(0)}`).join(', '));
    await page.close();
  }
} finally {
  await browser.close();
}
