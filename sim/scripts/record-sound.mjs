// Records what the sim plays, for checking the sound without listening. Used by
// scripts/audio-capture.mjs, scripts/traction-capture.mjs and scripts/sound-run-check.mjs.
//
// recordSound(page, outDir, name, seconds) taps the running sim's master output and each
// group of sounds (train, cab, platform) with raw sample capture, and writes
//   NAME.wav, NAME.train.wav, NAME.cab.wav, NAME.platform.wav   16-bit mono
//   NAME.json   the cue events that fired, and a log of speed, effort and brakes over time
// The page must have the sim loaded with its sound running (window.bartsim.sound.engine).
import { writeFileSync } from 'node:fs';

// Runs on the audio thread, so a long frame on the page drops nothing (a ScriptProcessor on
// the main thread lost its blocks in a 5 s freeze and the recording showed ticks the game never played).
// It keeps every block of its input, mixed to mono, and a silent block when nothing is playing into it.
const KEEP = `registerProcessor('keep', class extends AudioWorkletProcessor {
  constructor() { super(); this.blocks = []; this.port.onmessage = () => { this.port.postMessage(this.blocks); this.done = true; }; }
  process([input]) {
    if (this.done) return false; // asked for its blocks: it has finished
    const [l, r = l] = input;
    this.blocks.push(l ? Float32Array.from(l, (v, i) => (v + r[i]) / 2) : new Float32Array(128));
    return true;
  }
});`;

export async function recordSound(page, outDir, name, seconds, logEveryMs = 250) {
  const result = await page.evaluate(async ({ ms, logEveryMs, keep }) => {
    const { engine, cues } = window.bartsim.sound;
    // The mix, and each group of sounds on its own, captured as raw samples (a
    // MediaRecorder would drop the silent stretches and shift everything after them).
    const sources = { mix: engine.output, ...engine.buses };
    // Once a page: a second registration of the same processor would fail.
    window.keepAdded ??= engine.context.audioWorklet.addModule(URL.createObjectURL(new Blob([keep], { type: 'text/javascript' })));
    await window.keepAdded;
    const taps = Object.entries(sources).map(([name, node]) => {
      const processor = new AudioWorkletNode(engine.context, 'keep', { numberOfOutputs: 0 });
      node.connect(processor);
      return { name, node, processor };
    });
    const log = [];
    const t0 = performance.now();
    const sampler = setInterval(() => {
      const { run } = window.bartsim;
      const l = cues.levels;
      log.push({
        t: +((performance.now() - t0) / 1000).toFixed(2),
        s: +run.train.s.toFixed(1), mph: +l.speedMph.toFixed(2), accel: +l.accelMphPerS.toFixed(2), doors: run.doors, phase: run.phase, handle: run.train.handle,
        power: +l.power.toFixed(2), electricBrake: +l.electricBrake.toFixed(2), frictionBrake: +l.frictionBrake.toFixed(2),
        squeal: +l.squeal.toFixed(2), space: l.space, platformOffsetM: l.platformOffsetM && Math.round(l.platformOffsetM),
      });
    }, logEveryMs);
    const events = [];
    const originalUpdate = engine.update.bind(engine);
    engine.update = (c, ...rest) => {
      for (const e of c.events) events.push({ t: +((performance.now() - t0) / 1000).toFixed(2), type: e.type, station: e.station?.name });
      originalUpdate(c, ...rest); // pass everything on (the nearby trains too)
    };
    await new Promise((resolve) => setTimeout(resolve, ms));
    const audio = {};
    const rate = engine.context.sampleRate;
    // All taps stop together, so the tracks end within a block of each other.
    for (const t of taps) t.node.disconnect(t.processor);
    for (const t of taps) t.blocks = new Promise((resolve) => { t.processor.port.onmessage = (e) => resolve(e.data); t.processor.port.postMessage('dump'); });
    for (const t of taps) {
      const chunks = await t.blocks;
      // 16-bit mono WAV.
      const length = chunks.reduce((n, c) => n + c.length, 0);
      const bytes = new Uint8Array(44 + length * 2);
      const view = new DataView(bytes.buffer);
      const text = (at, value) => [...value].forEach((ch, i) => view.setUint8(at + i, ch.charCodeAt(0)));
      text(0, 'RIFF'); view.setUint32(4, 36 + length * 2, true); text(8, 'WAVEfmt ');
      view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
      view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
      text(36, 'data'); view.setUint32(40, length * 2, true);
      let offset = 44;
      for (const chunk of chunks) for (const x of chunk) { view.setInt16(offset, Math.max(-1, Math.min(1, x)) * 32767, true); offset += 2; }
      let binary = '';
      for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      audio[t.name] = btoa(binary);
    }
    clearInterval(sampler);
    engine.update = originalUpdate;
    return { audio, log, events, missing: [...engine.missing] };
  }, { ms: seconds * 1000, logEveryMs, keep: KEEP });
  for (const [part, data] of Object.entries(result.audio)) {
    writeFileSync(`${outDir}${name}${part === 'mix' ? '' : `.${part}`}.wav`, Buffer.from(data, 'base64'));
  }
  writeFileSync(`${outDir}${name}.json`, `${JSON.stringify({ events: result.events, missing: result.missing, log: result.log }, null, 1)}\n`);
  console.log(`recorded ${name}.wav (${seconds} s): events ${result.events.map((e) => e.type).join(', ') || 'none'}`);
}

