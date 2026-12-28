// The directions of the line on Play (src/ui/lineDirections.js): one that hangs or fails holds up neither the other
// nor the last trip, and is never swapped for it.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDirections, fetchJson } from '../src/ui/lineDirections.js';

const LINE = [{ id: 'north', centerlineUrl: '/north.json' }, { id: 'south', centerlineUrl: '/south.json' }];
const settled = () => new Promise((resolve) => setTimeout(resolve, 5));

/** The two files, each answered by hand. */
function files() {
  const asked = {};
  const fetchJson = (url) => new Promise((resolve, reject) => (asked[url] = { resolve: () => resolve({ points: [], stations: [] }), reject: () => reject(new Error(`${url} answered 503`)) }));
  return { asked, fetchJson };
}
const ids = (lines) => lines.loaded().map(({ id }) => id);

test('a direction that hangs leaves the other to be offered, and joins it once it comes', async () => {
  const { asked, fetchJson } = files();
  const lines = createDirections(LINE, 'north', fetchJson, 0);
  let changes = 0;
  const wanted = lines.load(() => (changes += 1));
  await settled();
  asked['/south.json'].resolve();
  await settled();
  assert.deepEqual([ids(lines), changes], [['south'], 1]);
  asked['/north.json'].resolve();
  assert.equal((await wanted).id, 'north');
  assert.deepEqual([ids(lines), changes], [['north', 'south'], 2], 'in the line\'s own order');
});

test('the direction asked for is not swapped for the other when it fails, and can be tried again', async () => {
  const { asked, fetchJson } = files();
  const lines = createDirections(LINE, 'south', fetchJson, 0);
  const wanted = lines.load(() => {});
  await settled();
  asked['/north.json'].resolve();
  asked['/south.json'].reject();
  await assert.rejects(wanted, /south\.json answered 503/);
  assert.deepEqual(ids(lines), ['north']);
  assert.equal(lines.failed('south'), true);
  assert.equal(lines.failed('north'), false);
  delete asked['/north.json'];
  const again = lines.load(() => {});
  assert.equal(lines.failed('south'), false, 'on its way again');
  asked['/south.json'].resolve();
  assert.equal((await again).id, 'south');
  assert.equal(asked['/north.json'], undefined, 'the one that is in is not fetched again');
});

test('the direction asked for goes first, so its trip is ready soon', async () => {
  const { asked, fetchJson } = files();
  const lines = createDirections(LINE, 'south', fetchJson, 1000); // far longer than settled(), and does not keep node waiting
  lines.load(() => {});
  await settled();
  assert.deepEqual(Object.keys(asked), ['/south.json']);
  asked['/south.json'].resolve();
  await settled();
  assert.deepEqual(Object.keys(asked), ['/south.json', '/north.json']);
});

test('a direction loads in a browser without AbortSignal.timeout, and has no deadline of its own', async () => {
  const { fetch } = globalThis;
  const { timeout } = AbortSignal;
  let init;
  globalThis.fetch = async (url, options) => {
    init = options;
    return { ok: !url.includes('gone'), status: 404, json: async () => ({ url }) };
  };
  AbortSignal.timeout = undefined;
  try {
    assert.match((await fetchJson('/sf/x.json')).url, /x\.json/);
    assert.equal(init?.signal, undefined, 'steadyFetch.js gives up a silent download, and leaves a slow one alone');
    await assert.rejects(fetchJson('/sf/gone.json'), /answered 404/); // words the start page knows (ui/notice.js)
  } finally {
    globalThis.fetch = fetch;
    AbortSignal.timeout = timeout;
  }
});
