// Pops in the middle of a ride were clicks inside the wheel loops, 14 to 22 dB over the moment around them, and a
// loop brings each one back every 8 s. A real rail joint may be heard, but nothing in a loop may stand out that far.
// The same measure as sim/scripts/pops.mjs, on both trains' wheel loops.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

import { AUDIO } from '../src/config.js';

const AUDIO_DIR = new URL('../../assets/audio/', import.meta.url);
const RATE = 48000;
const POP_DB = 14;
const MS = RATE / 1000;

/** The sharpest millisecond of a sound: its third difference against the median of the 50 ms around it, dB. */
function sharpest(x) {
  const energy = [];
  for (let i = 0; i + MS + 3 <= x.length; i += MS) {
    let sum = 0;
    for (let k = i; k < i + MS; k++) sum += (x[k + 3] - 3 * x[k + 2] + 3 * x[k + 1] - x[k]) ** 2;
    energy.push(sum);
  }
  let worst = { db: -Infinity, s: 0 };
  for (let k = 25; k < energy.length - 25; k++) {
    const around = [...energy.slice(k - 25, k - 2), ...energy.slice(k + 3, k + 26)].sort((a, b) => a - b);
    const db = 10 * Math.log10((energy[k] + 1e-12) / (around[around.length >> 1] + 1e-12));
    if (db > worst.db) worst = { db, s: k / 1000 };
  }
  return worst;
}

// Each loop is checked as the game plays it at its fastest (sped up by AUDIO.motorRateRange, as at 70 mph on the 46 mph
// subway loops): that sharpens a tick by about 3 dB, and a 12 dB tick in gen_roll_tunnel_46_c read 14 in the game.
test('no wheel loop of either train has a click in it, played at its fastest', (t) => {
  const path = new URL('manifest.json', AUDIO_DIR);
  if (!existsSync(path)) return t.skip('no assets/audio/manifest.json built yet');
  const loops = JSON.parse(readFileSync(path, 'utf8')).clips.filter((c) => c.role === 'rolling');
  assert.ok(loops.length > 10, `only ${loops.length} loops found`);
  const clicks = [];
  for (const url of new Set(loops.map((c) => c.url))) {
    const run = spawnSync('ffmpeg', ['-v', 'error', '-i', new URL(url.replace(/^audio\//, ''), AUDIO_DIR).pathname, '-af', `asetrate=${Math.round(RATE * (1 + AUDIO.motorRateRange))},aresample=${RATE}`, '-f', 'f32le', '-ac', '1', '-ar', String(RATE), '-'], { maxBuffer: 1 << 28 });
    if (run.error) return t.skip('ffmpeg is not installed');
    assert.equal(run.status, 0, `${url} could not be read`);
    const { db, s } = sharpest(new Float32Array(run.stdout.buffer, run.stdout.byteOffset, run.stdout.length / 4));
    if (db >= POP_DB) clicks.push(`${url}: ${db.toFixed(0)} dB at ${s.toFixed(2)} s`);
  }
  assert.deepEqual(clicks, []);
});

// The door chime played 3.21 s and 113.21 s into the pops leg: a 1 ms click in its recording at 1.20 s, 90 ms before the
// second note. Its last 0.25 s (the low thump of the closing, from 3.3 s) is wanted and not checked here.
test('the door chime has no click before its closing thump', (t) => {
  const file = new URL('fotf_door_chime_clean.m4a', AUDIO_DIR).pathname;
  if (!existsSync(file)) return t.skip('no door chime built yet');
  const run = spawnSync('ffmpeg', ['-v', 'error', '-i', file, '-f', 'f32le', '-ac', '1', '-ar', String(RATE), '-'], { maxBuffer: 1 << 26 });
  if (run.error) return t.skip('ffmpeg is not installed');
  const x = new Float32Array(run.stdout.buffer, run.stdout.byteOffset, run.stdout.length / 4);
  const { db, s } = sharpest(x.subarray(0, Math.round(3.3 * RATE)));
  assert.ok(db < POP_DB, `a click of ${db.toFixed(0)} dB at ${s.toFixed(2)} s`);
});

// The doors closing: a click at 1.08 s of the generated recording, 15 dB over the moment around it, before the slam.
test('the doors closing have no click before the slam', (t) => {
  const file = new URL('gen_door_close_a.m4a', AUDIO_DIR).pathname;
  if (!existsSync(file)) return t.skip('no door sound built yet');
  const run = spawnSync('ffmpeg', ['-v', 'error', '-i', file, '-f', 'f32le', '-ac', '1', '-ar', String(RATE), '-'], { maxBuffer: 1 << 26 });
  if (run.error) return t.skip('ffmpeg is not installed');
  const { db, s } = sharpest(new Float32Array(run.stdout.buffer, run.stdout.byteOffset, run.stdout.length / 4));
  assert.ok(db < POP_DB, `a click of ${db.toFixed(0)} dB at ${s.toFixed(2)} s`);
});

// A stand is quiet, so a smaller tick in the loops heard there reached the 14 dB line in the game: the leg's 116.07 s,
// with the doors open. The standing hum's first join (6.47 s) and a tick in the generated crowd (4.25 s) were 11 to 14
// dB. These loops are held to 3 dB under the line.
const STAND_DB = POP_DB - 3;
test('the loops heard at a stand have no tick in them', (t) => {
  const path = new URL('manifest.json', AUDIO_DIR);
  if (!existsSync(path)) return t.skip('no assets/audio/manifest.json built yet');
  const loops = JSON.parse(readFileSync(path, 'utf8')).clips.filter((c) => c.role === 'hvac' || c.role === 'crowd');
  assert.ok(loops.length >= 3, `only ${loops.length} loops found`);
  const ticks = [];
  for (const url of new Set(loops.map((c) => c.url))) {
    const run = spawnSync('ffmpeg', ['-v', 'error', '-i', new URL(url.replace(/^audio\//, ''), AUDIO_DIR).pathname, '-f', 'f32le', '-ac', '1', '-ar', String(RATE), '-'], { maxBuffer: 1 << 28 });
    if (run.error) return t.skip('ffmpeg is not installed');
    assert.equal(run.status, 0, `${url} could not be read`);
    const { db, s } = sharpest(new Float32Array(run.stdout.buffer, run.stdout.byteOffset, run.stdout.length / 4));
    if (db >= STAND_DB) ticks.push(`${url}: ${db.toFixed(0)} dB at ${s.toFixed(2)} s`);
  }
  assert.deepEqual(ticks, []);
});
