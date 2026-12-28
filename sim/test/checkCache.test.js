// The kept answers of slow checks: used while nothing has changed, worked out again as soon as anything has.
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { codeHash, hashOf, remember } from '../scripts/checkCache.mjs';

const folder = pathToFileURL(`${mkdtempSync(join(tmpdir(), 'check-cache-'))}/`);

test('an answer is worked out once per key, and comes back whole', () => {
  let runs = 0;
  const work = () => { runs += 1; return { gap: Infinity, at: undefined, s: 0.1 + 0.2 }; };
  const first = remember('a', work, folder);
  assert.deepEqual(remember('a', work, folder), first);
  assert.equal(runs, 1);
  remember('b', work, folder);
  assert.equal(runs, 2);
});

test('any change of a part, or of where one part ends, changes the key', () => {
  assert.notEqual(hashOf(Buffer.from('ab'), Buffer.from('c')), hashOf(Buffer.from('a'), Buffer.from('bc')));
  assert.notEqual(hashOf({ s: 1 }), hashOf({ s: 1.0000001 }));
  assert.equal(hashOf('x', 1), hashOf('x', 1));
});

test('a change in a file that the check only imports changes the key', () => {
  writeFileSync(new URL('deep.mjs', folder), 'export const M = 1;');
  writeFileSync(new URL('mid.mjs', folder), "export { M } from './deep.mjs';");
  writeFileSync(new URL('top.mjs', folder), "import { M } from './mid.mjs';");
  const top = new URL('top.mjs', folder);
  const before = codeHash(top);
  assert.equal(codeHash(top), before);
  writeFileSync(new URL('deep.mjs', folder), 'export const M = 2;');
  assert.notEqual(codeHash(top), before);
});
