// Every shader program stays built for the whole ride (src/keepPrograms.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createProgramKeeper } from '../src/keepPrograms.js';

test('each program gets one user more, once, and a new list after a lost context starts again', () => {
  let list = [{ usedTimes: 1 }, { usedTimes: 2 }];
  const keep = createProgramKeeper(() => list);
  keep();
  keep();
  list.push({ usedTimes: 1 });
  keep();
  assert.deepEqual(list.map((p) => p.usedTimes), [2, 3, 2]);
  list = [{ usedTimes: 1 }];
  keep();
  assert.deepEqual(list.map((p) => p.usedTimes), [2]);
});
