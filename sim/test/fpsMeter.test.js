// The frame rate counter (src/ui/fpsMeter.js).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createFpsMeter } from '../src/ui/fpsMeter.js';

test('time spent switched off does not count in the first reading', (t) => {
  let now = 0;
  t.mock.method(performance, 'now', () => now);
  const element = { hidden: true, textContent: '' };
  const frameDrawn = createFpsMeter(element, { info: { render: { calls: 5 }, reset() {} } });
  for (; now < 60_000; now += 10) frameDrawn(false);
  for (const end = now + 600; now < end; now += 10) frameDrawn(true);
  assert.match(element.textContent, /^1\d\d fps$/);
});

test('behind a menu it says paused, and the slow frames there do not count after', (t) => {
  let now = 0;
  t.mock.method(performance, 'now', () => now);
  const element = { hidden: true, textContent: '' };
  const frameDrawn = createFpsMeter(element, { info: { render: { calls: 5 }, reset() {} } });
  for (const end = now + 600; now < end; now += 10) frameDrawn(true);
  for (const end = now + 3000; now < end; now += 83) frameDrawn(true, true);
  assert.equal(element.textContent, 'paused');
  for (const end = now + 600; now < end; now += 10) frameDrawn(true);
  assert.match(element.textContent, /^1\d\d fps$/);
});
