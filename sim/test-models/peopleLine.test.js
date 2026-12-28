// A door's line moves up one by one when its front rider boards, each after a short human delay, never all in the same
// frame. The real src/people.js runs one stop.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { CAR } from '../src/config.js';
import { doorOffsets, lineWithoutTwin } from '../src/peoplePlacement.js';
import { peopleAt, redStation } from './peopleStage.js';

// How many in each line moved up at one stop, failing if two in one line set off in the same frame.
async function movesUp(name, way, time) {
  const stop = redStation(name).s_center + (CAR.count * CAR.pitchM) / 2;
  const doors = doorOffsets(CAR.count).map((d) => stop - d);
  // a line is the people on one side of one door
  const lineOf = (s) => {
    const door = doors.reduce((a, b) => (Math.abs(b - s) < Math.abs(a - s) ? b : a));
    return `${door.toFixed(1)}${s < door ? '-' : '+'}`;
  };
  const { people, frame } = await peopleAt(name, way, time);
  const was = new Map();
  const movedUp = new Map(); // line: how many in it moved up
  for (let i = 0; i < 45 * 30; i++) {
    frame(i / 30);
    const setOff = new Map(); // line: how many in it left their place this frame
    for (const p of people.where()) {
      if (was.get(p.id) === 'queued' && p.state === 'queueing') {
        const line = lineOf(p.s);
        setOff.set(line, (setOff.get(line) ?? 0) + 1);
        movedUp.set(line, (movedUp.get(line) ?? 0) + 1);
      }
      was.set(p.id, p.state);
    }
    for (const [line, n] of setOff) assert.equal(n, 1, `${name}, second ${(i / 30).toFixed(2)}: ${n} in the line at ${line} set off together`);
  }
  return movedUp;
}

// Both stations in one test, and also in the evening rush out of the city: how many stand in a line when the doors open
// depends on the crowd drawn, and at one station or hour alone some draws leave no line where two moved up, which tells
// nothing (the doors' own random stream drew such a crowd at both stations at the default hour).
test('when the front rider boards, the others in the line move up one at a time, at Embarcadero and Montgomery', async () => {
  let most = 0;
  for (const name of ['Embarcadero', 'Montgomery Street']) for (const [way, time] of [[], ['north', '17:30']]) most = Math.max(most, ...(await movesUp(name, way, time)).values());
  assert.ok(most >= 2, 'in no line did two move up: too few to tell');
});

test('a door line never takes the same person twice: the line across the door, or a later train', () => {
  const queue = { [-1]: [{ variant: 3 }], [1]: [{ variant: 5 }, { variant: 7 }] };
  const yes = () => true;
  assert.equal(lineWithoutTwin(queue, 1, 2, yes), 1, 'no copy in the line they head for: they join it');
  assert.equal(lineWithoutTwin(queue, 1, 7, yes), -1, 'a copy there: the line across the door');
  assert.equal(lineWithoutTwin(queue, 1, 7, () => false), 0, 'and if that line is not for them, they wait');
  assert.equal(lineWithoutTwin({ [-1]: [{ variant: 7 }], [1]: [{ variant: 7 }] }, 1, 7, yes), 0, 'a copy in both: they wait');
});

test('at Embarcadero and Montgomery no one stands in a door line with a copy of themself', async () => {
  for (const name of ['Embarcadero', 'Montgomery Street']) {
    const stop = redStation(name).s_center + (CAR.count * CAR.pitchM) / 2;
    const doors = doorOffsets(CAR.count).map((d) => stop - d);
    const lineOf = (s) => {
      const door = doors.reduce((a, b) => (Math.abs(b - s) < Math.abs(a - s) ? b : a));
      return `${door.toFixed(1)}${s < door ? '-' : '+'}`;
    };
    const { people, frame } = await peopleAt(name);
    let queued = 0;
    for (let i = 0; i < 45 * 10; i++) {
      frame(i / 10);
      const seen = new Map(); // line and look: who stands there
      for (const p of people.where().filter((q) => q.state === 'queued')) {
        queued += 1;
        const key = `${lineOf(p.s)} ${p.variant}`;
        assert.ok(!seen.has(key), `${name}, second ${(i / 10).toFixed(1)}: ${p.variant} twice in the line at ${lineOf(p.s)}`);
        seen.set(key, p.id);
      }
    }
    assert.ok(queued > 0, `${name}: no one queued, which tells nothing`);
  }
});
