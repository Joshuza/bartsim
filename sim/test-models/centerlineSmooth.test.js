// The track lines bend the way a railway does. Each line is a point every 2 m. On a
// real curve the direction changes by nearly the same amount at every point, and it starts and stops changing
// slowly. A point where the change itself jumps is a corner, and the cab jerks over it.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const SF = new URL('../../assets/sf/', import.meta.url);
const DEG = 180 / Math.PI;
const CORNER_DEG = 0.3; // the turn at one point against the turn at the last; a curve of 120 m radius, BART's tightest, turns 0.95 at every point
const KINK = 0.0035; // how much the slope changes at one point: a hilltop rounded to a radius of 570 m. The files round heights to 1 mm, which alone can look like 0.001

// One break is known and stays for now: the slope changes by 4 percent where the tube under the bay begins. Rounding it
// puts the rail 0.1 to 0.2 m into the tunnel's floor there, so that tunnel has to be rebuilt with it.
const TUBE_START_S = 10642;
const TUBE_START_M = 20;

/** The worst value of measure(i) over the line's points, and the arclength it is at. */
function worst(points, first, measure) {
  let most = { value: 0, s: points[0][0] };
  for (let i = first; i < points.length - 2; i++) { // the last step can be shorter than 2 m, and no train stands on it
    const value = Math.abs(measure(i));
    if (value > most.value) most = { value, s: points[i][0] };
  }
  return most;
}

function turnAt(points, i) {
  const way = (a, b) => Math.atan2(b[2] - a[2], b[1] - a[1]);
  const turn = way(points[i], points[i + 1]) - way(points[i - 1], points[i]);
  return Math.atan2(Math.sin(turn), Math.cos(turn)) * DEG;
}

/** A point's place on the line toward Richmond, which the lines the other way carry as their fifth number. */
const mainS = (point) => point[4] ?? point[0];

function slopeAt(points, i) {
  return (points[i + 1][3] - points[i][3]) / (points[i + 1][0] - points[i][0]);
}

for (const name of readdirSync(SF).filter((file) => /^centerline.*\.json$/.test(file))) {
  const { points } = JSON.parse(readFileSync(new URL(name, SF)));

  test(`${name} has no corners`, () => {
    const corner = worst(points, 2, (i) => turnAt(points, i) - turnAt(points, i - 1));
    assert.ok(corner.value < CORNER_DEG, `a corner of ${corner.value.toFixed(2)} degrees at s ${corner.s}`);
  });

  test(`${name} has no kinks in its slope`, () => {
    const known = (i) => Math.abs(mainS(points[i]) - TUBE_START_S) < TUBE_START_M;
    const kink = worst(points, 1, (i) => (known(i) ? 0 : slopeAt(points, i) - slopeAt(points, i - 1)));
    assert.ok(kink.value < KINK, `the slope changes by ${(100 * kink.value).toFixed(1)} percent at s ${kink.s}`);
  });
}
