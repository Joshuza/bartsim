// The narrow slope along every platform edge is lit like the face under it, so no black line shows under the yellow strip.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const stations = readdirSync(`${root}assets/sf/stations`).filter((name) => name.endsWith('.glb') && !name.endsWith('.web.glb'));
const MOST_M = 0.5;

test('no platform edge has a black line along it', () => {
  const paths = stations.map((name) => `assets/sf/stations/${name}`);
  const told = execFileSync('tools/lidar/.venv/bin/python', ['pipeline/light_platform_edges.py', ...paths], { cwd: root, encoding: 'utf8' });
  const edges = [...told.matchAll(/^(\S+\.glb): (\d+) m of edge strip, ([\d.]+) m dark/gm)].map(([, name, metres, dark]) => ({ name, metres: +metres, dark: +dark }));
  assert.equal(edges.length, stations.length, told);
  assert.ok(edges.filter((e) => e.metres > 100).length >= 12, `too few stations with an edge strip:\n${told}`);
  const black = edges.filter((e) => e.dark > MOST_M).map((e) => `${e.name}: ${e.dark} m`);
  assert.deepEqual(black, [], 'mend with: tools/lidar/.venv/bin/python pipeline/light_platform_edges.py --fix IN.glb OUT.glb');
});

test('the wall name plates of the mended stations have screws of the real size', () => {
  const big = ['red_downtown_berkeley', 'red_san_bruno', 'red_12th_street_oakland_city_center', 'red_19th_street_oakland', '16th_mission', '24th_mission', 'civic_center'].filter((name) => {
    try {
      execFileSync('tools/lidar/.venv/bin/python', ['pipeline/small_screws.py', `assets/sf/stations/${name}.glb`, '/dev/null'], { cwd: root, encoding: 'utf8', stdio: 'pipe' });
      return true;
    } catch (error) {
      assert.match(String(error.stderr), /no screws found/);
      return false;
    }
  });
  assert.deepEqual(big, [], 'mend with: tools/lidar/.venv/bin/python pipeline/small_screws.py IN.glb OUT.glb');
});

test("the words on 12th St's wall plates stand as far off the plate's foot as on the real one", () => {
  const model = 'assets/sf/stations/red_12th_street_oakland_city_center.glb';
  execFileSync('tools/lidar/.venv/bin/python', ['pipeline/plate_words.py', '--check', model], { cwd: root, encoding: 'utf8', stdio: 'pipe' });
});

test('the coping past the yellow strip at 24th and 16th St is red tile like the floor, not a black line', () => {
  const paths = ['24th_mission', '16th_mission'].map((name) => `assets/sf/stations/${name}.glb`);
  execFileSync('tools/lidar/.venv/bin/python', ['pipeline/red_coping.py', '--check', ...paths], { cwd: root, encoding: 'utf8', stdio: 'pipe' });
});
