// The loading screen when the line goes silent: what the drive can do without no longer holds it up, and the screen says so.
import assert from 'node:assert/strict';
import { mock, test } from 'node:test';
import { makeSteady } from '../src/steadyFetch.js';

/** Just enough of a page for createLoading. */
function fakePage() {
  const elements = {};
  const element = () => ({ textContent: '', style: { setProperty() {} }, classList: { add() {}, remove() {} } });
  return { getElementById: (id) => (elements[id] ??= element()) };
}
const flush = async () => { for (let i = 0; i < 10; i++) await new Promise(setImmediate); };
const seconds = async (n) => { for (let i = 0; i < n; i++) { mock.timers.tick(1000); await flush(); } };

test('people that never arrive let the drive begin, a tunnel that never arrives does not', async () => {
  mock.timers.enable({ apis: ['setInterval', 'setTimeout'] });
  globalThis.document = fakePage();
  const controller = new AbortController();
  try {
    const { createLoading } = await import('../src/ui/loading.js');
    makeSteady((url, { signal }) => new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason))))('/people/riders.glb', { signal: controller.signal }).catch(() => {});
    const loading = createLoading();
    const words = () => document.getElementById('loading-now').textContent;
    const tunnel = loading.task('the tunnels');
    const people = loading.task('the people', { optional: true });
    let idle = false;
    loading.idle().then(() => (idle = true));
    await seconds(5);
    assert.equal(words(), 'Loading the tunnels');
    await seconds(6);
    assert.equal(idle, false, 'the tunnel is waited for');
    assert.equal(words(), 'The connection has stopped. Trying again.');
    tunnel.done();
    await seconds(1);
    assert.equal(idle, true, 'the people are not');
    assert.equal(people.finished(), true);
    loading.close();

    const slow = document.getElementById('loading-slow');
    const again = createLoading();
    await seconds(2);
    assert.equal(words(), 'Loading', 'not Ready before the parts are known');
    const train = again.task('the train');
    await seconds(20);
    train.progress(1, 100);
    await seconds(29);
    assert.equal(slow.hidden, true, 'it still moves');
    await seconds(2);
    assert.equal(slow.hidden, false, 'nothing for half a minute: a way out is offered, and the loading goes on');
    train.progress(2, 100);
    assert.equal(slow.hidden, true);
    again.close();
  } finally {
    controller.abort();
    await flush();
    mock.timers.reset();
    delete globalThis.document;
  }
});
