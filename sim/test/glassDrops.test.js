// The drops of rain on the cab's glass (src/glassDrops.js): no pattern in where they are, and they move as drops on glass do.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDrops, landingSize, pushOn } from '../src/glassDrops.js';

const BOX = { u0: 0, v0: 0, u1: 0.6, v1: 0.9 };
const inside = (u, v) => u > 0 && u < 0.6 && v > 0 && v < 0.9;
const upward = (u, v, out) => { out[0] = 0; out[1] = 1; };
function always(seed) { // the same numbers in every run
  let n = seed;
  return () => (n = (n * 1664525 + 1013904223) % 4294967296) / 4294967296;
}
function rained(seconds, rain, mph) {
  const drops = createDrops({ box: BOX, has: inside, airAlong: upward }, 5000, always(7));
  for (let t = 0; t < seconds; t += 1 / 30) drops.step(1 / 30, rain, mph * 0.44704);
  return drops;
}
const radii = (drops) => [...drops.r.slice(0, drops.count)].sort((a, b) => a - b);

test('drops fall in no pattern: no spacing across or up the glass comes back more than chance has it', () => {
  const drops = rained(20, 1, 0);
  for (const [at, span] of [[drops.u, 0.6], [drops.v, 0.9]]) {
    for (let spacing = 0.003; spacing < 0.06; spacing *= 1.01) { // a grid of this spacing would give a share near 1
      let x = 0, y = 0;
      for (let i = 0; i < drops.count; i++) {
        x += Math.cos((2 * Math.PI * at[i]) / spacing);
        y += Math.sin((2 * Math.PI * at[i]) / spacing);
      }
      assert.ok(Math.hypot(x, y) / drops.count < 0.09, `${span}: every ${(spacing * 1000).toFixed(1)} mm`);
    }
  }
});

test('most drops are specks and a few are fat', () => {
  assert.ok(landingSize(0.5) < 0.0013 && landingSize(0.999) > 0.003);
  const r = radii(rained(30, 1, 0));
  assert.ok(r[Math.floor(r.length * 0.5)] < 0.0016, 'half are under 3.2 mm wide');
  assert.ok(r.at(-1) > 0.0035, 'the fattest is over 7 mm');
  assert.ok(r.at(-1) > 2.2 * r[Math.floor(r.length * 0.5)]);
});

test('standing, only fat drops run and down; at speed the air sends them up, and specks stay where they are', () => {
  assert.ok(pushOn(0.003, 0).weight > 1 && pushOn(0.0015, 0).weight < 0.5);
  assert.ok(pushOn(0.002, 31.3).air > 2 * pushOn(0.002, 31.3).weight, '70 mph: the air has the better of a 4 mm drop');
  assert.ok(pushOn(0.0005, 31.3).air < 0.75, 'and a speck is out of its reach');
  for (const [mph, way] of [[0, -1], [70, 1]]) {
    const drops = rained(20, 1, mph);
    let running = 0, along = 0;
    for (let i = 0; i < drops.count; i++) if (drops.speed[i] > 0.01) { running++; along += Math.sign(drops.dv[i]); }
    assert.ok(running > 0 && running < drops.count * 0.35, `${mph} mph: ${running} of ${drops.count} run, not all together`);
    assert.ok(along * way > running * 0.8, `${mph} mph: they run the right way`);
  }
});

test('no drop is left where the wiper has been, and none lies off the glass or in another', () => {
  const drops = rained(15, 1, 30);
  drops.clear((u) => u < 0.3);
  for (let i = 0; i < drops.count; i++) assert.ok(drops.u[i] >= 0.3 && inside(drops.u[i], drops.v[i]));
  const before = drops.count;
  drops.land(0.45, 0.45, 0.004);
  drops.land(0.451, 0.45, 0.004);
  assert.ok(drops.count <= before + 1, 'two that touch are one');
});

test('under cover the glass dries', () => {
  const drops = rained(15, 1, 0);
  for (let t = 0; t < 120; t += 0.04) drops.step(0.04, 0, 0);
  assert.equal(drops.count, 0);
});
