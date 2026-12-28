// Each station with a polished floor mirrors its probe's picture from its own hall box: scripts/stationHalls.mjs
// measures it, src/stationHalls.js keeps it, placeLight.js reads it. Run with: npm test
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { test } from 'node:test';
import { ShaderChunk } from 'three';
import { HALL_BOX, PLACE } from '../src/placeLight.js';
import { HALLS, hallFor } from '../src/stationHalls.js';
import { SPOTS } from '../src/stationProbeSpots.js';
import { readGlb } from '../scripts/clearance.mjs';
import { LEFT_OUT, hasPolishedFloor, measureHall } from '../scripts/stationHalls.mjs';

const STATIONS = new URL('../../assets/sf/stations/', import.meta.url);

const sub = (p, q) => p.map((v, k) => v - q[k]);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const triangle = (a, b, c) => ({ a, u: sub(b, a), v: sub(c, a), n: cross(sub(b, a), sub(c, a)) });
/** A rectangle from corner p along edges u and v, as two triangles. */
const rectangle = (p, u, v) => {
  const [b, c, d] = [p.map((q, k) => q + u[k]), p.map((q, k) => q + u[k] + v[k]), p.map((q, k) => q + v[k])];
  return [triangle(p, b, c), triangle(p, c, d)];
};

test('the measure finds the walls, ceiling and floor of a plain hall, and its ends where its floor ends', () => {
  // A hall along x: 18 m across (z), 4 m high, 200 m long; the spot 1.5 m over its floor, 30 m off its middle.
  const hall = [
    ...rectangle([-100, 0, -9], [200, 0, 0], [0, 4, 0]), ...rectangle([-100, 0, 9], [200, 0, 0], [0, 4, 0]),
    ...rectangle([-100, 0, -9], [200, 0, 0], [0, 0, 18]), ...rectangle([-100, 4, -9], [200, 0, 0], [0, 0, 18]),
    ...rectangle([-100, 0, -9], [0, 4, 0], [0, 0, 18]), ...rectangle([100, 0, -9], [0, 4, 0], [0, 0, 18]),
  ];
  const floor = [[-90, 0, -5], [90, 0, -5], [90, 0, 5]];
  const box = measureHall({ triangles: hall, floor }, [30, 1.5, 0], [1, 0]);
  assert.deepEqual(box.min, [-9, -1.5, -120]); // across = up x along: for along +x the wall at z = 9 is across -9
  assert.deepEqual(box.max, [9, 2.5, 60]);
});

test('every station with a polished floor has its own hall box, round its probe', () => {
  for (const file of readdirSync(STATIONS).filter((f) => f.endsWith('.glb') && !f.endsWith('.web.glb'))) {
    const key = file.slice(0, -4);
    if (!SPOTS[key] || LEFT_OUT[key] || !hasPolishedFloor(readGlb(new URL(file, STATIONS)).json)) continue;
    const box = HALLS[key];
    assert.ok(box, `${key} has a polished floor and no box: run node sim/scripts/stationHalls.mjs`);
    assert.ok(Math.abs(Math.hypot(...box.along) - 1) < 1e-3, `${key}: the way along is level and of length 1`);
    for (let k = 0; k < 3; k++) assert.ok(box.min[k] < -0.5 && box.max[k] > 0.5, `${key}: the probe stands inside its box`);
    assert.equal(hallFor(SPOTS[key]), box);
  }
  assert.equal(hallFor(null), null, 'a station with no spot');
});

test('the hall box is read from the uniforms, the assumed one until a station sets its own', () => {
  assert.deepEqual([...PLACE.hallMin], HALL_BOX.min);
  assert.deepEqual([...PLACE.hallMax], HALL_BOX.max);
  assert.match(ShaderChunk.envmap_physical_pars_fragment, /uniform vec3 hallMin;/);
  assert.match(ShaderChunk.envmap_physical_pars_fragment, /lessThan\( paneAt, hallMax \)/);
});
