// The gamepad's stick and shoulder buttons move the view as fast at any frame rate (src/ui/input.js).
// Run with: node --test test/stick.test.js
import assert from 'node:assert/strict';
import { test } from 'node:test';

/** Hold the right stick over and RB down for a second at hz frames a second. Returns how far it looked and zoomed. */
async function holdForASecond(hz) {
  let frame;
  const buttons = Array.from({ length: 17 }, (_, i) => ({ pressed: i === 5 })); // 5 is RB
  globalThis.window = { addEventListener() {} };
  globalThis.document = { documentElement: { dataset: {} } };
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { getGamepads: () => [{ index: 0, mapping: 'standard', buttons, axes: [0, 0, 1, 0] }] } });
  globalThis.requestAnimationFrame = (next) => (frame = next);
  const { createInput } = await import('../src/ui/input.js');
  let [looked, times] = [0, 1];
  const actions = new Proxy({ look: (dx) => (looked += dx), zoomView: (by) => (times *= by) }, { get: (known, name) => known[name] ?? (() => {}) });
  createInput(actions, { driving: () => true, menu: () => null, back() {} });
  for (let i = 0; i <= hz; i++) frame((i * 1000) / hz);
  return { looked, times };
}

test('a stick held over turns the view, and RB zooms it, as far in a second at 30, 60 and 144 frames', async () => {
  const [slow, usual, fast] = [await holdForASecond(30), await holdForASecond(60), await holdForASecond(144)];
  assert.ok(usual.looked < -800 && usual.looked > -880, `${usual.looked} pixels`);
  for (const { looked, times } of [slow, fast]) {
    assert.ok(Math.abs(looked / usual.looked - 1) < 0.02, `${looked} and ${usual.looked} pixels`);
    assert.ok(Math.abs(times / usual.times - 1) < 0.02, `${times} and ${usual.times} times`);
  }
});
