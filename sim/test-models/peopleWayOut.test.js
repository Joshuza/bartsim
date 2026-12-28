// Everyone who gets off a Red line train walks out of the station, at 08:00 and at 17:30, at the stations where the
// way out is a stair walked across the platform or the line ends. At El Cerrito del Norte the head of a line at
// the stair stood against the stairwell's end wall for good, a few cm off their way, and those behind them with them.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

const SECONDS = 180; // the doors open from second 20 to 45; by now the last of them is long out
const FPS = 10;
const STOPS = [
  ['north', 'West Oakland'], ['north', '12th Street / Oakland City Center'], ['north', '19th Street Oakland'],
  ['north', 'El Cerrito Plaza'], ['north', 'El Cerrito Del Norte'], ['north', 'Richmond'],
  ['south', '12th Street / Oakland City Center'], ['south', 'El Cerrito Del Norte'], ['south', 'Millbrae'],
];

for (const time of ['08:00', '17:30']) {
  test(`at ${time} everyone who gets off walks out`, async () => {
    const left = [];
    for (const [way, name] of STOPS) {
      const { people, frame } = await peopleAt(name, way, time);
      let off = 0;
      for (let i = 0; i <= SECONDS * FPS; i++) {
        frame(i / FPS);
        // anyone seen getting off, once a second: with ways out enough the last are out before second 50
        if (i % FPS === 0) off = Math.max(off, people.where().filter((p) => p.state === 'alighting' && p.station === name).length);
      }
      const still = people.where().filter((p) => p.state === 'alighting' && p.station === name);
      if (still.length) left.push(`${name} going ${way}: ${still.length} still in the station, first at s ${still[0].s.toFixed(1)} l ${still[0].l.toFixed(1)}`);
      assert.ok(off > 0, `${name} going ${way}: nobody got off`);
    }
    assert.deepEqual(left, []);
  });
}
