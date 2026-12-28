// The escalators are heard near them, on foot, and nowhere else: in the cab and the seats they clicked as the
// train braked. Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createEscalatorSound, escalatorHeard } from '../src/audio/escalator.js';
import { FakeContext, recording } from '../test/fakeAudio.js';

const listener = (x, inside = false) => ({ inside, toPoint: (p) => ({ distance: Math.abs(p.x - x), side: Math.sign(p.x - x) }) });
const PLACES = [{ x: 0, y: 0, z: 0 }, { x: 40, y: 0, z: 0 }];

test('the nearest escalator is heard, from its side, and is gone 8 m away', () => {
  assert.deepEqual(escalatorHeard(PLACES, listener(1)), { level: 1, side: -1 });
  assert.equal(escalatorHeard(PLACES, listener(39)).side, 1);
  assert.equal(escalatorHeard(PLACES, listener(8)).level, 0);
  assert.equal(escalatorHeard(PLACES, listener(20)).level, 0);
  assert.ok(escalatorHeard(PLACES, listener(5)).level < escalatorHeard(PLACES, listener(3)).level);
});

test('nothing is heard of it from the cab or a seat, however near, nor at a station without one', () => {
  assert.equal(escalatorHeard(PLACES, listener(0, true)).level, 0);
  assert.equal(escalatorHeard([], listener(0)).level, 0);
});

test('its loop is silent until somebody stands near it', () => {
  const context = new FakeContext();
  const sound = createEscalatorSound(context, [{ buffer: recording(10, 8000), gain: 0.5 }], [context.destination]);
  sound.update(PLACES, listener(0, true));
  context.advance(2);
  assert.equal(context.heard, 0);
  sound.update(PLACES, listener(0));
  context.advance(3);
  assert.ok(Math.abs(context.heard - 0.5) < 0.02, `heard ${context.heard}`);
});

test('the places are where the stations have escalators: four at Ashby, and one up to each platform at El Cerrito Plaza, beside its stair', async () => {
  const { onStraightTrack } = await import('./peopleStage.js');
  const red = JSON.parse(readFileSync(new URL('../../assets/people/platforms_red.json', import.meta.url), 'utf8')).stations;
  const placesAt = async (name) => (await onStraightTrack({ name, ...red[name] })).people.escalators;
  const ashby = await placesAt('Ashby');
  const built = red.Ashby.exits.filter((exit) => exit.kind === 'escalator');
  assert.equal(ashby.length, 4);
  for (const { s, l } of built) assert.ok(ashby.some((p) => Math.abs(p.z + s) < 0.01 && Math.abs(Math.abs(p.x) - l) < 0.01), `none at s ${s}, l ${l}`);
  assert.ok((await placesAt('El Cerrito Plaza')).length > 0);
  assert.equal(red['El Cerrito Plaza'].exits.filter((exit) => exit.kind === 'stair').length, 2, 'and one down each stair');
});
