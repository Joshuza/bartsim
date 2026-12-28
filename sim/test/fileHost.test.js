// The heavy files' second host, and the way back to the site's own copy whenever it fails (src/fileHost.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { gzipSync } from 'node:zlib';
import { FILE_HOST, HEAVY, filmAddresses, hostFirst } from '../src/fileHost.js';
import { makeSteady } from '../src/steadyFetch.js';

const HOST = 'https://files.example/';
const SITE = 'https://eddyzow.net/bartsim/';
const MODEL = Buffer.from('a model '.repeat(5000));
console.warn = () => {}; // each failure is told on the console

/** Both servers. there: what the host does with a request, by the file's name; a missing one answers 404. */
function world({ version = '7', there = {} } = {}) {
  const asked = [];
  const native = async (input, init = {}) => {
    const url = new URL(input.url ?? input, SITE).href;
    asked.push(url);
    if (url === `${SITE}version.txt`) return new Response('7');
    if (url === `${HOST}version.txt`) return typeof version === 'function' ? version() : new Response(version);
    if (url.startsWith(SITE)) return new Response(MODEL);
    return (there[url.slice(HOST.length)] ?? (() => new Response('', { status: 404 })))(init);
  };
  return { asked, native, fetch: makeSteady(hostFirst(native, { host: HOST, folder: '/bartsim/', page: SITE })) };
}
const same = async (response) => assert.ok(Buffer.from(await response.arrayBuffer()).equals(MODEL));
const zipped = () => new Response(gzipSync(MODEL));
globalThis.location = { href: SITE }; // makeSteady asks which site it is on

test('the address is empty or whole, and empty leaves the browser\'s fetch as it is', () => {
  assert.match(FILE_HOST, /^(https:\/\/[^/]+\/)?$/);
  const { native } = world();
  assert.equal(hostFirst(native, { host: '' }), native);
});

test('main.js puts it under the fetch that asks again', () => {
  assert.match(readFileSync(new URL('../src/main.js', import.meta.url), 'utf8'), /makeSteady\(hostFirst\(globalThis\.fetch\.bind\(globalThis\)\)\)/);
});

test('models, textures and recordings may come from the host; the page, its code and its lists may not', () => {
  for (const name of ['sf/a.glb', 'sf/lamps.bin', 'textures/x.avif', 'audio/a/b.m4a', 'ui/reel_av1.mp4']) assert.ok(HEAVY.test(name), name);
  for (const name of ['', 'index.html', 'assets/game-A.js', 'sf/models.json', 'audio/manifest.json', 'version.txt', 'sf/dressing.webp']) assert.ok(!HEAVY.test(name), name);
});

test('the menu film is asked of the host first and then of the site, and of the site alone without a host', () => {
  assert.deepEqual(filmAddresses('ui/reel_av1.mp4', '/bartsim/ui/reel_av1.mp4?v=1', HOST), [`${HOST}ui/reel_av1.mp4?v=1`, '/bartsim/ui/reel_av1.mp4?v=1']);
  assert.deepEqual(filmAddresses('ui/reel_av1.mp4', '/ui/reel_av1.mp4?v=1'), ['/ui/reel_av1.mp4?v=1']);
});

test('a model comes from the host, unzipped, and the site is not asked for it', async () => {
  const { asked, fetch } = world({ there: { 'sf/a.glb.gz': zipped } });
  await same(await fetch('/bartsim/sf/a.glb'));
  assert.ok(!asked.includes(`${SITE}sf/a.glb`));
  await (await fetch('/bartsim/sf/models.json')).text();
  assert.ok(asked.includes(`${SITE}sf/models.json`) && !asked.some((url) => url.startsWith(`${HOST}sf/models`)));
});

test('a Request is understood as an address is, as three.js sends one', async () => {
  const { asked, fetch } = world({ there: { 'sf/a.glb.gz': zipped } });
  await same(await fetch(new Request(`${SITE}sf/a.glb`)));
  assert.ok(!asked.includes(`${SITE}sf/a.glb`));
});

test('the site sends the file when the host has another version, is down, blocked, silent, or has not got it', async () => {
  const cases = {
    'another version': { version: '6', there: { 'sf/a.glb.gz': zipped } },
    'no version': { version: () => new Response('', { status: 404 }), there: { 'sf/a.glb.gz': zipped } },
    'down from the start': { version: () => { throw new TypeError('Failed to fetch'); } },
    'silent from the start': { version: () => new Promise(() => {}) },
    'no such file': {},
    'refused': { there: { 'sf/a.glb.gz': () => { throw new TypeError('Failed to fetch'); } } },
    'an error page': { there: { 'sf/a.glb.gz': () => new Response('sorry', { status: 503 }) } },
  };
  for (const [what, how] of Object.entries(cases)) {
    const { asked, fetch } = world(how);
    await same(await fetch('/bartsim/sf/a.glb'));
    assert.ok(asked.includes(`${SITE}sf/a.glb`), what);
  }
});

test('a file that breaks off half way, or is not what it should be, is finished from the site with nothing twice', async () => {
  const half = () => {
    const bytes = gzipSync(Buffer.from(MODEL));
    let sent = false;
    return new Response(new ReadableStream({ pull(out) { if (sent) out.error(new TypeError('network error')); else { out.enqueue(bytes.subarray(0, bytes.length - 20)); sent = true; } } }));
  };
  const cut = () => new Response(gzipSync(MODEL).subarray(0, 60));
  const page = () => new Response('<!doctype html>');
  for (const answer of [half, cut, page]) {
    const { asked, fetch } = world({ there: { 'sf/a.glb.gz': answer } });
    await same(await fetch('/bartsim/sf/a.glb'));
    assert.equal(asked.filter((url) => url.startsWith(`${HOST}sf/`)).length, 1);
  }
});

test('after three files that failed the host is left alone, and a trip the player gave up is not a failure', async () => {
  const { asked, fetch } = world({ there: { 'sf/ok.glb.gz': zipped, 'sf/slow.glb.gz': ({ signal }) => new Promise((_, no) => signal.addEventListener('abort', () => no(signal.reason))) } });
  for (let i = 0; i < 4; i++) {
    const leave = new AbortController();
    const slow = fetch('/bartsim/sf/slow.glb', { signal: leave.signal });
    setTimeout(() => leave.abort(), 5);
    await assert.rejects(slow, { name: 'AbortError' });
  }
  await same(await fetch('/bartsim/sf/ok.glb'));
  assert.ok(!asked.includes(`${SITE}sf/ok.glb`));
  for (const name of ['a', 'b', 'c']) await same(await fetch(`/bartsim/sf/${name}.glb`));
  await same(await fetch('/bartsim/sf/ok.glb'));
  assert.ok(asked.includes(`${SITE}sf/ok.glb`));
});
