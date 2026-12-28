// Someone who sets off from a wait at the foot of an escalator walks onto it, a stride, before standing to ride. From a
// wait a third of a metre short, at El Cerrito del Norte, the walk lasted a frame or two at 10 frames a second, so
// they flicked from standing to walking and back.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { setTrain } from '../src/config.js';
import { peopleAt } from './peopleStage.js';

const SET_OFF_S = 0.25; // people.js: one who sets off walks at least this long
const RIDES_M = 0.05; // standing, yet carried at least this far in the next RIDE_S: on an escalator
const RIDE_S = 0.4;
const STOP = 'El Cerrito Del Norte';

/** Every walk that ended with the walker standing on a moving escalator: [second it ended, how long it lasted]. */
async function ridesFrom(time, fps) {
  setTrain('fotf');
  const { people, frame } = await peopleAt(STOP, 'north', time);
  const track = new Map(); // id -> { walking, since, frames: [{ t, s, l, u, walking }] }
  const short = [];
  let count = 0;
  for (let i = 0; i <= 120 * fps; i++) {
    const t = i / fps;
    frame(t);
    for (const p of people.where()) {
      if (p.station !== STOP || p.state !== 'alighting') continue;
      const walking = /_(walk|run)$/.test(p.clip ?? '');
      const a = track.get(p.id) ?? { walking, since: t, ended: null, frames: [] };
      if (a.walking && !walking) a.ended = { t, lasted: t - a.since, s: p.s, l: p.l, u: p.u };
      if (walking !== a.walking) [a.walking, a.since] = [walking, t];
      // a walk that ended RIDE_S ago: were they carried since, standing?
      if (a.ended && !walking && t - a.ended.t >= RIDE_S) {
        if (Math.hypot(p.s - a.ended.s, p.l - a.ended.l, p.u - a.ended.u) >= RIDES_M) {
          count += 1;
          if (a.ended.lasted < SET_OFF_S - 1e-9) short.push(`second ${a.ended.t.toFixed(1)}, ${Math.round(a.ended.lasted * fps)} frames`);
        }
        a.ended = null;
      }
      if (walking) a.ended = null;
      track.set(p.id, a);
    }
  }
  return { count, short };
}

for (const fps of [10, 30]) {
  test(`at ${fps} frames a second, nobody steps onto an escalator in less than a stride`, async () => {
    let count = 0;
    const short = [];
    for (const time of ['16:30', '17:30']) {
      const r = await ridesFrom(time, fps);
      count += r.count;
      short.push(...r.short.map((s) => `${time}: ${s}`));
    }
    assert.ok(count > 0, 'nobody stepped onto the escalator: the test saw nothing');
    assert.deepEqual(short, [], `${short.length} of ${count} stepped on too briefly`);
  });
}
