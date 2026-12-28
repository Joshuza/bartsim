// The line map in words, for a screen reader (src/ui/mapWords.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mapWords } from '../src/ui/mapWords.js';

const stations = [
  { name: 'San Bruno', platform_side: 'left' },
  { name: 'San Francisco International Airport', platform_side: 'left', reverse: { fold_s: 0 } },
  { name: 'Millbrae', platform_side: 'both' },
];

test('the stops still ahead, in order, with the turn round at SFO and the platform side', () => {
  const { here, ahead } = mapWords(stations, { phase: 'dwell', target: 1 });
  assert.equal(here, 'At San Bruno');
  assert.deepEqual(ahead.map((words) => words.replace(/^[^,]*, /, '')), ['platform on the left, the train changes ends here', 'platforms on both sides']);
  assert.match(ahead.at(-1), /^Millbrae/);
});

test('it follows the trip: on the way, and at the end', () => {
  assert.equal(mapWords(stations, { phase: 'running', target: 1 }).here, 'Left San Bruno');
  assert.equal(mapWords(stations, { phase: 'running', target: 2 }).ahead.length, 1);
  assert.deepEqual(mapWords(stations, { phase: 'finished', target: 3 }), { here: 'At Millbrae', ahead: [] });
});
