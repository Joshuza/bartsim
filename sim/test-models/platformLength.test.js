// Every platform of the game's lines holds a 10-car train, and at every stop all of its doors open over the platform (Civic Center
// and Montgomery Street were drawn 8 m short, so southbound trains stopped 8 m from where BART's do). Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { CAR, setCars, setTrain } from '../src/config.js';
import { doorOffsets } from '../src/peoplePlacement.js';
import { createTrack, loadChained } from '../src/track.js';
import { LINES } from '../src/ui/routes.js';

const read = (url) => JSON.parse(readFileSync(new URL(`../../assets${url}`, import.meta.url), 'utf8'));
const TRAIN_M = 212.6; // ten cars of the Fleet of the Future over the couplers
// Drawn a little shorter than a full train in OpenStreetMap, and not measured against film yet: their length to the decimetre, so nobody shortens them further.
const SHORT_M = { 'Colma': 211.2, '16th Street / Mission': 211.9, 'Millbrae (Caltrain Transfer Platform)': 210.3, 'Millbrae': 210.3 };

for (const line of LINES) for (const { id, centerlineUrl } of line.directions) {
  test(`${line.id} ${id}: a 10-car train fits every platform, with all its doors`, async () => {
    const track = createTrack(await loadChained(centerlineUrl, async (url) => read(url)));
    setTrain('fotf');
    setCars(10);
    const faults = [];
    for (const st of track.stations) {
      const length = st.s_platform_end - st.s_platform_start;
      if (length < (SHORT_M[st.name] ?? TRAIN_M) - 0.05) faults.push(`${st.name} is ${length.toFixed(1)} m long`);
      const doors = doorOffsets(CAR.count).map((d) => track.stopPoint(st) - d);
      const off = doors.filter((s) => s < st.s_platform_start || s > st.s_platform_end);
      if (off.length) faults.push(`${st.name}: ${off.length} doors off the platform`);
    }
    assert.deepEqual(faults, []);
  });
}

// SFO's platforms were 9.35 m short, so ten cars were pushed 7 m nearer the buffers than eight and opened their doors beside the door tiles.
test('at SFO a train of any length stops 10 m short of the buffers, with its doors at the same tiles', async () => {
  const track = createTrack(await loadChained('/sf/centerline_red_toward_millbrae.json', async (url) => read(url)));
  const sfo = track.stations.find((st) => st.name === 'San Francisco International Airport');
  setTrain('fotf');
  const at = (cars) => { setCars(cars); const stop = track.stopPoint(sfo); return { short: sfo.s_platform_end - stop, doors: doorOffsets(CAR.count).map((d) => stop - d) }; };
  const full = at(10);
  assert.ok(sfo.s_platform_end - sfo.s_platform_start > 221.5, 'the platform is as long as OpenStreetMap draws its edges');
  for (const cars of [3, 6, 8, 10]) {
    const { short, doors } = at(cars);
    assert.ok(Math.abs(short - 10) < 0.05, `${cars} cars stop ${short.toFixed(1)} m short of the buffers`);
    for (const s of doors) assert.ok(Math.min(...full.doors.map((d) => Math.abs(d - s))) < 0.5, `${cars} cars: a door ${s.toFixed(1)} away from a ten-car train's`);
  }
  setCars(10);
});
