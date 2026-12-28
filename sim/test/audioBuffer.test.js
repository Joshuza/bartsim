// How much sound each player asks to have in hand (audio/firstClick.js). The train's asks for 0.08 s: smaller buffers
// ran dry on ordinary rides, and 0.04 is not proven on a real device, since the test browsers no longer open the
// speakers. The menu clicks keep a small one. Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BUFFER_S, CLICK_BUFFER_S } from '../src/audio/firstClick.js';

test('the train asks for 0.08 and the menu clicks for 0.02', () => {
  assert.equal(BUFFER_S, 0.08);
  assert.equal(CLICK_BUFFER_S, 0.02);
});
