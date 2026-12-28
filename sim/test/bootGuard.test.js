// What a visitor sees when the game's own files do not come, before any of its code runs: the script at the head of index.html.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { mock, test } from 'node:test';
import vm from 'node:vm';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const code = page.match(/<script id="boot-guard">([\s\S]*?)<\/script>/)?.[1];

/** Run the script on a stand-in page. */
function boot({ phone = false } = {}) {
  const listeners = {};
  const shown = [];
  const classes = new Set(phone ? ['phone'] : []);
  const element = () => ({ style: {}, children: [], setAttribute() {}, appendChild(child) { this.children.push(child); }, remove() { shown.splice(shown.indexOf(this), 1); } });
  const document = {
    documentElement: { classList: { contains: (name) => classes.has(name) } },
    body: { appendChild: (box) => shown.push(box) },
    createElement: element,
  };
  let reloads = 0;
  const window = { addEventListener: (type, listener) => (listeners[type] = listener) };
  vm.runInNewContext(code, { window, document, location: { reload: () => (reloads += 1) }, setTimeout, clearTimeout });
  return { window, shown, fail: (target, more) => listeners.error?.({ target, ...more }), words: () => shown[0]?.children[0].textContent, press: () => shown[0].children[1].onclick(), reloads: () => reloads };
}

test('it stands before the files it watches', () => {
  assert.ok(code);
  assert.ok(page.indexOf('id="boot-guard"') < page.indexOf('<!-- game files -->'));
  const main = readFileSync(new URL('../src/main.js', import.meta.url), 'utf8');
  assert.match(main, /window\.gameStarted\?\.\(\)/);
});

test('a script or stylesheet that does not load is told, with a way to try again', () => {
  for (const target of [{ tagName: 'SCRIPT' }, { tagName: 'LINK', rel: 'stylesheet' }]) {
    const it = boot();
    it.fail(target);
    assert.match(it.words(), /did not load.*Try again|did not load/);
    it.press();
    assert.equal(it.reloads(), 1);
    it.fail(target);
    assert.equal(it.shown.length, 1, 'said once');
  }
});

test('a picture that does not load is nothing to stop for', () => {
  const it = boot();
  it.fail({ tagName: 'LINK', rel: 'preload' });
  it.fail({ tagName: 'IMG' });
  assert.equal(it.shown.length, 0);
});

test('a browser that cannot read the code is told which can', () => {
  const it = boot();
  it.fail(it.window, { message: 'SyntaxError' });
  assert.match(it.words(), /Chrome, Edge, Firefox or Safari/);
});

test('files that take long are waited for, with a way to try again, and the word goes once the game is up', () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  try {
    const it = boot();
    mock.timers.tick(19_000);
    assert.equal(it.shown.length, 0);
    mock.timers.tick(2_000);
    assert.match(it.words(), /still loading/);
    it.window.gameStarted();
    assert.equal(it.shown.length, 0);
    it.fail(it.window, { message: 'later, the game tells its own errors' });
    assert.equal(it.shown.length, 0);
    const quick = boot();
    quick.window.gameStarted();
    mock.timers.tick(60_000);
    assert.equal(quick.shown.length, 0);
  } finally {
    mock.timers.reset();
  }
});

test('a phone, which gets no game files, is left alone', () => {
  assert.equal(boot({ phone: true }).window.gameStarted, undefined);
});
