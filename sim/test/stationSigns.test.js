// No poster, map, board or print at a station floats off what it is on. After a station is built or baked,
// pipeline/lay_station_signs.py lays them flat; this fails until that is done.
// A pass is kept by content in data/cache/station_signs: one empty file per model and checker, named by the sha1 of the
// model's bytes, and of everything else the check depends on: the four modules it runs, this file, the Python it runs in,
// and the model's folder (check_flicker.grid_most measures a station by where it lies). A change to any of them checks the
// model again in full; an unchanged one is not read twice. The cache is only a saving: where it cannot be written (a copy
// without data/), every model is checked, cold. Each check takes about 30 s of work but over 2 min on a busy Mac, hence the long timeout.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = `${root}tools/lidar/.venv/bin/python`;
const folder = process.env.STATION_MODELS ?? `${root}assets/sf/stations`;
const stations = existsSync(folder) ? readdirSync(folder).filter((name) => name.endsWith('.glb') && !name.endsWith('.web.glb')) : [];
const skip = !(existsSync(python) && stations.length) && 'the measuring tools or the stations are not installed';
const CHECKER = [...['lay_station_signs', 'lay_signs', 'check_signs', 'check_flicker'].map((name) => `${root}pipeline/${name}.py`),
  fileURLToPath(import.meta.url), `${root}tools/lidar/.venv/pyvenv.cfg`];
const CACHE = `${root}data/cache/station_signs`;
const sha1 = (...files) => files.reduce((hash, file) => hash.update(readFileSync(file)), createHash('sha1')).digest('hex');
const keep = (write) => { try { write(); } catch { /* no cache here: the next run checks again */ } };

test('the signs at every station lie flat on what they are on', { concurrency: 4, skip }, async (t) => {
  const checker = createHash('sha1').update(sha1(...CHECKER.filter(existsSync))).update(folder).digest('hex').slice(0, 16);
  keep(() => mkdirSync(CACHE, { recursive: true }));
  await Promise.all(stations.map((name) => t.test(name, async () => {
    const passed = `${CACHE}/${sha1(`${folder}/${name}`)}-${checker}.ok`;
    if (existsSync(passed)) return;
    const said = await new Promise((done) => execFile(python, [`${root}pipeline/lay_station_signs.py`, '--check', `${folder}/${name}`], { timeout: 600_000 }, (error, _, stderr) => done(error && (stderr || String(error)))));
    assert.equal(said, null, `${said}Run pipeline/lay_station_signs.py on it, then npm run optimize.`);
    keep(() => writeFileSync(passed, ''));
  })));
});
