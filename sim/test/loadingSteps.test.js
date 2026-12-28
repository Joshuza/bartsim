// The work after the downloads (compiling the first view, warming the opening move) moves the loading bar too.
// Weighed by bytes, it was worth nothing: on a cold start the bar stood at 100% "Ready" for 1.75 s and the
// screen then stayed black for 2.7 s more.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { loadingShare } from '../src/ui/loading.js';

const MB = 1024 * 1024;

test('a part with a share takes that much of the bar, the bytes the rest', () => {
  const download = { loaded: 5 * MB, total: 10 * MB, finished: false };
  const compile = { loaded: 0, total: 0, finished: false, share: 0.2 };
  assert.equal(loadingShare([download, compile]), 0.4); // half the bytes of the 80 % they fill
  assert.equal(loadingShare([{ ...download, finished: true }, compile]), 0.8);
  assert.ok(Math.abs(loadingShare([{ ...download, finished: true }, { ...compile, loaded: 3, total: 4 }]) - 0.95) < 1e-9);
  assert.equal(loadingShare([{ ...download, finished: true }, { ...compile, finished: true }]), 1);
});

/** Just enough of a page for createLoading. */
function fakePage() {
  const elements = {};
  const element = () => ({ textContent: '', style: { setProperty() {} }, classList: { add() {}, remove() {} } });
  return { getElementById: (id) => (elements[id] ??= element()) };
}

test('the bar keeps counting through the steps after the downloads, and names them', async () => {
  globalThis.document = fakePage();
  const { createLoading } = await import('../src/ui/loading.js');
  const loading = createLoading();
  const percent = () => globalThis.document.getElementById('loading-percent').textContent;
  const label = () => globalThis.document.getElementById('loading-now').textContent;
  const station = loading.task('the station');
  const firstView = loading.task('the first view', { share: 0.1 });
  const opening = loading.task('the opening move', { share: 0.2 });
  loading.open();
  station.progress(50, 100);
  assert.equal(percent(), '35%');
  assert.equal(label(), 'Loading the station'); // a download is named before the steps after it
  station.done();
  await loading.idle(); // the downloads are in: the steps after them do not hold this up
  assert.equal(percent(), '70%');
  assert.equal(label(), 'Loading the first view');
  firstView.progress(1, 2);
  assert.equal(percent(), '75%');
  firstView.done();
  opening.progress(3, 4);
  assert.equal(percent(), '95%');
  assert.equal(label(), 'Loading the opening move');
  loading.close();
  opening.done(); // still counted after close: it was on the bar before
  assert.equal(percent(), '100%');
  assert.equal(label(), 'Ready');
  delete globalThis.document;
});

test('a trailing part still lets the loading finish while the steps after it wait', async () => {
  globalThis.document = fakePage();
  const { createLoading } = await import('../src/ui/loading.js');
  const loading = createLoading();
  const station = loading.task('the station');
  loading.task('the textures', { trailing: true }); // finishes by itself once the rest has (followImages)
  loading.task('the first view', { share: 0.1 });
  loading.open();
  let idle = false;
  loading.idle().then(() => (idle = true));
  station.done();
  await new Promise(setImmediate);
  loading.close(); // its facts stop changing
  assert.equal(idle, true); // it hung at 80 % on a cold start, the textures finished but not counted as such
  delete globalThis.document;
});

test('a screen reader hears the loading, not the trivia: the bar has its value, and Ready comes once', async (t) => {
  const page = fakePage();
  globalThis.document = page;
  const { createLoading } = await import('../src/ui/loading.js');
  const loading = createLoading();
  t.after(() => loading.close()); // or its timer keeps node waiting when a check fails
  const said = [];
  let words = '';
  Object.defineProperty(page.getElementById('loading-said'), 'textContent', { get: () => words, set: (text) => said.push((words = text)) });
  const track = loading.task('the track');
  loading.open();
  track.progress(50, 100);
  const bar = page.getElementById('loading-overall');
  assert.equal(bar.ariaValueNow, '50');
  assert.equal(bar.ariaValueText, '50%, Loading the track', 'a file that is stuck can be named');
  track.progress(60, 100);
  track.done();
  loading.close();
  loading.close();
  assert.deepEqual(said, ['Loading', 'Ready']);
  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  assert.ok(!/id="loading-fact"[^>]*aria-live/.test(html), 'the facts are there to read, and do not speak up');
  assert.match(html, /id="loading-said"[^>]*role="status"/);
});
