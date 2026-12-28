// A closing tab fades its sound out first (src/audio/firstClick.js quietOnLeaving). Closing a tab fires
// pagehide but not always beforeunload, and music still playing when the page went gave a burst of crackling.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { quietOnLeaving } from '../src/audio/firstClick.js';

/** A page that hears its events, a running audio context and a gain that notes what is asked of it. */
function page({ state = 'running', level = 0.6 } = {}) {
  const heard = new Map();
  const target = { addEventListener: (name, f) => heard.set(name, [...(heard.get(name) ?? []), f]) };
  const asked = [];
  const gain = {
    value: level,
    cancelScheduledValues: (t) => asked.push(['cancel', t]),
    setValueAtTime: (v, t) => asked.push(['set', v, t]),
    linearRampToValueAtTime: (v, t) => asked.push(['ramp', v, t]),
    setTargetAtTime: (v, t) => asked.push(['target', v, t]),
  };
  const context = { state, currentTime: 5, baseLatency: 0.01 };
  quietOnLeaving(context, gain, target);
  const fire = (name) => (heard.get(name) ?? []).forEach((f) => f({}));
  return { asked, fire, context };
}

test('closing the tab (pagehide) glides the sound to silence, and holds the page until it has gone out', () => {
  const { asked, fire } = page();
  const from = performance.now();
  fire('pagehide');
  assert.deepEqual(asked, [['target', 0, 5]], 'a glide, from the level it has now');
  assert.ok(performance.now() - from >= 50, 'the fade, and the 10 ms in hand twice over');
});

test('a page that leaves by beforeunload and then pagehide fades once, and stays silent', () => {
  const { asked, fire } = page();
  fire('beforeunload');
  fire('pagehide');
  assert.deepEqual(asked, [['target', 0, 5]]);
});

test('a page back from the back-forward cache (pageshow) gets its level back', () => {
  const { asked, fire } = page();
  fire('pagehide');
  fire('pageshow');
  assert.deepEqual(asked.at(-1).slice(0, 2), ['target', 0.6]);
});

test('a player that is not playing is left alone', () => {
  const { asked, fire } = page({ state: 'suspended' });
  fire('pagehide');
  fire('pageshow');
  assert.deepEqual(asked, []);
});
