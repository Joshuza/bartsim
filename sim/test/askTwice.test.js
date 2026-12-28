// R asks before it restarts the trip (src/ui/askTwice.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { ASK_MS, createAskTwice } from '../src/ui/askTwice.js';

test('the first press only asks, a second within a few seconds acts, and a late one asks again', (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const note = { hidden: true };
  let done = 0;
  const press = createAskTwice(note, () => (done += 1));
  press();
  assert.deepEqual([note.hidden, done], [false, 0]);
  t.mock.timers.tick(ASK_MS + 1);
  assert.equal(note.hidden, true, 'the note goes by itself');
  press();
  assert.deepEqual([note.hidden, done], [false, 0], 'too late: it asks again');
  t.mock.timers.tick(1000);
  press();
  assert.deepEqual([note.hidden, done], [true, 1]);
});

test('the page has the words, and the key goes through them', () => {
  const read = (file) => readFileSync(new URL(`../${file}`, import.meta.url), 'utf8');
  assert.match(read('index.html'), /<p id="ask-restart" role="status" hidden>Press <kbd>R<\/kbd> again to restart<\/p>/);
  assert.match(read('src/game.js'), /restart: createAskTwice\(/);
});
