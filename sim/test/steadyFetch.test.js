// Downloads that stop without an error are given up and asked for again, and slow ones are left alone (src/steadyFetch.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { afterEach, beforeEach, mock, test } from 'node:test';
import { STALL_S, OPTIONAL_STALL_S, makeSteady, stalledS, unlessStalled } from '../src/steadyFetch.js';

beforeEach(() => mock.timers.enable({ apis: ['setInterval', 'setTimeout'] }));
afterEach(() => mock.timers.reset());

const flush = async () => { for (let i = 0; i < 20; i++) await new Promise(setImmediate); };
const seconds = async (n) => { for (let i = 0; i < n; i++) { mock.timers.tick(1000); await flush(); } };
const bytes = (text) => new TextEncoder().encode(text);

/** A server whose answers the test writes: each is a function given the request's signal. */
function server(...answers) {
  const asked = [];
  const native = (url, { signal } = {}) => {
    asked.push(url);
    const answer = answers.shift();
    if (!answer) throw new Error('asked for more often than expected');
    return answer(signal);
  };
  return { asked, native };
}
const never = (signal) => new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)));
const whole = (text, init) => async () => new Response(text, init);
/** An answer whose body the test sends piece by piece. */
function body(init) {
  let line;
  const answer = async (signal) => {
    const stream = new ReadableStream({ start(controller) { line = controller; } });
    signal.addEventListener('abort', () => line.error(signal.reason));
    return new Response(stream, init);
  };
  return { answer, send: (text) => line.enqueue(bytes(text)), end: () => line.close(), drop: () => line.error(new TypeError('network error')) };
}

test('a request that never answers is given up and asked for again', async () => {
  const { asked, native } = server(never, whole('here'));
  const got = makeSteady(native)('/a.json').then((r) => r.text());
  await seconds(STALL_S - 1);
  assert.equal(asked.length, 1);
  await seconds(4);
  assert.equal(await got, 'here');
  assert.equal(asked.length, 2);
});

test('a body that stops halfway goes on from the next answer, each byte handed over once', async () => {
  const first = body();
  const { asked, native } = server(first.answer, whole('halfway there'));
  const got = makeSteady(native)('/a.glb').then((r) => r.text());
  await flush();
  first.send('halfway');
  await seconds(STALL_S + 4);
  assert.equal(await got, 'halfway there');
  assert.equal(asked.length, 2);
});

test('a dropped line is asked for again too', async () => {
  const first = body();
  const { native } = server(first.answer, whole('halfway there'));
  const got = makeSteady(native)('/a.glb').then((r) => r.text());
  await flush();
  first.send('half');
  await flush();
  first.drop();
  await seconds(2);
  assert.equal(await got, 'halfway there');
});

test('a slow but steady download is never stopped, however long it takes', async () => {
  const slow = body();
  const { asked, native } = server(slow.answer);
  const got = makeSteady(native)('/a.glb').then((r) => r.text());
  await flush();
  for (let i = 0; i < 60; i++) { slow.send('x'); await seconds(STALL_S - 3); }
  slow.end();
  assert.equal(await got, 'x'.repeat(60));
  assert.equal(asked.length, 1);
});

test('a request that waits its turn behind another download is not taken for a stalled one', async () => {
  const slow = body();
  let answer;
  const { asked, native } = server(slow.answer, () => new Promise((resolve) => (answer = resolve)));
  const steady = makeSteady(native);
  const big = steady('/big.glb').then((r) => r.text());
  const small = steady('/small.json').then((r) => r.text());
  await flush();
  for (let i = 0; i < 5; i++) { slow.send('x'); await seconds(STALL_S - 3); }
  slow.end();
  answer(new Response('small'));
  assert.deepEqual([await big, await small], ['xxxxx', 'small']);
  assert.equal(asked.length, 2);
});

test('the pause grows, and after the last try the error names the file', async () => {
  const refuse = async () => { throw new TypeError('Failed to fetch'); };
  const { asked, native } = server(refuse, refuse, refuse);
  const got = assert.rejects(makeSteady(native)('/a.glb'), /a\.glb did not load/);
  await flush();
  assert.equal(asked.length, 1);
  await seconds(1);
  assert.equal(asked.length, 2);
  await seconds(2);
  assert.equal(asked.length, 2);
  await seconds(1);
  assert.equal(asked.length, 3);
  await got;
});

test('a server in trouble is asked again, a missing file is not', async () => {
  const busy = server(whole('', { status: 503 }), whole('ok'));
  const got = makeSteady(busy.native)('/a.json');
  await flush();
  await seconds(1);
  assert.equal((await got).status, 200);
  const missing = server(whole('', { status: 404 }));
  assert.equal((await makeSteady(missing.native)('/b.json')).status, 404);
});

test('a file replaced by a push between two tries is not glued to the old half', async () => {
  const first = body({ headers: { etag: '"old"' } });
  const { native } = server(first.answer, whole('NEW FILE HERE', { headers: { etag: '"new"' } }));
  const got = assert.rejects(makeSteady(native)('/a.glb').then((r) => r.text()), /a\.glb did not load/);
  await flush();
  first.send('half');
  await flush();
  first.drop();
  await seconds(2);
  await got;
});

test('the host\'s tags do not matter, the bytes do: GitHub\'s servers tag one file differently', async () => {
  const first = body({ headers: { etag: 'W/"6b29cf72-9"' } });
  const { native } = server(first.answer, whole('halfway there', { headers: { etag: 'W/"6b29cf73-9"' } }));
  const got = makeSteady(native)('/a.json').then((r) => r.text());
  await flush();
  first.send('half');
  first.send('way');
  await flush();
  first.drop();
  await seconds(2);
  assert.equal(await got, 'halfway there');
});

for (const [what, next] of [['another start', 'HALF and more'], ['another byte late in the part already read', 'halfwaY there'], ['fewer bytes than were read', 'half']]) {
  test(`without tags, an answer with ${what} is not joined to the old half`, async () => {
    const first = body();
    const { asked, native } = server(first.answer, whole(next));
    const got = assert.rejects(makeSteady(native)('/a.glb').then((r) => r.text()), /a\.glb did not load: it changed/);
    await flush();
    first.send('half');
    first.send('way');
    await flush();
    first.drop();
    await seconds(2);
    await got;
    assert.equal(asked.length, 2, 'and it is not asked for a third time');
  });
}

test('a file that stays silent while others move is given up in the end, with more time at each try', async () => {
  const slow = body();
  const { asked, native } = server(slow.answer, never, never, never);
  const steady = makeSteady(native);
  const big = steady('/big.glb').then((r) => r.text());
  let failed = null;
  steady('/silent.glb').catch((error) => (failed = error));
  const go = async (s) => { for (let t = 0; t < s; t += 10) { slow.send('x'); await seconds(10); } };
  await flush();
  await go(110);
  assert.equal(asked.length, 2);
  await go(20);
  assert.equal(asked.length, 3);
  await go(220);
  assert.equal(asked.length, 3, 'the second try has twice as long: it may be waiting its turn');
  await go(30);
  assert.equal(asked.length, 4);
  assert.equal(failed, null);
  await go(500);
  assert.match(failed?.message ?? 'still waiting', /silent\.glb did not load/);
  slow.end();
  assert.equal(await big, 'x'.repeat(88), 'the one that moved was left alone');
});

test('the asker can still stop a download, and it is not asked for again', async () => {
  const { asked, native } = server(never);
  const controller = new AbortController();
  const got = assert.rejects(makeSteady(native)('/a.glb', { signal: controller.signal }), { name: 'AbortError' });
  controller.abort();
  await seconds(10);
  await got;
  assert.equal(asked.length, 1);
});

test('other sites, pictures inside a model and anything but reading pass straight through', async () => {
  const seen = [];
  const native = (...args) => (seen.push(args), Promise.resolve('as it was'));
  const steady = makeSteady(native);
  const init = { method: 'POST' };
  for (const args of [['https://api.weather.gov/x'], ['blob:http://localhost/1'], ['data:,x'], ['/form', init]]) assert.equal(await steady(...args), 'as it was');
  assert.deepEqual(seen.at(-1), ['/form', init]);
});

test('what the game can do without stops being waited for once the line has stood still', async () => {
  const { native } = server(never);
  const controller = new AbortController();
  const file = makeSteady(native)('/sf/speed_profile.json', { signal: controller.signal });
  file.catch(() => {});
  const optional = unlessStalled(file);
  let got = 'waiting';
  optional.then((value) => (got = value));
  await seconds(OPTIONAL_STALL_S - 1);
  assert.equal(got, 'waiting');
  assert.ok(stalledS() >= OPTIONAL_STALL_S - 2);
  await seconds(2);
  assert.equal(got, null);
  controller.abort(); // or the next test would find it still waiting
  await flush();
});

test('work on what has arrived is waited for, however slow the computer', async () => {
  let done;
  const optional = unlessStalled(new Promise((resolve) => (done = resolve)));
  await seconds(60); // no download is under way
  done('the people');
  assert.equal(await optional, 'the people');
});

test('the page puts it in the place of fetch before anything is downloaded, and optional files are not waited for on a silent line', () => {
  const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
  const main = read('main.js');
  assert.ok(main.indexOf('globalThis.fetch = makeSteady(') > 0 && main.indexOf('globalThis.fetch = makeSteady(') < main.indexOf('async function start()'));
  assert.match(read('game.js'), /async function loadOptionalJson\(url\) \{\n  const response = await unlessStalled\(fetchAsset\(url\)\)/);
  assert.match(read('landmarks.js'), /await unlessStalled\(fetchAsset\(INDEX_URL\)\)/);
  assert.match(read('scene.js'), /optimizedIndex \?\?= unlessStalled\(fetch\(/);
  for (const part of ['the people', 'the sounds', 'the sky']) assert.ok(read('game.js').includes(`loading.task('${part}', { optional: true })`), part);
});
