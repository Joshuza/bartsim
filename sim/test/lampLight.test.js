// The lamps' light on the ground (lampLight.js): the picture is drawn again only once the camera has gone some
// way, or at the next update after stale(), which a restored graphics context calls as the picture comes back empty.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { createLampLight, LAMP_ROW } from '../src/lampLight.js';

test('the light is drawn again after stale(), where the camera stands still', () => {
  let draws = 0;
  const renderer = {
    getRenderTarget: () => null, setRenderTarget() {}, getClearColor: (colour) => colour, getClearAlpha: () => 1,
    setClearColor() {}, clear() {}, render() { draws += 1; },
  };
  const light = createLampLight(new Float32Array(LAMP_ROW)); // one street lamp at the origin
  const eye = new THREE.Vector3();
  light.update(renderer, eye, 1);
  light.update(renderer, eye, 1);
  assert.equal(draws, 1, 'standing still, it is drawn once');
  light.stale();
  light.update(renderer, eye, 1);
  assert.equal(draws, 2);
  light.update(renderer, eye, 0);
  light.stale();
  light.update(renderer, eye, 0);
  assert.equal(draws, 2, 'by day it is never drawn');
});

const assets = new URL('../../assets/sf/', import.meta.url);
test("SFO's hall has none of the lamps, as its baked light holds them already", { skip: !existsSync(new URL('lamps.bin', assets)) && 'no assets' }, () => {
  const bytes = readFileSync(new URL('lamps.bin', assets));
  const rows = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const line = JSON.parse(readFileSync(new URL('centerline_red.json', assets)));
  const sfo = line.stations.find((station) => station.name.startsWith('San Francisco International')).s_center;
  const [, east, north] = line.points.reduce((best, point) => (Math.abs(point[0] - sfo) < Math.abs(best[0] - sfo) ? point : best));
  let inHall = 0;
  let ofStations = 0;
  for (let i = 0; i < rows.length; i += LAMP_ROW) {
    if (rows[i + 4] < 3 || rows[i + 4] === 6) continue; // a street's, or a path's under the aerial
    ofStations += 1;
    if (Math.hypot(rows[i] - east, rows[i + 2] + north) < 100) inHall += 1;
  }
  assert.equal(inHall, 0);
  assert.ok(ofStations > 1000, 'the open stations keep theirs');
});

test("no station lamp comes from a hall under its platform, which would pull the light's height down", { skip: !existsSync(new URL('lamps.bin', assets)) && 'no assets' }, () => {
  const bytes = readFileSync(new URL('lamps.bin', assets));
  const rows = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const { points } = JSON.parse(readFileSync(new URL('centerline_red.json', assets)));
  let low = 0;
  for (let i = 0; i < rows.length; i += LAMP_ROW) {
    if (rows[i + 4] < 3 || rows[i + 4] === 6) continue; // a street's, or a path's under the aerial
    const away = (point) => Math.hypot(rows[i] - point[1], rows[i + 2] + point[2]);
    const nearest = points.reduce((best, point) => (away(point) < away(best) ? point : best));
    if (away(nearest) > 60) continue; // Millbrae's, on a track this file does not have
    if (rows[i + 1] - nearest[3] < 0.9) low += 1; // the platform is 1 m over the rail
  }
  assert.equal(low, 0);
});
