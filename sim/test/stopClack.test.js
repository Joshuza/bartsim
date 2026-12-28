// No clacking while braking at low speed. It once came from three layers, found by recording
// the game's own output, a slow stop at Ashby, El Cerrito Plaza and MacArthur, with each layer muted in turn:
// the friction brake recording (gen_brake_stop_b) carried the short rises under 7 mph, the
// brake air recording (gen_air_release_d) had a valve clunk 1.1 s into it, and the 15 mph wheel loops had clicks above
// 1 kHz. Real stops of the current trains have no clack: the
// inverter's tone falls, holds steady near 1072 Hz, and dies away about 3 s before the stand, under the friction
// brakes (all five timed stops of the CC0 ride).
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { tonesAt } from '../src/audio/traction.js';

const AUDIO_DIR = new URL('../../assets/audio/', import.meta.url);
const RATE = 48000;
const FRAME_S = 0.005;
const AROUND_FRAMES = 41; // 0.2 s
const EDGE_S = 0.05; // a loop's or a clip's first and last moments are its joins and fades, judged elsewhere
// A clack: a 5 ms moment this far over the 0.2 s around it, above 1 kHz. Steady noise stays under about 6 dB here; the
// clips that clacked reached 8 to 12 dB.
const CLACK_DB = 7;
const BANDS_HZ = [[1000, 4000], [4000, 12000]];

function decode(file) {
  const run = spawnSync('ffmpeg', ['-v', 'error', '-i', file, '-f', 'f32le', '-ac', '1', '-ar', String(RATE), '-'], { maxBuffer: 1 << 28 });
  if (run.error || run.status !== 0) return null;
  return new Float32Array(run.stdout.buffer, run.stdout.byteOffset, run.stdout.length / 4);
}

/** A band of the sound: two band-pass filters in a row (RBJ's biquad, 0 dB at the centre). */
function band(x, lo, hi) {
  const f0 = Math.sqrt(lo * hi);
  const w = (2 * Math.PI * f0) / RATE;
  const alpha = Math.sin(w) * Math.sinh((Math.LN2 / 2) * Math.log2(hi / lo) * (w / Math.sin(w)));
  const [b0, b2, a0, a1, a2] = [alpha, -alpha, 1 + alpha, -2 * Math.cos(w), 1 - alpha];
  let y = x;
  for (let pass = 0; pass < 2; pass++) {
    const out = new Float32Array(y.length);
    let [x1, x2, y1, y2] = [0, 0, 0, 0];
    for (let i = 0; i < y.length; i++) {
      const v = (b0 * y[i] + b2 * x2 - a1 * y1 - a2 * y2) / a0;
      [x2, x1, y2, y1] = [x1, y[i], y1, v];
      out[i] = v;
    }
    y = out;
  }
  return y;
}

/** The biggest rise of a 5 ms moment over the median of the 0.2 s around it (dB), and when. */
function worstRise(x, lo, hi) {
  const y = band(x, lo, hi);
  const n = Math.round(RATE * FRAME_S);
  const levels = [];
  for (let i = 0; i + n <= y.length; i += n) {
    let sum = 0;
    for (let k = i; k < i + n; k++) sum += y[k] * y[k];
    levels.push(10 * Math.log10(sum / n + 1e-14));
  }
  const half = (AROUND_FRAMES - 1) / 2;
  const edge = Math.round(EDGE_S / FRAME_S);
  let worst = { db: -Infinity, s: 0 };
  for (let i = Math.max(edge, half); i < levels.length - Math.max(edge, half); i++) {
    const around = levels.slice(i - half, i + half + 1).sort((a, b) => a - b);
    const over = levels[i] - around[half];
    if (over > worst.db) worst = { db: over, s: i * FRAME_S };
  }
  return worst;
}

/** The recordings heard in the last seconds of a stop and the first standing: the slowest wheel loops of each space,
 * the motors' bed, the brake air and the standing car's hum. */
function stopClips(manifest) {
  const rolling = manifest.clips.filter((c) => c.role === 'rolling');
  const slowest = ({ space, train }) => Math.min(...rolling.filter((c) => c.space === space && c.train === train).map((c) => c.speed_mph));
  return [
    ...rolling.filter((c) => c.speed_mph === slowest(c)),
    ...manifest.clips.filter((c) => ['motor_bed', 'air_release', 'hvac'].includes(c.role)),
  ];
}

test('nothing heard in the last seconds of a stop has a clack: no 5 ms moment above 1 kHz over 7 dB above the 0.2 s around it', (t) => {
  const path = new URL('manifest.json', AUDIO_DIR);
  if (!existsSync(path)) return t.skip('no assets/audio/manifest.json built yet');
  const clips = stopClips(JSON.parse(readFileSync(path, 'utf8')));
  assert.ok(clips.length >= 4, `only ${clips.length} clips found`);
  for (const clip of clips) {
    const x = decode(new URL(clip.url.replace(/^audio\//, ''), AUDIO_DIR).pathname);
    if (!x) return t.skip('ffmpeg is not installed');
    for (const [lo, hi] of BANDS_HZ) {
      const { db, s } = worstRise(x, lo, hi);
      assert.ok(db < CLACK_DB, `${clip.id}: a clack ${db.toFixed(1)} dB over its surroundings at ${s.toFixed(2)} s, ${lo} to ${hi} Hz`);
    }
  }
});

test('the brake air starts from nothing, not with a click', (t) => {
  const path = new URL('gen_air_release_d.m4a', AUDIO_DIR);
  if (!existsSync(path)) return t.skip('no brake air recording');
  const x = decode(path.pathname);
  if (!x) return t.skip('ffmpeg is not installed');
  const rms = (a, b) => Math.sqrt(x.slice(a, b).reduce((sum, v) => sum + v * v, 0) / (b - a));
  const first = rms(0, RATE * 0.005);
  const later = rms(RATE * 0.05, RATE * 0.1);
  assert.ok(first < later / 4, `the first 5 ms are at ${(20 * Math.log10(first / later)).toFixed(1)} dB of what follows`);
});

const MAP_PATH = new URL('traction_tones.json', AUDIO_DIR);
const steady = (tones) => tones.find((tone) => Math.abs(tone.hz - 1072) < 10);

test('braking, the steady 1072 Hz tone holds down to about 4 mph and dies away by 3.5 mph, as in the real stops', (t) => {
  if (!existsSync(MAP_PATH)) return t.skip('no assets/audio/traction_tones.json built yet');
  const map = JSON.parse(readFileSync(MAP_PATH, 'utf8'));
  const level = (mph) => steady(tonesAt(map.states.brake, map.band_mph, mph, 'brake'))?.relDb ?? -Infinity;
  assert.ok(level(6) > level(12) - 10, `6 mph: ${level(6).toFixed(1)} dB, 12 mph: ${level(12).toFixed(1)} dB`);
  assert.ok(level(3) === -Infinity, 'no tone left at 3 mph');
  for (let mph = 3.5; mph < 5; mph += 0.05) assert.ok(level(mph) <= level(mph + 0.05) + 1e-9, `the tone fades out as the speed falls, not in steps (${mph.toFixed(2)} mph)`);
});

// The station's own sounds come up as the train nears the platform, and in the last seconds they are as loud as
// the train. The escalator clacked 2.5 times a second, up to 23 dB over its own hum. The checks above and the ones on
// the whole mix never saw it, as they judged the train. Recorded in stems.
test('the escalator and a train leaving the other track have no clacks to be heard as our own train brakes', (t) => {
  const path = new URL('manifest.json', AUDIO_DIR);
  if (!existsSync(path)) return t.skip('no assets/audio/manifest.json built yet');
  const clips = JSON.parse(readFileSync(path, 'utf8')).clips.filter((c) => ['escalator', 'opposite_departure'].includes(c.role));
  assert.ok(clips.length >= 2, `only ${clips.length} clips found`);
  for (const clip of clips) {
    const x = decode(new URL(clip.url.replace(/^audio\//, ''), AUDIO_DIR).pathname);
    if (!x) return t.skip('ffmpeg is not installed');
    for (const [lo, hi] of [[300, 1000], ...BANDS_HZ]) {
      const { db, s } = worstRise(x, lo, hi);
      assert.ok(db < CLACK_DB, `${clip.id}: a clack ${db.toFixed(1)} dB over its surroundings at ${s.toFixed(2)} s, ${lo} to ${hi} Hz`);
    }
  }
});
