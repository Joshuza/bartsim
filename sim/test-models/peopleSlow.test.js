// On a slow computer the passengers keep up with the train: the same riders are aboard when its doors shut at 5 frames a
// second as at 60. The real src/people.js runs one stop at 17:30, its doors open from second 20 to 45. Someone
// already in the doorway as they shut goes on in (doorsShut); nobody else boards after that.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { peopleAt } from './peopleStage.js';

const RATES = [5, 8, 15, 60];
const SHUT_S = 45;

/** How many of the crowd go into the train, and how many of them were not yet boarding when its doors shut. */
async function boardedAt(name, fps) {
  const real = globalThis.testPeople.asset;
  let here;
  // This train is everyone's, nobody gets off, and nobody comes in after the crowd is drawn: who is there does not hang on the frame rate.
  globalThis.testPeople.asset = (url) => {
    const data = real(url);
    if (url !== '/people/ridership.json') return data;
    here = data.stations[name];
    here.east_bay_on_red = here.toward_east_bay;
    here.arriving_from_south = here.arriving_from_south.map(() => 0);
    return data;
  };
  try {
    const { people, frame } = await peopleAt(name);
    const boarding = new Set();
    const aboard = { in: 0, late: 0 };
    let atShut = null; // who was boarding in the last frame before the doors shut
    for (let i = 0; i <= 55 * fps; i++) {
      const t = i / fps;
      if (i === 2) here.toward_east_bay = here.southbound = here.southbound.map(() => 0);
      if (t >= SHUT_S && !atShut) atShut = new Set(boarding);
      frame(t);
      const now = new Map(people.where().map((p) => [p.id, p.state]));
      for (const id of boarding) {
        if (now.get(id) === 'boarding') continue;
        boarding.delete(id);
        if (now.has(id)) continue;
        aboard.in += 1;
        if (atShut && !atShut.has(id)) aboard.late += 1;
      }
      for (const [id, state] of now) if (state === 'boarding') boarding.add(id);
    }
    return aboard;
  } finally {
    globalThis.testPeople.asset = real;
  }
}

for (const name of ['Glen Park', 'Powell Street', 'Downtown Berkeley']) {
  test(`${name}: as many riders are aboard when the doors shut at ${RATES.join(', ')} frames a second`, async () => {
    const counts = [];
    for (const fps of RATES) counts.push(await boardedAt(name, fps));
    const aboard = counts.map((c) => c.in);
    assert.ok(Math.min(...aboard) > 0, 'nobody boards at all');
    // within one rider: at Glen Park 11 or 12 make it, by the frame rate (the doors' own draws no longer hang on it)
    assert.ok(Math.max(...aboard) - Math.min(...aboard) <= 1, `aboard at ${RATES.join(', ')} frames a second: ${aboard.join(', ')}`);
    counts.forEach((c, i) => assert.equal(c.late, 0, `${RATES[i]} frames a second: ${c.late} not in the doorway walked in after the doors shut`));
  });
}
