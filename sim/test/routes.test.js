// Run with: npm test   (node --test)
// Every line on the title screen loads, and the longer lines drive the shorter ones' track.
// The built centerlines live in ../assets (gitignored); a route whose file is not built yet is skipped.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { distanceToOpen, openStretches } from '../src/environment.js';
import { mouthsNear, PLACE, placeMouths, tunnelMouths } from '../src/placeLight.js';
import { createTrack, loadChained, sectionsAlong } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';

// Set BARTSIM_ASSETS to check another set of lines before it goes in, such as a stage folder's assets.
const ASSETS = process.env.BARTSIM_ASSETS ?? new URL('../../assets', import.meta.url).pathname;
const load = (url) => JSON.parse(readFileSync(ASSETS + url, 'utf8'));
const built = (url) => existsSync(ASSETS + url);

test('each line is named as BART names it, "Red Line" with a capital L', () => {
  // The loading screen reads "Red Line toward Richmond" and the BART map "You can drive the Red Line ..."
  // BART's own pages write the name so (bart.gov/news/articles/2026/news20260709: "the Red Line").
  for (const line of LINES) assert.match(line.name, /^(Red|Yellow|Orange|Green|Blue) Line$/, line.id);
});

test('lines have unique ids and each built centerline makes a track', async (t) => {
  assert.equal(new Set(LINES.map((r) => r.id)).size, LINES.length);
  for (const line of LINES) {
    assert.deepEqual(line.directions.map((d) => d.id), ['north', 'south'], line.id);
    for (const direction of line.directions) {
      if (!built(direction.centerlineUrl)) {
        t.diagnostic(`${direction.centerlineUrl} is not built, skipped`);
        continue;
      }
      const track = createTrack(await loadChained(direction.centerlineUrl, async (url) => load(url))); // as the title loads it
      assert.ok(track.length - track.start > 1000 && track.stations.length >= 2, `${line.id} ${direction.id}`);
    }
  }
});

test('no limit on any line is above 70 mph, the most BART runs today', async () => {
  // BART System Facts: "70 mph maximum". OpenStreetMap tags the Transbay Tube 80 mph, its design speed.
  const top = Math.round(70 * 1.609344 * 10) / 10;
  for (const line of LINES) {
    for (const direction of line.directions.filter((d) => built(d.centerlineUrl))) {
      const data = await loadChained(direction.centerlineUrl, async (url) => load(url));
      const over = data.speed_limits.filter((r) => r.kmh > top).map((r) => `s ${r.s0} to ${r.s1}: ${r.kmh} km/h`);
      assert.deepEqual(over, [], `${line.id} ${direction.id}`);
    }
  }
});

test('each line runs the same stations both ways', async (t) => {
  for (const line of LINES) {
    if (!line.directions.every((d) => built(d.centerlineUrl))) {
      t.diagnostic(`${line.id}: a direction is not built, skipped`);
      continue;
    }
    const [north, south] = await Promise.all(line.directions.map((d) => loadChained(d.centerlineUrl, async (url) => load(url))));
    const names = (data) => [...data.stations].sort((a, b) => a.s_center - b.s_center).map((st) => st.name);
    assert.deepEqual(names(south), names(north).reverse(), line.id);
  }
});

test('the West Oakland route repeats the San Francisco track to its end, then goes on', (t) => {
  const [sf, east] = ['/sf/centerline.json', '/sf/centerline_west_oakland.json'];
  if (!built(sf) || !built(east)) return t.skip('centerlines not built');
  const a = createTrack(load(sf));
  const b = createTrack(load(east));
  for (let s = 0; s <= a.length; s += 250) assert.deepEqual(b.at(s), a.at(s), `position at s ${s}`);
  assert.deepEqual(b.stations.slice(0, a.stations.length).map((st) => st.name), a.stations.map((st) => st.name));
  assert.equal(b.stations.at(-1).name, 'West Oakland');
  assert.ok(b.length > a.length + 9000);
});

test('the aerial track to West Oakland counts as open air', () => {
  const centerline = { segments: [{ kind: 'tunnel', s0: 0, s1: 17757 }, { kind: 'at_grade', s0: 17757, s1: 17906 }, { kind: 'bridge', s0: 17906, s1: 20068 }] };
  assert.deepEqual(openStretches({ sections: [{ type: 'aerial', s0: 17906, s1: 19548 }] }, centerline), [[17757, 20068]]);
});

test('the Red Line keeps the West Oakland route exactly and adds SFO to Daly City before it and Oakland to Richmond after it', (t) => {
  const [east, red] = ['/sf/centerline_west_oakland.json', '/sf/centerline_red.json'];
  if (!built(east) || !built(red)) return t.skip('centerlines not built');
  const a = createTrack(load(east));
  const b = createTrack(load(red));
  for (let s = 0; s <= a.length; s += 250) assert.deepEqual(b.at(s), a.at(s), `position at s ${s}`);
  const names = b.stations.map((st) => st.name);
  assert.deepEqual(names.slice(5, 5 + a.stations.length), a.stations.map((st) => st.name));
  assert.equal(names[0], 'San Francisco International Airport');
  assert.equal(names.at(-1), 'Richmond');
  assert.equal(names.length, 23);
  // South of Balboa Park the arclength is negative, so every San Francisco model keeps its s.
  assert.ok(b.start < -15000 && b.length > 42000);
  assert.ok(b.stopPoint(b.stations[0]) > b.start);
});

test('each direction names the line and destination its train shows and announces', () => {
  for (const line of LINES) {
    for (const direction of line.directions) {
      assert.ok(direction.service?.destination, `${line.id} ${direction.id} has a destination`);
      assert.ok(line.name.startsWith(direction.service.line), `${line.id} ${direction.id}: ${direction.service.line}`);
      // "toward SFO" for SFO Airport: the HUD's words name the same place as the cab's screen.
      assert.ok(direction.service.destination.startsWith(direction.toward.replace(/^toward /, '')), `${line.id} ${direction.id}: ${direction.toward} / ${direction.service.destination}`);
    }
  }
  const destination = (id, way) => LINES.find((l) => l.id === id).directions.find((d) => d.id === way).service.destination;
  assert.equal(destination('red', 'south'), 'Millbrae');
  assert.equal(destination('yellow', 'south'), 'SFO Airport');
});

test('from anywhere on the Red Line in the open, the open track in view stands in daylight and the tunnels do not', async (t) => {
  const STEP_M = 25;
  const IN_VIEW_M = 300;
  const { directions } = LINES.find((line) => line.id === 'red');
  for (const { id: way, centerlineUrl } of directions) {
    if (!built(centerlineUrl)) {
      t.diagnostic(`${centerlineUrl} is not built, skipped`);
      continue;
    }
    const data = await loadChained(centerlineUrl, async (url) => load(url));
    const track = createTrack(data);
    const stretches = openStretches(sectionsAlong(load('/sf/sections.json'), data), data);
    const mouths = tunnelMouths(stretches, track.start, track.length);
    const shortest = Math.min(...stretches.slice(1).map(([a], i) => a - stretches[i][1]));
    assert.ok(shortest >= 5, `${way}: a tunnel of ${shortest.toFixed(1)} m is a joint in the data`);
    const wrong = [];
    for (const [a, b] of stretches) {
      for (let s = Math.ceil(a) + 1; s < Math.min(b, track.length - 2); s += STEP_M) {
        placeMouths(mouthsNear(mouths, s, false), track.at);
        for (let seen = Math.max(s - IN_VIEW_M, track.start + 2); seen < Math.min(s + IN_VIEW_M, track.length - 2); seen += STEP_M) {
          const [x, y, z] = track.at(seen);
          const deepest = Math.max(...[PLACE.mouthA, PLACE.mouthB].map((m, i) => { // as the shader works it out
            const d = m[0] * x + m[1] * y + m[2] * z + m[3];
            const [end, next, nextEnd] = [PLACE.beyondA, PLACE.beyondB][i];
            return Math.max(Math.min(d, end - d), Math.min(d - next, nextEnd - d));
          }));
          const inside = distanceToOpen(stretches, seen);
          if (inside === 0 ? deepest > 5 : inside > 30 && deepest < 20) wrong.push(`${Math.round(seen)} from ${Math.round(s)}`);
        }
      }
    }
    assert.deepEqual(wrong.slice(0, 12), [], `${way}: open track drawn dark, or a tunnel in daylight (${wrong.length} places)`);
  }
});
