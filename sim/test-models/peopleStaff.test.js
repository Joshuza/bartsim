// The platform staff: a busker at Powell and Montgomery, now and then a cleaner or a pair of police walking the
// platform. They keep the riders' rules: nobody walks through them or anything, and the busker keeps out of the way.
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BUSKER_TAKEN_M, SHARES, visitStaff } from '../src/peopleStaff.js';
import { faultsAt, peopleAt } from './peopleStage.js';

const HAVE_STAFF = existsSync(new URL('../../assets/people/staff.json', import.meta.url));
const SECONDS = 600; // long enough to come down, walk a Market Street platform's length at a cart's pace and go up again
const FPS = 10;

/** Runs fn with every one of the staff there on every visit. */
async function withEveryone(fn) {
  const shares = { ...SHARES };
  Object.assign(SHARES, { busker: 1, cleaner: 1, police: 1 });
  try {
    await fn();
  } finally {
    Object.assign(SHARES, shares);
  }
}

test('a busker is only drawn at Powell and Montgomery, and every visit draws the same count', () => {
  const draws = (name) => {
    let n = 0;
    const there = visitStaff(name, () => (n++, 0));
    return { there, n };
  };
  const powell = draws('Powell Street');
  const glen = draws('Glen Park');
  assert.deepEqual(powell.there, ['busker', 'cleaner', 'police']);
  assert.deepEqual(glen.there, ['cleaner', 'police']);
  assert.equal(powell.n, glen.n);
});

test('at Montgomery the busker plays in place, clear of everyone waiting, and the walkers come and go', { skip: !HAVE_STAFF && 'no assets/people/staff.json' }, () => withEveryone(async () => {
  const { people, frame } = await peopleAt('Montgomery Street', 'north');
  let busker = null;
  const walkersSeen = new Set();
  let watched = false;
  let policeAtDoors = false; // only those on the platform when the doors open stop to watch
  for (let i = 0; i < SECONDS * FPS; i++) {
    const t = i / FPS;
    frame(t);
    const here = people.where().filter((p) => p.station === 'Montgomery Street');
    const playing = here.find((p) => p.state === 'busking');
    if (busker && playing) assert.ok(Math.hypot(playing.s - busker.s, playing.l - busker.l) < 1e-6, `the busker moved at second ${t}`);
    busker ??= playing;
    assert.equal(Boolean(people.busker), Boolean(playing), `the sound's busker and the one playing differ at second ${t}`);
    for (const p of here) {
      if (p.state === 'patrolling') walkersSeen.add(p.id);
      if (p.state === 'patrolling' && /_look$/.test(p.clip) && t >= 20 && t < 45) watched = true;
      if (p.state === 'patrolling' && t === 20 && Math.abs(p.u - here[0].u) < 0.05 && /staff0[01]/.test(p.clip)) policeAtDoors = true;
      // the busker's floor is taken: nobody is placed or steps aside onto it (a cell's width of slack)
      if (busker && p.state === 'waiting') assert.ok(Math.hypot(p.s - busker.s, p.l - busker.l) >= BUSKER_TAKEN_M - 0.3, `a rider waits on the busker's things at second ${t}`);
    }
    if (i === 10 * FPS) assert.ok(busker, 'the busker is there once the crowd is placed');
  }
  assert.equal(walkersSeen.size, 3, 'two police and a cleaner walked the platform');
  assert.equal(watched, policeAtDoors, 'police on the platform stop to watch the train with its doors open');
  assert.equal(people.where().filter((p) => p.state === 'patrolling').length, 0, `still walking after ${SECONDS} s`);
}));

test('with the staff about, nobody at Powell or Montgomery walks through anything or on the spot', { skip: !HAVE_STAFF && 'no assets/people/staff.json' }, () => withEveryone(async () => {
  for (const name of ['Powell Street', 'Montgomery Street']) {
    const { walkers, faults } = await faultsAt(name, 'north', { seconds: SECONDS, fps: FPS });
    assert.ok(walkers > 0);
    assert.deepEqual(faults, []);
  }
}));
