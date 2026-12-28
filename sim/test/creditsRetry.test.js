// The full credits are asked for again when they did not come, and only once when they did.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { showCredits } from '../src/ui/credits.js';

test('Credits opened after a failed download asks again', async () => {
  const answers = [null, { ok: true, json: async () => ({ sections: [] }) }];
  let asked = 0;
  let filled = 0;
  globalThis.fetch = async () => {
    asked += 1;
    if (!answers[asked - 1]) throw new Error('offline');
    return answers[asked - 1];
  };
  globalThis.document = { getElementById: () => ({ replaceChildren: () => (filled += 1) }) };
  const { warn } = console;
  console.warn = () => {};
  try {
    for (let i = 0; i < 3; i++) await showCredits();
  } finally {
    console.warn = warn;
  }
  assert.deepEqual({ asked, filled }, { asked: 2, filled: 1 });
});
