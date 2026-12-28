// Cars at the edge of what is drawn. Parked cars end at 420 m and moving ones at 1300 m (times the quality
// level's traffic share), and a car that crossed that line was drawn whole from one frame to the next: riding past El
// Cerrito, about 19 cars a second popped into the picture. Now one dissolves over the last BAND of its reach.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { BAND, isLeftOut, outFade } from '../src/crossFade.js';

const share = (fade) => Array.from({ length: 1000 }, (_, i) => !isLeftOut(fade, (i + 0.5) / 1000)).filter(Boolean).length / 1000;

test('a car comes into the picture a few pixels at a time at the edge of its reach', () => {
  const reach = 420;
  assert.equal(outFade(200, reach), 0, 'well inside its reach a car is drawn whole');
  assert.equal(share(outFade(reach * (1 - BAND) - 0.01, reach)), 1);
  let last = 1;
  for (let d = reach * (1 - BAND); d < reach; d += 1) {
    const drawn = share(outFade(d, reach));
    assert.ok(drawn <= last + 1e-9, `more of it at ${d} m than nearer`);
    last = drawn;
  }
  assert.ok(share(outFade(reach - 0.01, reach)) < 0.01, 'at the very edge almost none of it');
  assert.ok(share(outFade(reach * (1 - BAND / 2), reach)) > 0.4 && share(outFade(reach * (1 - BAND / 2), reach)) < 0.6, 'half of it half way');
});
