// Every published page and script says whose work it is.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { COPY_NOTICE, OWNERSHIP, withNotice } from '../scripts/copyNotice.mjs';

test('the notice names the license and leaves the rest to its owners', () => {
  assert.match(OWNERSHIP, /^© 2026 eddyzow\. .*GNU Affero General Public License, version 3/);
  for (const theirs of ['licences.txt', 'open source libraries', 'map data', "BART's"]) assert.ok(OWNERSHIP.includes(theirs), theirs);
  assert.doesNotMatch(COPY_NOTICE, /\*\/|--/, 'nothing that ends a comment');
});

test('every page and script of the site opens with the notice, and still reads as before', () => {
  assert.match(withNotice('<!doctype html>\n<meta charset="utf-8" />\n<title>x</title>', '.html'), /^<!doctype html>\n<meta charset="utf-8" \/>\n<!--\n[^]*-->\n<title>x<\/title>$/);
  assert.match(withNotice('let a;', '.js'), /^\/\*!\n[^]*\*\/\nlet a;$/);
});
